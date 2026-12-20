"""Diagnostics download doubles as the full audit log."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_GUESTS, DOMAIN, G_PIN_HASH, G_PIN_SALT, G_TOKEN_HASH


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    manager = hass.data.get(DOMAIN)
    guests = {
        gid: {k: v for k, v in g.items() if k not in (G_TOKEN_HASH, G_PIN_HASH, G_PIN_SALT)}
        for gid, g in entry.options.get(CONF_GUESTS, {}).items()
    }
    return {"guests": guests, "audit_log": list(manager.audit) if manager else []}
