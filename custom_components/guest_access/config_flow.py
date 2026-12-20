"""Set up Guest Access and manage guests from Settings > Devices & services."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers import selector
from homeassistant.helpers.network import NoURLAvailableError, get_url

from .const import (
    CONF_BASE_URL,
    CONF_COOLDOWN,
    CONF_GUESTS,
    CONF_RATE_PER_MINUTE,
    DEFAULT_COOLDOWN,
    DEFAULT_RATE_PER_MINUTE,
    DOMAIN,
    DOMAIN_ACTIONS,
)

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
