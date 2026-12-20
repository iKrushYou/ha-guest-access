"""End-to-end tests: options flow creates a guest, the public API enforces the rules."""

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest

from custom_components.guest_access.const import DOMAIN, EVENT_TRIGGERED

BUZZER = "lock.front_door_buzzer"
OTHER = "lock.back_door"


@pytest.fixture
async def setup(hass: HomeAssistant):
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "api", {})
    hass.states.async_set(BUZZER, "locked", {"friendly_name": "Front Door Buzzer"})
    hass.states.async_set(OTHER, "locked", {"friendly_name": "Back Door"})
    calls: list[ServiceCall] = []

    async def unlock(call: ServiceCall) -> None:
        calls.append(call)

    hass.services.async_register("lock", "unlock", unlock)
    hass.services.async_register("lock", "open", unlock)

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"base_url": "https://ha.example.com/", "rate_per_minute": 3, "cooldown_seconds": 5},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry, calls


async def add_guest(hass, entry, **extra):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "add_guest"})
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"name": "Brooke", "entities": [BUZZER], **extra}
    )
    assert result["type"] is FlowResultType.FORM, result
    assert result["step_id"] == "show_link"
    link = result["description_placeholders"]["link"]
    assert link.startswith("https://ha.example.com/guest_access#")
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    return link.split("#", 1)[1]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


async def test_page_served_without_login(hass, setup, hass_client_no_auth):
    client = await hass_client_no_auth()
    resp = await client.get("/guest_access")
    assert resp.status == 200
    assert "Content-Security-Policy" in resp.headers
    assert resp.headers["Referrer-Policy"] == "no-referrer"
    resp = await client.get("/guest_access/app.js")
    assert resp.status == 200


async def test_guest_can_buzz_only_their_entity(hass, setup, hass_client_no_auth):
    entry, calls = setup
    token = await add_guest(hass, entry)
    client = await hass_client_no_auth()
    events = []
    hass.bus.async_listen(EVENT_TRIGGERED, events.append)

    resp = await client.get("/api/guest_access/me", headers=auth(token))
    assert resp.status == 200
    body = await resp.json()
    assert body["name"] == "Brooke"
    assert body["items"] == [{"id": 0, "name": "Front Door Buzzer", "action": "Unlock", "available": True}]
    assert "lock.back_door" not in str(body)

    resp = await client.post("/api/guest_access/trigger", headers=auth(token), json={"item": 0})
    assert resp.status == 200, await resp.text()
    await hass.async_block_till_done()
    assert len(calls) == 1 and calls[0].data["entity_id"] == BUZZER
    assert calls[0].context.user_id is None
    assert events[0].data["guest"] == "Brooke"

    # Out-of-range or non-int items can't reach anything else.
    for item in (1, -1, "0", BUZZER, None):
        resp = await client.post("/api/guest_access/trigger", headers=auth(token), json={"item": item})
        assert resp.status == 400
    assert len(calls) == 1

    # The guest's link can't call the normal Home Assistant API.
    resp = await client.get("/api/states", headers=auth(token))
    assert resp.status == 401


async def test_bad_links_and_ip_block(hass, setup, hass_client_no_auth):
    entry, calls = setup
    token = await add_guest(hass, entry)
    client = await hass_client_no_auth()
    resp = await client.get("/api/guest_access/me")
    assert resp.status == 401
    for _ in range(9):
        resp = await client.get("/api/guest_access/me", headers=auth("nope"))
        assert resp.status == 401
    # Tenth failure was the one above (no header); now this address is blocked, even with a good link.
    resp = await client.get("/api/guest_access/me", headers=auth(token))
    assert resp.status == 429


async def test_cooldown_and_rate_limit(hass, setup, hass_client_no_auth, freezer: FrozenDateTimeFactory):
    entry, calls = setup
    token = await add_guest(hass, entry)
    client = await hass_client_no_auth()
    resp = await client.post("/api/guest_access/trigger", headers=auth(token), json={"item": 0})
    assert resp.status == 200
    resp = await client.post("/api/guest_access/trigger", headers=auth(token), json={"item": 0})
    assert resp.status == 429
    assert len(calls) == 1


async def test_pin_and_lockout(hass, setup, hass_client_no_auth):
    entry, calls = setup
    token = await add_guest(hass, entry, pin="4321")
    client = await hass_client_no_auth()
    body = await (await client.get("/api/guest_access/me", headers=auth(token))).json()
    assert body["pin_required"] is True
    for _ in range(5):
        resp = await client.post("/api/guest_access/trigger", headers=auth(token), json={"item": 0, "pin": "0000"})
        assert resp.status == 403
    resp = await client.post("/api/guest_access/trigger", headers=auth(token), json={"item": 0, "pin": "4321"})
    assert resp.status == 429
    assert not calls


async def test_correct_pin(hass, setup, hass_client_no_auth):
    entry, calls = setup
    token = await add_guest(hass, entry, pin="4321")
    client = await hass_client_no_auth()
    resp = await client.post("/api/guest_access/trigger", headers=auth(token), json={"item": 0, "pin": "4321"})
    assert resp.status == 200
    assert len(calls) == 1


async def test_expiry(hass, setup, hass_client_no_auth, freezer: FrozenDateTimeFactory):
    entry, calls = setup
    expires = (dt_util.now() + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
    token = await add_guest(hass, entry, expires=expires)
    client = await hass_client_no_auth()
    assert (await client.get("/api/guest_access/me", headers=auth(token))).status == 200
    freezer.tick(timedelta(hours=2))
    resp = await client.get("/api/guest_access/me", headers=auth(token))
    assert resp.status == 403


async def test_revoke_and_new_link(hass, setup, hass_client_no_auth):
    entry, calls = setup
    token = await add_guest(hass, entry)
    guest_id = next(iter(entry.options["guests"]))
    client = await hass_client_no_auth()

    # Turn off
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "manage"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"guest": guest_id, "action": "toggle"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert (await client.get("/api/guest_access/me", headers=auth(token))).status == 403

    # New link: old one dies, new one works once turned back on
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "manage"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"guest": guest_id, "action": "toggle"})
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "manage"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"guest": guest_id, "action": "new_link"})
    new_token = result["description_placeholders"]["link"].split("#", 1)[1]
    await hass.config_entries.options.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    assert (await client.get("/api/guest_access/me", headers=auth(token))).status == 401
    assert (await client.get("/api/guest_access/me", headers=auth(new_token))).status == 200

    # Delete
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "manage"})
    await hass.config_entries.options.async_configure(result["flow_id"], {"guest": guest_id, "action": "delete"})
    await hass.async_block_till_done()
    assert (await client.get("/api/guest_access/me", headers=auth(new_token))).status == 401
    assert entry.options["guests"] == {}


async def test_unload_disables_endpoints(hass, setup, hass_client_no_auth):
    entry, calls = setup
    token = await add_guest(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)
    client = await hass_client_no_auth()
    assert (await client.get("/api/guest_access/me", headers=auth(token))).status == 404
    assert (await client.get("/guest_access")).status == 404


async def test_edit_keeps_link_and_diagnostics_hide_secrets(hass, setup, hass_client_no_auth):
    from custom_components.guest_access.diagnostics import async_get_config_entry_diagnostics

    entry, calls = setup
    token = await add_guest(hass, entry, pin="1234")
    guest_id = next(iter(entry.options["guests"]))
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "manage"})
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"guest": guest_id, "action": "edit"}
    )
    assert result["step_id"] == "edit_guest"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"name": "Brooke L", "entities": [BUZZER, OTHER], "remove_pin": True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    client = await hass_client_no_auth()
    body = await (await client.get("/api/guest_access/me", headers=auth(token))).json()
    assert body["name"] == "Brooke L" and body["pin_required"] is False and len(body["items"]) == 2
    await client.post("/api/guest_access/trigger", headers=auth(token), json={"item": 1})
    diag = await async_get_config_entry_diagnostics(hass, hass.config_entries.async_get_entry(entry.entry_id))
    text = str(diag)
    assert "token_hash" not in text and "pin" not in text.replace("pin_required", "")
    assert diag["audit_log"][-1]["event"] == "triggered"
