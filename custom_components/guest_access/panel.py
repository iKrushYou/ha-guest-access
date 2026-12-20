"""Sidebar page (admins only)."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

PANEL_URL = "guest-access"
STATIC_URL = "/guest_access_static/panel.js"


async def async_register_panel(hass: HomeAssistant, version: str) -> None:
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "www" / "panel.js"), cache_headers=False)]
    )
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name="guest-access-panel",
        module_url=f"{STATIC_URL}?v={version}",
        sidebar_title="Guest Access",
        sidebar_icon="mdi:door-open",
        require_admin=True,
    )


def async_remove_panel(hass: HomeAssistant) -> None:
    frontend.async_remove_panel(hass, PANEL_URL)
