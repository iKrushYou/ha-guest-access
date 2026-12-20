"""Constants for Guest Access."""

from __future__ import annotations

DOMAIN = "guest_access"

CONF_GUESTS = "guests"
CONF_BASE_URL = "base_url"
CONF_RATE_PER_MINUTE = "rate_per_minute"
CONF_COOLDOWN = "cooldown_seconds"

DEFAULT_RATE_PER_MINUTE = 4
DEFAULT_COOLDOWN = 8

# Guest fields
G_NAME = "name"
G_TOKEN_HASH = "token_hash"
G_ENTITIES = "entities"
G_EXPIRES = "expires"
G_PIN_HASH = "pin_hash"
G_PIN_SALT = "pin_salt"
G_ENABLED = "enabled"
G_CREATED = "created"

PAGE_PATH = "/guest_access"
SCRIPT_PATH = "/guest_access/app.js"
API_ME_PATH = "/api/guest_access/me"
API_TRIGGER_PATH = "/api/guest_access/trigger"

EVENT_TRIGGERED = "guest_access_triggered"

# Actions a guest can be given, per device type: (action id, service, button label).
# The service is always called in the device's own domain, on that one entity only.
_ONOFF = [("turn_on", "turn_on", "Turn on"), ("turn_off", "turn_off", "Turn off"), ("toggle", "toggle", "Toggle")]
DOMAIN_ACTIONS: dict[str, list[tuple[str, str, str]]] = {
    "lock": [("unlock", "unlock", "Unlock"), ("lock", "lock", "Lock"), ("open", "open", "Open latch")],
    "cover": [("open", "open_cover", "Open"), ("close", "close_cover", "Close"), ("stop", "stop_cover", "Stop")],
    "valve": [("open", "open_valve", "Open"), ("close", "close_valve", "Close")],
    "button": [("press", "press", "Press")],
    "input_button": [("press", "press", "Press")],
    "script": [("run", "turn_on", "Run")],
    "scene": [("activate", "turn_on", "Activate")],
    "automation": [("trigger", "trigger", "Run")],
    "light": _ONOFF,
    "switch": _ONOFF,
    "fan": _ONOFF,
    "input_boolean": _ONOFF,
    "siren": _ONOFF,
    "humidifier": _ONOFF,
    "remote": _ONOFF,
    "climate": _ONOFF,
    "water_heater": _ONOFF,
    "media_player": _ONOFF
    + [("play_pause", "media_play_pause", "Play/Pause"), ("next", "media_next_track", "Next track")],
    "vacuum": [("start", "start", "Start"), ("return", "return_to_base", "Return to dock"), ("stop", "stop", "Stop")],
    "lawn_mower": [("start", "start_mowing", "Start"), ("dock", "dock", "Dock")],
}
# Pre-ticked actions when a device is added (everything else is opt-in).
DEFAULT_ACTIONS: dict[str, list[str]] = {
    "lock": ["unlock"],
    "cover": ["open", "close"],
    "valve": ["open", "close"],
    "vacuum": ["start", "return"],
    "lawn_mower": ["start", "dock"],
}
for _d, _acts in DOMAIN_ACTIONS.items():
    if _acts is _ONOFF or (_d == "media_player"):
        DEFAULT_ACTIONS.setdefault(_d, ["turn_on", "turn_off"])
G_ACTIONS = "actions"


def default_actions(domain: str) -> list[str]:
    return DEFAULT_ACTIONS.get(domain) or [a[0] for a in DOMAIN_ACTIONS[domain]]


# Device types that open the home: these get the strict per-minute limit and the cooldown.
SENSITIVE_DOMAINS = {"lock", "cover", "valve"}
GENERAL_RATE_PER_MINUTE = 30  # everything else (lights, switches, ...)
SERVICE_WAIT = 2.0  # seconds to wait for a device to confirm before answering the guest

# Abuse protection
FAIL_WINDOW = 600  # seconds
FAIL_LIMIT_PER_IP = 10  # bad links from one address per window before it is blocked
PIN_FAIL_LIMIT = 5  # wrong PINs per guest per window before the guest is locked
AUDIT_MAX = 500
