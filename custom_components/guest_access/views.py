"""Public (no Home Assistant login) endpoints for guests.

Every view here has requires_auth = False, so each one authenticates the guest
itself and can only reach the guest's own allowlisted entities.
"""

from __future__ import annotations

import json
from pathlib import Path

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import API_ME_PATH, API_TRIGGER_PATH, DOMAIN, PAGE_PATH, SCRIPT_PATH
from .manager import GuestAccessManager, GuestError

_WWW = Path(__file__).parent / "www"

SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-Robots-Tag": "noindex, nofollow",
}
PAGE_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; "
    "connect-src 'self'; img-src 'self' data:; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'none'"
)
MAX_BODY = 1024


def _client_ip(request: web.Request) -> str:
    # Cloudflare sets CF-Connecting-IP. It can be faked if Home Assistant is
    # reachable directly, which only weakens the per-address limit; links are
    # 192-bit secrets either way.
    return request.headers.get("CF-Connecting-IP") or request.remote or "unknown"


def _manager(hass: HomeAssistant) -> GuestAccessManager | None:
    return hass.data.get(DOMAIN)


def _json(data: dict, status: int = 200) -> web.Response:
    return web.Response(
        text=json.dumps(data),
        status=status,
        content_type="application/json",
        headers=SECURITY_HEADERS,
    )


def _token(request: web.Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:].strip() or None
    return None


class GuestPageView(HomeAssistantView):
    """The guest page. The link secret stays in the URL fragment, never sent here."""

    url = PAGE_PATH
    name = "guest_access:page"
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        hass = request.app["hass"]
        if _manager(hass) is None:
            return web.Response(status=404)
        html = await hass.async_add_executor_job((_WWW / "index.html").read_text)
        return web.Response(
            text=html,
            content_type="text/html",
            headers={**SECURITY_HEADERS, "Content-Security-Policy": PAGE_CSP},
        )


class GuestScriptView(HomeAssistantView):
    """Script for the guest page."""

    url = SCRIPT_PATH
    name = "guest_access:script"
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        hass = request.app["hass"]
        if _manager(hass) is None:
            return web.Response(status=404)
        js = await hass.async_add_executor_job((_WWW / "app.js").read_text)
        return web.Response(
            text=js, content_type="application/javascript", headers=SECURITY_HEADERS
        )


class GuestMeView(HomeAssistantView):
    """What the guest may use."""

    url = API_ME_PATH
    name = "api:guest_access:me"
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        manager = _manager(request.app["hass"])
        if manager is None:
            return _json({"error": "Not available."}, 404)
        try:
            guest = manager.authenticate(_token(request), _client_ip(request))
        except GuestError as err:
            return _json({"error": err.message}, err.status)
        return _json(manager.describe(guest))


class GuestTriggerView(HomeAssistantView):
    """Run one allowed action."""

    url = API_TRIGGER_PATH
    name = "api:guest_access:trigger"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        manager = _manager(request.app["hass"])
        if manager is None:
            return _json({"error": "Not available."}, 404)
        ip = _client_ip(request)
        try:
            guest = manager.authenticate(_token(request), ip)
            if request.content_length is None or request.content_length > MAX_BODY:
                raise GuestError(400, "Bad request.")
            try:
                body = json.loads(await request.text())
            except ValueError as err:
                raise GuestError(400, "Bad request.") from err
            if not isinstance(body, dict):
                raise GuestError(400, "Bad request.")
            name = await manager.async_trigger(guest, body.get("item"), body.get("action"), body.get("pin"), ip)
        except GuestError as err:
            return _json({"error": err.message}, err.status)
        return _json({"ok": True, "message": name if name.endswith(": sent") else f"{name}: done."})


def async_register_views(hass: HomeAssistant) -> None:
    """Register the guest views once per Home Assistant run."""
    for view in (GuestPageView, GuestScriptView, GuestMeView, GuestTriggerView):
        hass.http.register_view(view())
