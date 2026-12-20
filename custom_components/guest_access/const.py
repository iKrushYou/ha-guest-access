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

# What a guest's button does for each supported domain: (service, button label)
DOMAIN_ACTIONS: dict[str, tuple[str, str]] = {
    "lock": ("unlock", "Unlock"),
    "button": ("press", "Press"),
    "input_button": ("press", "Press"),
    "script": ("turn_on", "Run"),
    "scene": ("turn_on", "Activate"),
    "switch": ("turn_on", "Turn on"),
    "cover": ("open_cover", "Open"),
}

# Abuse protection
FAIL_WINDOW = 600  # seconds
FAIL_LIMIT_PER_IP = 10  # bad links from one address per window before it is blocked
PIN_FAIL_LIMIT = 5  # wrong PINs per guest per window before the guest is locked
AUDIT_MAX = 500
