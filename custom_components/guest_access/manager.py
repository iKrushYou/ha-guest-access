"""Guest lookup, authorization, rate limiting and the audit log."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
import hashlib
import hmac
import secrets
import time
from typing import Any

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    AUDIT_MAX,
    CONF_COOLDOWN,
    CONF_GUESTS,
    CONF_RATE_PER_MINUTE,
    DEFAULT_COOLDOWN,
    DEFAULT_RATE_PER_MINUTE,
    DOMAIN,
    DOMAIN_ACTIONS,
    EVENT_TRIGGERED,
    FAIL_LIMIT_PER_IP,
    FAIL_WINDOW,
    G_ENABLED,
    G_ENTITIES,
    G_EXPIRES,
    G_NAME,
    G_PIN_HASH,
    G_PIN_SALT,
    G_TOKEN_HASH,
    PIN_FAIL_LIMIT,
)

STORAGE_VERSION = 1


def new_token() -> str:
    """Return a new secret for a guest link (192 bits)."""
    return secrets.token_urlsafe(24)


def hash_token(token: str) -> str:
    """Hash a link secret for storage."""
    return hashlib.sha256(token.encode()).hexdigest()


def hash_pin(pin: str, salt: str | None = None) -> tuple[str, str]:
    """Hash a PIN with a salt. Returns (hash, salt)."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), 100_000)
    return digest.hex(), salt


class GuestError(Exception):
    """A request that must be refused."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass
class Guest:
    """A guest as seen by the HTTP layer."""

    guest_id: str
    data: dict[str, Any]

    @property
    def name(self) -> str:
        return self.data.get(G_NAME, "Guest")

    @property
    def entities(self) -> list[str]:
        return list(self.data.get(G_ENTITIES, []))


class SlidingCounter:
    """Counts events per key over a sliding window."""

    def __init__(self, window: float) -> None:
        self.window = window
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def count(self, key: str, now: float | None = None) -> int:
        now = now or time.monotonic()
        q = self._events[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if not q:
            self._events.pop(key, None)
            return 0
        return len(q)

    def add(self, key: str, now: float | None = None) -> None:
        self._events[key].append(now or time.monotonic())

    def clear(self, key: str) -> None:
        self._events.pop(key, None)


class GuestAccessManager:
    """Holds guests and enforces every rule for one config entry."""

    def __init__(self, hass: HomeAssistant, options: dict[str, Any]) -> None:
        self.hass = hass
        self.options = options
        self._by_hash: dict[str, str] = {
            g[G_TOKEN_HASH]: gid for gid, g in options.get(CONF_GUESTS, {}).items()
        }
        self.ip_failures = SlidingCounter(FAIL_WINDOW)
        self.pin_failures = SlidingCounter(FAIL_WINDOW)
        self.guest_actions = SlidingCounter(60)
        self._last_entity_trigger: dict[str, float] = {}
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.audit")
        self.audit: list[dict[str, Any]] = []

    async def async_load(self) -> None:
        data = await self._store.async_load()
        if data:
            self.audit = data.get("entries", [])[-AUDIT_MAX:]

    @callback
    def _record(self, **entry: Any) -> None:
        entry["time"] = dt_util.utcnow().isoformat()
        self.audit.append(entry)
        del self.audit[:-AUDIT_MAX]
        self._store.async_delay_save(lambda: {"entries": self.audit}, 5)

    @property
    def rate_per_minute(self) -> int:
        return int(self.options.get(CONF_RATE_PER_MINUTE, DEFAULT_RATE_PER_MINUTE))

    @property
    def cooldown(self) -> float:
        return float(self.options.get(CONF_COOLDOWN, DEFAULT_COOLDOWN))

    # ----- authentication -------------------------------------------------

    def check_ip(self, ip: str) -> None:
        """Refuse an address that has sent too many bad links."""
        if self.ip_failures.count(ip) >= FAIL_LIMIT_PER_IP:
            raise GuestError(429, "Too many attempts. Try again later.")

    @callback
    def authenticate(self, token: str | None, ip: str) -> Guest:
        """Return the guest for a link secret or raise GuestError."""
        self.check_ip(ip)
        gid = self._by_hash.get(hash_token(token)) if token else None
        if gid is None:
            self.ip_failures.add(ip)
            self._record(event="bad_link", ip=ip)
            raise GuestError(401, "This link isn't valid.")
        data = self.options[CONF_GUESTS][gid]
        guest = Guest(gid, data)
        if not data.get(G_ENABLED, True):
            raise GuestError(403, "This link has been turned off.")
        expires = data.get(G_EXPIRES)
        if expires:
            exp = dt_util.parse_datetime(expires)
            if exp is not None and dt_util.utcnow() >= dt_util.as_utc(exp):
                raise GuestError(403, "This link has expired.")
        return guest

    # ----- what a guest sees ----------------------------------------------

    @callback
    def describe(self, guest: Guest) -> dict[str, Any]:
        items = []
        for idx, entity_id in enumerate(guest.entities):
            domain = entity_id.split(".", 1)[0]
            if domain not in DOMAIN_ACTIONS:
                continue
            state = self.hass.states.get(entity_id)
            name = (state and state.attributes.get("friendly_name")) or entity_id
            items.append(
                {
                    "id": idx,
                    "name": name,
                    "action": DOMAIN_ACTIONS[domain][1],
                    "available": state is not None and state.state != "unavailable",
                }
            )
        return {
            "name": guest.name,
            "expires": guest.data.get(G_EXPIRES),
            "pin_required": bool(guest.data.get(G_PIN_HASH)),
            "items": items,
        }

    # ----- acting -----------------------------------------------------------

    async def async_trigger(
        self, guest: Guest, item: Any, pin: str | None, ip: str
    ) -> str:
        """Run the allowed action for one of the guest's items."""
        if not isinstance(item, int) or not 0 <= item < len(guest.entities):
            raise GuestError(400, "Unknown item.")
        entity_id = guest.entities[item]
        domain = entity_id.split(".", 1)[0]
        if domain not in DOMAIN_ACTIONS:
            raise GuestError(400, "Unknown item.")

        if guest.data.get(G_PIN_HASH):
            if self.pin_failures.count(guest.guest_id) >= PIN_FAIL_LIMIT:
                raise GuestError(429, "Too many wrong PINs. Try again in a few minutes.")
            expected = guest.data[G_PIN_HASH]
            got, _ = hash_pin(str(pin or ""), guest.data[G_PIN_SALT])
            if not hmac.compare_digest(expected, got):
                self.pin_failures.add(guest.guest_id)
                self._record(event="wrong_pin", guest=guest.name, entity_id=entity_id, ip=ip)
                raise GuestError(403, "Wrong PIN.")
            self.pin_failures.clear(guest.guest_id)

        if self.guest_actions.count(guest.guest_id) >= self.rate_per_minute:
            self._record(event="rate_limited", guest=guest.name, entity_id=entity_id, ip=ip)
            raise GuestError(429, "Slow down a little and try again in a minute.")

        now = time.monotonic()
        last = self._last_entity_trigger.get(entity_id)
        if last is not None and now - last < self.cooldown:
            wait = int(self.cooldown - (now - last)) + 1
            raise GuestError(429, f"Just done. Try again in {wait} s.")

        state = self.hass.states.get(entity_id)
        if state is None or state.state == "unavailable":
            raise GuestError(503, "That device is offline right now.")

        self.guest_actions.add(guest.guest_id, now)
        self._last_entity_trigger[entity_id] = now
        service = DOMAIN_ACTIONS[domain][0]
        context = Context()
        try:
            await self.hass.services.async_call(
                domain, service, {"entity_id": entity_id}, blocking=True, context=context
            )
        except Exception as err:  # noqa: BLE001 - report any failure to the guest
            self._record(event="error", guest=guest.name, entity_id=entity_id, ip=ip, error=str(err))
            raise GuestError(502, "It didn't work. Try again.") from err

        self._record(event="triggered", guest=guest.name, entity_id=entity_id, ip=ip)
        self.hass.bus.async_fire(
            EVENT_TRIGGERED,
            {"guest": guest.name, "entity_id": entity_id, "service": f"{domain}.{service}"},
            context=context,
        )
        return state.attributes.get("friendly_name") or entity_id
