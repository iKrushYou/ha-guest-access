# Guest Access for Home Assistant

Share a few chosen devices, like a door buzzer, with people who don't live with you. Each guest gets a private link to a small web page with one button per device. They never get a Home Assistant login, token, or any way to reach the rest of your home.

## What a guest can do

Only press the buttons for the devices you picked for them:

| Device type | What the button does |
| --- | --- |
| lock | `lock.unlock` |
| button, input_button | press |
| script, scene | run / activate |
| switch | `turn_on` |
| cover | `open_cover` |

## Safety

- **Per-guest links.** Each link holds a random 192-bit secret. Only its SHA-256 hash is stored. The secret sits after the `#` in the URL, so browsers never send it in the page request and it doesn't show up in proxy or Cloudflare logs. The page sends it to the API in an `Authorization` header.
- **No Home Assistant access.** The guest endpoints (`/guest_access`, `/api/guest_access/me`, `/api/guest_access/trigger`) check the link themselves and can only call the one fixed action for each of that guest's devices. The link does not work with any other Home Assistant API.
- **Revoke any time:** turn a link off, make a new link (the old one stops working), delete the guest, or set an expiry date.
- **Optional PIN** per guest (4 to 8 digits, salted PBKDF2), so a forwarded link alone isn't enough. 5 wrong PINs lock that guest for 10 minutes.
- **Rate limits:** a per-guest presses-per-minute limit and a cooldown per device. An address that sends 10 bad links in 10 minutes is blocked for the rest of that window. Behind Cloudflare the address comes from `CF-Connecting-IP`.
- **Audit log:** every press, wrong PIN, rate-limit hit and bad link is saved (last 500). Successful presses also show in the Logbook ("used by guest Brooke") and fire a `guest_access_triggered` event you can use in automations, e.g. to get a phone notification.
- The page sends `Content-Security-Policy`, `no-store`, `no-referrer`, `noindex` and `X-Frame-Options: DENY`.

## Install

1. HACS → three dots → Custom repositories → add this repository as an Integration, then download **Guest Access**. Or copy `custom_components/guest_access` into your config folder.
2. Restart Home Assistant.
3. Settings → Devices & services → Add integration → **Guest Access**. Enter your public address (for example `https://home.example.com`).

## Use

Settings → Devices & services → Guest Access → **Configure**:

- **Add a guest**: name, devices, optional expiry, optional PIN. The link is shown once; copy it and send it.
- **Change or revoke a guest**: edit, make a new link, turn off/on, or delete.
- **Settings**: public address, rate limit, cooldown.

The full audit log is in the integration's **Download diagnostics**.

### Example: notify me when a guest buzzes

```yaml
automation:
  - alias: Guest buzzed the door
    triggers:
      - trigger: event
        event_type: guest_access_triggered
    actions:
      - action: notify.mobile_app_my_phone
        data:
          message: "{{ trigger.event.data.guest }} used {{ trigger.event.data.entity_id }}"
```

## Development

```
pip install pytest-homeassistant-custom-component
pytest
```
