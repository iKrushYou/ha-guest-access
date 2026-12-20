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
    manager = hass.data[DOMAIN]
    res = manager.save_guest({"name": "Brooke", "entities": [BUZZER], **extra})
    assert res["link"].startswith("https://ha.example.com/guest_access#")
    await hass.async_block_till_done()
    return res["link"].split("#", 1)[1]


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
    assert body["items"] == [
        {
            "id": 0,
            "name": "Front Door Buzzer",
            "state": "locked",
            "actions": [{"id": "unlock", "label": "Unlock"}],
            "available": True,
        }
    ]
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
    manager = hass.data[DOMAIN]
    guest_id = next(iter(entry.options["guests"]))
    client = await hass_client_no_auth()

    manager.set_enabled(guest_id, False)
    assert (await client.get("/api/guest_access/me", headers=auth(token))).status == 403
    manager.set_enabled(guest_id, True)
    assert (await client.get("/api/guest_access/me", headers=auth(token))).status == 200

    new_token = manager.new_link(guest_id).split("#", 1)[1]
    assert (await client.get("/api/guest_access/me", headers=auth(token))).status == 401
    assert (await client.get("/api/guest_access/me", headers=auth(new_token))).status == 200

    manager.delete_guest(guest_id)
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
    manager = hass.data[DOMAIN]
    guest_id = next(iter(entry.options["guests"]))
    res = manager.save_guest(
        {"guest_id": guest_id, "name": "Brooke L", "entities": [BUZZER, OTHER], "remove_pin": True}
    )
    assert "link" not in res
    client = await hass_client_no_auth()
    body = await (await client.get("/api/guest_access/me", headers=auth(token))).json()
    assert body["name"] == "Brooke L" and body["pin_required"] is False and len(body["items"]) == 2
    await client.post("/api/guest_access/trigger", headers=auth(token), json={"item": 1})
    diag = await async_get_config_entry_diagnostics(hass, entry)
    text = str(diag)
    assert "token_hash" not in text and "pin" not in text.replace("pin_required", "")
    assert diag["audit_log"][-1]["event"] == "triggered"


async def ws(client, **msg):
    await client.send_json({"id": ws.n, **msg})
    ws.n += 1
    return await client.receive_json()


ws.n = 1


async def test_websocket_admin_flow(hass, setup, hass_ws_client, hass_client_no_auth):
    entry, calls = setup
    client = await hass_ws_client(hass)
    r = await ws(client, type="guest_access/save", name="Greyson", entities=[BUZZER], pin="9999", expires=None)
    assert r["success"], r
    link = r["result"]["link"]
    gid = r["result"]["id"]
    r = await ws(client, type="guest_access/list")
    g = r["result"]["guests"][0]
    assert g["name"] == "Greyson" and g["has_pin"] and g["entity_names"][BUZZER] == "Front Door Buzzer"
    assert "token" not in str(r["result"]) and link.split("#")[1] not in str(r["result"])

    http = await hass_client_no_auth()
    token = link.split("#")[1]
    resp = await http.post("/api/guest_access/trigger", headers=auth(token), json={"item": 0, "pin": "9999"})
    assert resp.status == 200
    r = await ws(client, type="guest_access/audit")
    assert r["result"]["entries"][0]["event"] == "triggered"
    r = await ws(client, type="guest_access/list")
    assert r["result"]["guests"][0]["last_used"]

    r = await ws(client, type="guest_access/set_enabled", guest_id=gid, enabled=False)
    assert r["success"]
    assert (await http.get("/api/guest_access/me", headers=auth(token))).status == 403
    r = await ws(client, type="guest_access/new_link", guest_id=gid)
    assert r["result"]["link"] != link
    r = await ws(client, type="guest_access/settings", base_url="https://x.example.com/", rate_per_minute=2, cooldown_seconds=1)
    assert r["success"]
    r = await ws(client, type="guest_access/save", name="", entities=[BUZZER])
    assert not r["success"]
    r = await ws(client, type="guest_access/save", name="X", entities=["sensor.kitchen"])
    assert not r["success"]
    r = await ws(client, type="guest_access/delete", guest_id=gid)
    assert r["success"]
    r = await ws(client, type="guest_access/delete", guest_id=gid)
    assert not r["success"]


async def test_websocket_requires_admin(hass, setup, hass_ws_client, hass_read_only_access_token):
    client = await hass_ws_client(hass, hass_read_only_access_token)
    r = await ws(client, type="guest_access/list")
    assert not r["success"] and r["error"]["code"] == "unauthorized"
    r = await ws(client, type="guest_access/save", name="X", entities=[BUZZER])
    assert not r["success"]


async def test_panel_registered_admin_only(hass, setup):
    panel = hass.data["frontend_panels"]["guest-access"]
    assert panel.require_admin is True


async def test_any_controllable_device_with_chosen_actions(hass, setup, hass_client_no_auth):
    entry, calls = setup
    hass.states.async_set("light.porch", "off", {"friendly_name": "Porch Light"})
    light_calls = []

    async def handler(call: ServiceCall) -> None:
        light_calls.append((call.service, call.data))

    for svc in ("turn_on", "turn_off", "toggle"):
        hass.services.async_register("light", svc, handler)
    manager = hass.data[DOMAIN]
    res = manager.save_guest(
        {"name": "Cleaner", "entities": [BUZZER, "light.porch"], "actions": {"light.porch": ["turn_on", "toggle"]}}
    )
    token = res["link"].split("#", 1)[1]
    client = await hass_client_no_auth()
    body = await (await client.get("/api/guest_access/me", headers=auth(token))).json()
    light = body["items"][1]
    assert [a["id"] for a in light["actions"]] == ["turn_on", "toggle"] and light["state"] == "off"

    resp = await client.post(
        "/api/guest_access/trigger", headers=auth(token), json={"item": 1, "action": "turn_on"}
    )
    assert resp.status == 200
    assert light_calls == [("turn_on", {"entity_id": "light.porch"})]
    # An action the guest wasn't given is refused, as is a missing action when several exist.
    for action in ("turn_off", "bogus", None, 5):
        resp = await client.post(
            "/api/guest_access/trigger", headers=auth(token), json={"item": 1, "action": action}
        )
        assert resp.status == 400
    assert len(light_calls) == 1
    # Locks only unlock unless the admin also ticks lock.
    resp = await client.post("/api/guest_access/trigger", headers=auth(token), json={"item": 0, "action": "lock"})
    assert resp.status == 400

    for bad in ({"light.porch": []}, {"light.porch": ["explode"]}):
        try:
            manager.save_guest({"name": "X", "entities": ["light.porch"], "actions": bad})
        except Exception as err:  # noqa: BLE001
            assert getattr(err, "status", None) == 400
        else:
            raise AssertionError("accepted bad actions")
    # Read-only device types can't be shared.
    for entity in ("sensor.temp", "alarm_control_panel.home"):
        try:
            manager.save_guest({"name": "X", "entities": [entity]})
        except Exception as err:  # noqa: BLE001
            assert getattr(err, "status", None) == 400
        else:
            raise AssertionError("accepted unsupported entity")


async def test_lights_are_fast_no_cooldown_and_slow_devices_dont_block(hass, setup, hass_client_no_auth, monkeypatch):
    import asyncio

    from custom_components.guest_access import manager as mgr_mod

    monkeypatch.setattr(mgr_mod, "SERVICE_WAIT", 0.05)
    entry, calls = setup
    hass.states.async_set("light.porch", "off", {"friendly_name": "Porch Light"})
    hass.states.async_set("light.slow", "off", {"friendly_name": "Slow Light"})
    seen = []
    release = asyncio.Event()

    async def handler(call: ServiceCall) -> None:
        if call.data["entity_id"] == "light.slow":
            await release.wait()
        seen.append(call.data["entity_id"])

    hass.services.async_register("light", "toggle", handler)
    res = hass.data[DOMAIN].save_guest(
        {"name": "Fast", "entities": ["light.porch", "light.slow"], "actions": {"light.porch": ["toggle"], "light.slow": ["toggle"]}}
    )
    token = res["link"].split("#", 1)[1]
    client = await hass_client_no_auth()
    for _ in range(6):  # well past the lock limits (3/min, 5 s cooldown in this setup)
        resp = await client.post("/api/guest_access/trigger", headers=auth(token), json={"item": 0, "action": "toggle"})
        assert resp.status == 200
    assert seen.count("light.porch") == 6

    resp = await client.post("/api/guest_access/trigger", headers=auth(token), json={"item": 1, "action": "toggle"})
    assert resp.status == 200
    assert (await resp.json())["message"] == "Slow Light: sent"
    release.set()
    await hass.async_block_till_done()
    assert "light.slow" in seen
