"""Guest lookup, authorization, rate limiting and the audit log."""

from __future__ import annotations

import asyncio
import copy
from collections import defaultdict, deque
from dataclasses import dataclass
import hashlib
import hmac
import secrets
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    AUDIT_MAX,
    CONF_BASE_URL,
    CONF_COOLDOWN,
    CONF_GUESTS,
    CONF_RATE_PER_MINUTE,
    DEFAULT_COOLDOWN,
    DEFAULT_RATE_PER_MINUTE,
    DOMAIN,
    DOMAIN_ACTIONS,
    default_actions,
    EVENT_TRIGGERED,
    FAIL_LIMIT_PER_IP,
    GENERAL_RATE_PER_MINUTE,
    SENSITIVE_DOMAINS,
    SERVICE_WAIT,
    FAIL_WINDOW,
    G_ACTIONS,
    G_CREATED,
    G_ENABLED,
    G_ENTITIES,
    G_EXPIRES,
    G_NAME,
    G_PIN_HASH,
    G_PIN_SALT,
    G_TOKEN_HASH,
    PAGE_PATH,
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

    def actions_for(self, entity_id: str) -> list[tuple[str, str, str]]:
        """The (id, service, label) actions this guest has on one entity."""
        domain = entity_id.split(".", 1)[0]
        table = DOMAIN_ACTIONS.get(domain, [])
        if not table:
            return []
        chosen = self.data.get(G_ACTIONS, {}).get(entity_id) or default_actions(domain)
        return [a for a in table if a[0] in chosen]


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

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.options: dict[str, Any] = copy.deepcopy(dict(entry.options))
        self.options.setdefault(CONF_GUESTS, {})
        self._by_hash: dict[str, str] = {}
        self._reindex()
        self.ip_failures = SlidingCounter(FAIL_WINDOW)
        self.pin_failures = SlidingCounter(FAIL_WINDOW)
        self.guest_actions = SlidingCounter(60)
        self._last_entity_trigger: dict[str, float] = {}
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.audit")
        self.audit: list[dict[str, Any]] = []

    def _reindex(self) -> None:
        self._by_hash = {g[G_TOKEN_HASH]: gid for gid, g in self.options[CONF_GUESTS].items()}

    @callback
    def _save(self) -> None:
        """Persist guests and settings without reloading the entry."""
        self._reindex()
        self.hass.config_entries.async_update_entry(self.entry, options=copy.deepcopy(self.options))

    # ----- admin operations (called only from admin websocket commands) ----

    @callback
    def link_for(self, token: str) -> str:
        base = str(self.options.get(CONF_BASE_URL, "")).rstrip("/")
        return f"{base}{PAGE_PATH}#{token}"

    @callback
    def list_guests(self) -> dict[str, Any]:
        now = dt_util.utcnow()
        guests = []
        for gid, g in self.options[CONF_GUESTS].items():
            expires = g.get(G_EXPIRES)
            expired = bool(expires and dt_util.parse_datetime(expires) <= now)
            names = {}
            for entity_id in g.get(G_ENTITIES, []):
                st = self.hass.states.get(entity_id)
                names[entity_id] = (st and st.attributes.get("friendly_name")) or entity_id
            last = next(
                (e["time"] for e in reversed(self.audit) if e.get("event") == "triggered" and e.get("guest_id") == gid),
                None,
            )
            guests.append(
                {
                    "id": gid,
                    "name": g[G_NAME],
                    "entities": list(g.get(G_ENTITIES, [])),
                    "actions": {
                        e: [a[0] for a in Guest(gid, g).actions_for(e)] for e in g.get(G_ENTITIES, [])
                    },
                    "entity_names": names,
                    "expires": expires,
                    "enabled": g.get(G_ENABLED, True),
                    "expired": expired,
                    "has_pin": bool(g.get(G_PIN_HASH)),
                    "created": g.get(G_CREATED),
                    "last_used": last,
                }
            )
        guests.sort(key=lambda x: x["name"].lower())
        return {
            "guests": guests,
            "catalog": {
                d: {"actions": [{"id": a[0], "label": a[2]} for a in acts], "default": default_actions(d)}
                for d, acts in DOMAIN_ACTIONS.items()
            },
            "settings": {
                CONF_BASE_URL: self.options.get(CONF_BASE_URL, ""),
                CONF_RATE_PER_MINUTE: self.rate_per_minute,
                CONF_COOLDOWN: self.cooldown,
            },
        }

    @callback
    def save_guest(self, data: dict[str, Any]) -> dict[str, Any]:
        """Create or update a guest. Returns {id, link?}."""
        guest_id = data.get("guest_id")
        existing = guest_id is not None
        if existing and guest_id not in self.options[CONF_GUESTS]:
            raise GuestError(404, "Unknown guest.")
        name = str(data.get("name", "")).strip()
        if not name or len(name) > 60:
            raise GuestError(400, "Enter a name (60 characters or fewer).")
        entities = data.get("entities") or []
        if (
            not isinstance(entities, list)
            or not entities
            or len(entities) > 20
            or any(not isinstance(e, str) or e.split(".", 1)[0] not in DOMAIN_ACTIONS for e in entities)
        ):
            raise GuestError(400, "Pick at least one device that can be controlled.")
        expires = None
        if data.get("expires"):
            parsed = dt_util.parse_datetime(str(data["expires"]))
            if parsed is None:
                raise GuestError(400, "That expiry date isn't valid.")
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=dt_util.get_default_time_zone())
            parsed = dt_util.as_utc(parsed)
            if parsed <= dt_util.utcnow():
                raise GuestError(400, "Pick an expiry time in the future.")
            expires = parsed.isoformat()
        pin = str(data.get("pin") or "").strip()
        if pin and (not pin.isdigit() or not 4 <= len(pin) <= 8):
            raise GuestError(400, "A PIN must be 4 to 8 digits.")

        result: dict[str, Any] = {}
        if existing:
            guest = self.options[CONF_GUESTS][guest_id]
        else:
            guest_id = secrets.token_hex(4)
            token = new_token()
            guest = {G_ENABLED: True, G_CREATED: dt_util.utcnow().isoformat(), G_TOKEN_HASH: hash_token(token)}
            self.options[CONF_GUESTS][guest_id] = guest
            result["link"] = self.link_for(token)
        guest[G_NAME] = name
        guest[G_ENTITIES] = list(dict.fromkeys(entities))
        chosen: dict[str, list[str]] = {}
        requested = data.get("actions") or {}
        if not isinstance(requested, dict):
            raise GuestError(400, "Bad request.")
        for entity_id in guest[G_ENTITIES]:
            valid = {a[0] for a in DOMAIN_ACTIONS[entity_id.split(".", 1)[0]]}
            picked = requested.get(entity_id)
            if picked is None:
                picked = guest.get(G_ACTIONS, {}).get(entity_id) or default_actions(entity_id.split(".", 1)[0])
            if not isinstance(picked, list) or not picked or any(p not in valid for p in picked):
                raise GuestError(400, f"Pick at least one action for {entity_id}.")
            chosen[entity_id] = list(dict.fromkeys(picked))
        guest[G_ACTIONS] = chosen
        guest[G_EXPIRES] = expires
        if pin:
            guest[G_PIN_HASH], guest[G_PIN_SALT] = hash_pin(pin)
        elif data.get("remove_pin"):
            guest.pop(G_PIN_HASH, None)
            guest.pop(G_PIN_SALT, None)
        self._save()
        self._record(event="guest_saved", guest=name, guest_id=guest_id)
        result["id"] = guest_id
        return result

    @callback
    def new_link(self, guest_id: str) -> str:
        guest = self._guest(guest_id)
        token = new_token()
        guest[G_TOKEN_HASH] = hash_token(token)
        self._save()
        self._record(event="new_link", guest=guest[G_NAME], guest_id=guest_id)
        return self.link_for(token)

    @callback
    def set_enabled(self, guest_id: str, enabled: bool) -> None:
        guest = self._guest(guest_id)
        guest[G_ENABLED] = enabled
        self._save()
        self._record(event="turned_on" if enabled else "turned_off", guest=guest[G_NAME], guest_id=guest_id)

    @callback
    def delete_guest(self, guest_id: str) -> None:
        guest = self._guest(guest_id)
        del self.options[CONF_GUESTS][guest_id]
        self._save()
        self._record(event="guest_deleted", guest=guest[G_NAME], guest_id=guest_id)

    @callback
    def save_settings(self, data: dict[str, Any]) -> None:
        url = str(data.get(CONF_BASE_URL, "")).strip().rstrip("/")
        if not url.startswith(("https://", "http://")):
            raise GuestError(400, "Enter the full address, starting with https://")
        try:
            rate = int(data[CONF_RATE_PER_MINUTE])
            cooldown = int(data[CONF_COOLDOWN])
        except (KeyError, TypeError, ValueError) as err:
            raise GuestError(400, "Limits must be numbers.") from err
        if not 1 <= rate <= 30 or not 0 <= cooldown <= 600:
            raise GuestError(400, "Presses per minute: 1 to 30. Wait between presses: 0 to 600 seconds.")
        self.options.update({CONF_BASE_URL: url, CONF_RATE_PER_MINUTE: rate, CONF_COOLDOWN: cooldown})
        self._save()

    def _guest(self, guest_id: str) -> dict[str, Any]:
        guest = self.options[CONF_GUESTS].get(guest_id)
        if guest is None:
            raise GuestError(404, "Unknown guest.")
        return guest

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
            actions = guest.actions_for(entity_id)
            if not actions:
                continue
            state = self.hass.states.get(entity_id)
            name = (state and state.attributes.get("friendly_name")) or entity_id
            items.append(
                {
                    "id": idx,
                    "name": name,
                    "state": state.state if state else None,
                    "actions": [{"id": a[0], "label": a[2]} for a in actions],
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
        self, guest: Guest, item: Any, action: Any, pin: str | None, ip: str
    ) -> str:
        """Run the allowed action for one of the guest's items."""
        if not isinstance(item, int) or not 0 <= item < len(guest.entities):
            raise GuestError(400, "Unknown item.")
        entity_id = guest.entities[item]
        domain = entity_id.split(".", 1)[0]
        allowed = guest.actions_for(entity_id)
        if action is None and len(allowed) == 1:
            action = allowed[0][0]
        match = next((a for a in allowed if a[0] == action), None) if isinstance(action, str) else None
        if match is None:
            raise GuestError(400, "Unknown action.")

        if guest.data.get(G_PIN_HASH):
            if self.pin_failures.count(guest.guest_id) >= PIN_FAIL_LIMIT:
                raise GuestError(429, "Too many wrong PINs. Try again in a few minutes.")
            expected = guest.data[G_PIN_HASH]
            # PBKDF2 is deliberately slow: keep it off the event loop.
            got, _ = await self.hass.async_add_executor_job(hash_pin, str(pin or ""), guest.data[G_PIN_SALT])
            if not hmac.compare_digest(expected, got):
                self.pin_failures.add(guest.guest_id)
                self._record(event="wrong_pin", guest=guest.name, entity_id=entity_id, ip=ip)
                raise GuestError(403, "Wrong PIN.")
            self.pin_failures.clear(guest.guest_id)

        sensitive = domain in SENSITIVE_DOMAINS
        rate_key = f"{guest.guest_id}:sensitive" if sensitive else guest.guest_id
        limit = self.rate_per_minute if sensitive else GENERAL_RATE_PER_MINUTE
        if self.guest_actions.count(rate_key) >= limit:
            self._record(event="rate_limited", guest=guest.name, entity_id=entity_id, ip=ip)
            raise GuestError(429, "Slow down a little and try again in a minute.")

        now = time.monotonic()
        if sensitive:
            last = self._last_entity_trigger.get(entity_id)
            if last is not None and now - last < self.cooldown:
                wait = int(self.cooldown - (now - last)) + 1
                raise GuestError(429, f"Just done. Try again in {wait} s.")

        state = self.hass.states.get(entity_id)
        if state is None or state.state == "unavailable":
            raise GuestError(503, "That device is offline right now.")

        self.guest_actions.add(rate_key, now)
        if sensitive:
            self._last_entity_trigger[entity_id] = now
        service = match[1]
        context = Context()
        name = state.attributes.get("friendly_name") or entity_id
        # Wait briefly for the device to confirm, but don't hold the guest's page
        # hostage to a slow device: answer "sent" and keep the call running.
        task = self.hass.async_create_task(
            self.hass.services.async_call(domain, service, {"entity_id": entity_id}, blocking=True, context=context)
        )
        done, _ = await asyncio.wait({task}, timeout=SERVICE_WAIT)
        if not done:

            @callback
            def _finished(t: asyncio.Task) -> None:
                if not t.cancelled() and t.exception() is not None:
                    self._record(event="error", guest=guest.name, entity_id=entity_id, ip=ip, error=str(t.exception()))

            task.add_done_callback(_finished)
        elif (err := task.exception()) is not None:
            self._record(event="error", guest=guest.name, entity_id=entity_id, ip=ip, error=str(err))
            raise GuestError(502, "It didn't work. Try again.") from err

        self._record(event="triggered", guest=guest.name, guest_id=guest.guest_id, entity_id=entity_id, ip=ip)
        self.hass.bus.async_fire(
            EVENT_TRIGGERED,
            {"guest": guest.name, "entity_id": entity_id, "service": f"{domain}.{service}"},
            context=context,
        )
        return name if done else f"{name}: sent"
