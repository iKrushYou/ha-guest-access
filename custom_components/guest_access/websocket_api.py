"""Admin-only websocket commands behind the sidebar page."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .const import CONF_BASE_URL, CONF_COOLDOWN, CONF_RATE_PER_MINUTE, DOMAIN
from .manager import GuestAccessManager, GuestError


def _wrap(func):
    """Admin only; turn GuestError into a websocket error."""

    @websocket_api.require_admin
    @callback
    def handler(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
        manager: GuestAccessManager | None = hass.data.get(DOMAIN)
        if manager is None:
            connection.send_error(msg["id"], "not_loaded", "Guest Access isn't loaded.")
            return
        try:
            result = func(manager, msg)
        except GuestError as err:
            connection.send_error(msg["id"], "invalid", err.message)
            return
        connection.send_result(msg["id"], result)

    return handler


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    commands = [
        (
            {vol.Required("type"): f"{DOMAIN}/list"},
            lambda m, msg: m.list_guests(),
        ),
        (
            {
                vol.Required("type"): f"{DOMAIN}/save",
                vol.Optional("guest_id"): str,
                vol.Required("name"): str,
                vol.Required("entities"): [str],
                vol.Optional("actions"): {str: [str]},
                vol.Optional("expires"): vol.Any(str, None),
                vol.Optional("pin"): vol.Any(str, None),
                vol.Optional("remove_pin"): bool,
            },
            lambda m, msg: m.save_guest({k: v for k, v in msg.items() if k not in ("type", "id")}),
        ),
        (
            {vol.Required("type"): f"{DOMAIN}/new_link", vol.Required("guest_id"): str},
            lambda m, msg: {"link": m.new_link(msg["guest_id"])},
        ),
        (
            {vol.Required("type"): f"{DOMAIN}/set_enabled", vol.Required("guest_id"): str, vol.Required("enabled"): bool},
            lambda m, msg: m.set_enabled(msg["guest_id"], msg["enabled"]),
        ),
        (
            {vol.Required("type"): f"{DOMAIN}/delete", vol.Required("guest_id"): str},
            lambda m, msg: m.delete_guest(msg["guest_id"]),
        ),
        (
            {vol.Required("type"): f"{DOMAIN}/audit"},
            lambda m, msg: {"entries": list(reversed(m.audit))},
        ),
        (
            {
                vol.Required("type"): f"{DOMAIN}/settings",
                vol.Required(CONF_BASE_URL): str,
                vol.Required(CONF_RATE_PER_MINUTE): vol.Coerce(int),
                vol.Required(CONF_COOLDOWN): vol.Coerce(int),
            },
            lambda m, msg: m.save_settings(msg),
        ),
    ]
    for schema, func in commands:
        websocket_api.async_register_command(
            hass, websocket_api.websocket_command(schema)(_wrap(func))
        )
