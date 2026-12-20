"""Set up Guest Access and manage guests from Settings > Devices & services."""

from __future__ import annotations

import copy
import secrets
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.network import NoURLAvailableError, get_url
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BASE_URL,
    CONF_COOLDOWN,
    CONF_GUESTS,
    CONF_RATE_PER_MINUTE,
    DEFAULT_COOLDOWN,
    DEFAULT_RATE_PER_MINUTE,
    DOMAIN,
    DOMAIN_ACTIONS,
    G_CREATED,
    G_ENABLED,
    G_ENTITIES,
    G_EXPIRES,
    G_NAME,
    G_PIN_HASH,
    G_PIN_SALT,
    G_TOKEN_HASH,
    PAGE_PATH,
)
from .manager import hash_pin, hash_token, new_token

ENTITY_SELECTOR = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=list(DOMAIN_ACTIONS), multiple=True)
)
PIN_SELECTOR = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
)
URL_SELECTOR = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.URL))

ACTION_EDIT = "edit"
ACTION_NEW_LINK = "new_link"
ACTION_TOGGLE = "toggle"
ACTION_DELETE = "delete"


def _default_base_url(hass) -> str:
    try:
        return get_url(hass, prefer_external=True, allow_internal=True)
    except NoURLAvailableError:
        return ""


def _settings_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_BASE_URL, default=defaults.get(CONF_BASE_URL, "")): URL_SELECTOR,
            vol.Required(
                CONF_RATE_PER_MINUTE,
                default=defaults.get(CONF_RATE_PER_MINUTE, DEFAULT_RATE_PER_MINUTE),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=1, max=30, mode=selector.NumberSelectorMode.BOX)
            ),
            vol.Required(
                CONF_COOLDOWN, default=defaults.get(CONF_COOLDOWN, DEFAULT_COOLDOWN)
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0, max=600, unit_of_measurement="s", mode=selector.NumberSelectorMode.BOX
                )
            ),
        }
    )


def _validate_url(url: str) -> str | None:
    url = (url or "").strip().rstrip("/")
    if not url.startswith(("https://", "http://")):
        return None
    return url


class GuestAccessConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create the single Guest Access entry."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            url = _validate_url(user_input[CONF_BASE_URL])
            if url is None:
                errors[CONF_BASE_URL] = "invalid_url"
            else:
                options = {
                    CONF_BASE_URL: url,
                    CONF_RATE_PER_MINUTE: int(user_input[CONF_RATE_PER_MINUTE]),
                    CONF_COOLDOWN: int(user_input[CONF_COOLDOWN]),
                    CONF_GUESTS: {},
                }
                return self.async_create_entry(title="Guest Access", data={}, options=options)
        defaults = user_input or {CONF_BASE_URL: _default_base_url(self.hass)}
        return self.async_show_form(
            step_id="user", data_schema=_settings_schema(defaults), errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return GuestAccessOptionsFlow()


class GuestAccessOptionsFlow(OptionsFlow):
    """Add, change and revoke guests."""

    def __init__(self) -> None:
        self._options: dict[str, Any] | None = None
        self._guest_id: str | None = None
        self._link: str | None = None

    @property
    def options(self) -> dict[str, Any]:
        if self._options is None:
            self._options = copy.deepcopy(dict(self.config_entry.options))
            self._options.setdefault(CONF_GUESTS, {})
        return self._options

    @property
    def guests(self) -> dict[str, dict[str, Any]]:
        return self.options[CONF_GUESTS]

    def _make_link(self, guest: dict[str, Any]) -> str:
        token = new_token()
        guest[G_TOKEN_HASH] = hash_token(token)
        return f"{self.options.get(CONF_BASE_URL, '').rstrip('/')}{PAGE_PATH}#{token}"

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        menu = ["add_guest", "settings"]
        if self.guests:
            menu.insert(1, "manage")
        return self.async_show_menu(step_id="init", menu_options=menu)

    # ----- add / edit -----------------------------------------------------

    def _guest_schema(self, guest: dict[str, Any] | None) -> vol.Schema:
        guest = guest or {}
        expires = guest.get(G_EXPIRES)
        schema: dict[Any, Any] = {
            vol.Required(G_NAME, default=guest.get(G_NAME, "")): str,
            vol.Required(G_ENTITIES, default=guest.get(G_ENTITIES, [])): ENTITY_SELECTOR,
            vol.Optional(
                G_EXPIRES,
                description={"suggested_value": dt_util.as_local(dt_util.parse_datetime(expires)).strftime("%Y-%m-%d %H:%M:%S") if expires else None},
            ): selector.DateTimeSelector(),
            vol.Optional("pin"): PIN_SELECTOR,
        }
        if guest.get(G_PIN_HASH):
            schema[vol.Optional("remove_pin", default=False)] = bool
        return vol.Schema(schema)

    def _apply_guest_input(self, guest: dict[str, Any], user_input: dict[str, Any]) -> dict[str, str]:
        errors: dict[str, str] = {}
        name = user_input[G_NAME].strip()
        if not name:
            errors[G_NAME] = "name_required"
        if not user_input.get(G_ENTITIES):
            errors[G_ENTITIES] = "entities_required"
        pin = (user_input.get("pin") or "").strip()
        if pin and (not pin.isdigit() or not 4 <= len(pin) <= 8):
            errors["pin"] = "invalid_pin"
        expires = None
        if user_input.get(G_EXPIRES):
            parsed = dt_util.parse_datetime(user_input[G_EXPIRES])
            if parsed is None:
                errors[G_EXPIRES] = "invalid_expiry"
            else:
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=dt_util.get_default_time_zone())
                if parsed <= dt_util.now():
                    errors[G_EXPIRES] = "expiry_in_past"
                expires = dt_util.as_utc(parsed).isoformat()
        if errors:
            return errors
        guest[G_NAME] = name
        guest[G_ENTITIES] = list(user_input[G_ENTITIES])
        guest[G_EXPIRES] = expires
        if pin:
            guest[G_PIN_HASH], guest[G_PIN_SALT] = hash_pin(pin)
        elif user_input.get("remove_pin"):
            guest.pop(G_PIN_HASH, None)
            guest.pop(G_PIN_SALT, None)
        return errors

    async def async_step_add_guest(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            guest: dict[str, Any] = {G_ENABLED: True, G_CREATED: dt_util.utcnow().isoformat()}
            errors = self._apply_guest_input(guest, user_input)
            if not errors:
                guest_id = secrets.token_hex(4)
                self._link = self._make_link(guest)
                self.guests[guest_id] = guest
                self._guest_id = guest_id
                return await self.async_step_show_link()
        return self.async_show_form(
            step_id="add_guest",
            data_schema=self.add_suggested_values_to_schema(self._guest_schema(None), user_input or {}),
            errors=errors,
        )

    async def async_step_show_link(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=self.options)
        guest = self.guests[self._guest_id]
        return self.async_show_form(
            step_id="show_link",
            data_schema=vol.Schema({}),
            description_placeholders={"name": guest[G_NAME], "link": self._link or ""},
        )

    # ----- manage -----------------------------------------------------------

    async def async_step_manage(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._guest_id = user_input["guest"]
            action = user_input["action"]
            guest = self.guests[self._guest_id]
            if action == ACTION_EDIT:
                return await self.async_step_edit_guest()
            if action == ACTION_NEW_LINK:
                self._link = self._make_link(guest)
                return await self.async_step_show_link()
            if action == ACTION_TOGGLE:
                guest[G_ENABLED] = not guest.get(G_ENABLED, True)
            elif action == ACTION_DELETE:
                del self.guests[self._guest_id]
            return self.async_create_entry(data=self.options)

        now = dt_util.utcnow()

        def label(g: dict[str, Any]) -> str:
            status = "on"
            if not g.get(G_ENABLED, True):
                status = "off"
            elif g.get(G_EXPIRES) and dt_util.parse_datetime(g[G_EXPIRES]) <= now:
                status = "expired"
            return f"{g[G_NAME]} ({status})"

        guest_options = [
            selector.SelectOptionDict(value=gid, label=label(g)) for gid, g in self.guests.items()
        ]
        return self.async_show_form(
            step_id="manage",
            data_schema=vol.Schema(
                {
                    vol.Required("guest"): selector.SelectSelector(
                        selector.SelectSelectorConfig(options=guest_options)
                    ),
                    vol.Required("action", default=ACTION_EDIT): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[ACTION_EDIT, ACTION_NEW_LINK, ACTION_TOGGLE, ACTION_DELETE],
                            translation_key="manage_action",
                        )
                    ),
                }
            ),
        )

    async def async_step_edit_guest(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        guest = self.guests[self._guest_id]
        errors: dict[str, str] = {}
        if user_input is not None:
            updated = copy.deepcopy(guest)
            errors = self._apply_guest_input(updated, user_input)
            if not errors:
                self.guests[self._guest_id] = updated
                return self.async_create_entry(data=self.options)
        return self.async_show_form(
            step_id="edit_guest",
            data_schema=self._guest_schema(guest),
            errors=errors,
            description_placeholders={"name": guest[G_NAME]},
        )

    # ----- settings ---------------------------------------------------------

    async def async_step_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            url = _validate_url(user_input[CONF_BASE_URL])
            if url is None:
                errors[CONF_BASE_URL] = "invalid_url"
            else:
                self.options[CONF_BASE_URL] = url
                self.options[CONF_RATE_PER_MINUTE] = int(user_input[CONF_RATE_PER_MINUTE])
                self.options[CONF_COOLDOWN] = int(user_input[CONF_COOLDOWN])
                return self.async_create_entry(data=self.options)
        return self.async_show_form(
            step_id="settings", data_schema=_settings_schema(self.options), errors=errors
        )
