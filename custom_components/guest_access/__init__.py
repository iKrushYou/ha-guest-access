"""Guest Access: share chosen devices with people through a gated web page."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .views import async_register_views
from .manager import GuestAccessManager
from .panel import async_register_panel, async_remove_panel
from .websocket_api import async_register_commands

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the guest endpoints; they answer 404 until an entry is loaded."""
    async_register_views(hass)
    async_register_commands(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    manager = GuestAccessManager(hass, entry)
    await manager.async_load()
    hass.data[DOMAIN] = manager
    await async_register_panel(hass, "0.3.2")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    async_remove_panel(hass)
    manager: GuestAccessManager | None = hass.data.pop(DOMAIN, None)
    if manager is not None:
        await manager._store.async_save({"entries": manager.audit})  # noqa: SLF001
    return True
