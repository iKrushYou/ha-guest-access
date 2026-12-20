/* Guest Access: sidebar page for Home Assistant admins. Plain web component, no build step. */
const EVENT_TEXT = {
  triggered: "Used",
  wrong_pin: "Wrong PIN",
  rate_limited: "Too many presses",
  bad_link: "Invalid link tried",
  error: "Failed",
  guest_saved: "Guest saved",
  new_link: "New link made",
  turned_on: "Link turned on",
  turned_off: "Link turned off",
  guest_deleted: "Guest deleted",
};
const BAD_EVENTS = new Set(["wrong_pin", "rate_limited", "bad_link", "error"]);

const CSS = `
:host { display:block; height:100%; overflow:auto; background:var(--primary-background-color); color:var(--primary-text-color); font-family:var(--paper-font-body1_-_font-family, Roboto, sans-serif); }
* { box-sizing:border-box; }
header { position:sticky; top:0; z-index:5; display:flex; align-items:center; gap:12px; padding:0 16px; height:56px; background:var(--app-header-background-color, var(--primary-color)); color:var(--app-header-text-color, #fff); }
header h1 { font-size:20px; font-weight:400; margin:0; flex:1; }
header button.icon { background:none; border:0; color:inherit; cursor:pointer; padding:8px; border-radius:50%; display:flex; }
header button.icon:hover { background:rgba(255,255,255,.12); }
ha-icon { --mdc-icon-size:24px; }
main { max-width:860px; margin:0 auto; padding:16px 16px 64px; }
.tabs { display:flex; gap:4px; margin-bottom:16px; border-bottom:1px solid var(--divider-color); }
.tab { background:none; border:0; border-bottom:2px solid transparent; padding:12px 16px; font:inherit; color:var(--secondary-text-color); cursor:pointer; }
.tab.on { color:var(--primary-color); border-bottom-color:var(--primary-color); font-weight:500; }
.card { background:var(--card-background-color); border-radius:var(--ha-card-border-radius, 12px); border:1px solid var(--ha-card-border-color, var(--divider-color)); padding:16px; margin-bottom:12px; }
.row { display:flex; align-items:center; gap:12px; flex-wrap:wrap; }
.grow { flex:1; min-width:0; }
.name { font-size:18px; font-weight:500; }
.muted { color:var(--secondary-text-color); font-size:14px; }
.chip { display:inline-flex; align-items:center; gap:4px; border-radius:16px; padding:2px 10px; font-size:13px; background:var(--secondary-background-color); margin:6px 6px 0 0; }
.chip.ok { background:rgba(67,160,71,.18); color:var(--success-color, #43a047); }
.chip.off { background:rgba(158,158,158,.2); color:var(--secondary-text-color); }
.chip.bad { background:rgba(219,68,55,.16); color:var(--error-color, #db4437); }
.actions { display:flex; flex-wrap:wrap; gap:4px; margin-top:12px; }
button.btn { font:inherit; font-weight:500; border:0; border-radius:20px; padding:8px 16px; cursor:pointer; background:transparent; color:var(--primary-color); }
button.btn:hover { background:var(--secondary-background-color); }
button.btn.fill { background:var(--primary-color); color:var(--text-primary-color, #fff); }
button.btn.fill:hover { filter:brightness(1.1); }
button.btn.danger { color:var(--error-color, #db4437); }
button.btn:disabled { opacity:.5; cursor:default; }
.empty { text-align:center; padding:48px 16px; }
.empty p { color:var(--secondary-text-color); max-width:420px; margin:8px auto 20px; }
.scrim { position:fixed; inset:0; background:rgba(0,0,0,.5); z-index:20; display:flex; align-items:flex-start; justify-content:center; overflow:auto; padding:24px 12px; }
.dialog { background:var(--card-background-color); color:var(--primary-text-color); border-radius:var(--ha-card-border-radius, 12px); width:100%; max-width:520px; padding:20px; margin:auto; box-shadow:0 8px 32px rgba(0,0,0,.4); }
.dialog h2 { margin:0 0 4px; font-size:20px; font-weight:500; }
label.f { display:block; margin:16px 0 4px; font-size:14px; font-weight:500; }
input[type=text], input[type=password], input[type=datetime-local], input[type=url], input[type=number], input[type=search] { width:100%; font:inherit; padding:10px 12px; border-radius:8px; border:1px solid var(--divider-color); background:var(--secondary-background-color); color:var(--primary-text-color); }
input:focus { outline:2px solid var(--primary-color); outline-offset:-1px; }
.help { font-size:13px; color:var(--secondary-text-color); margin-top:4px; }
.pick { max-height:220px; overflow:auto; margin-top:8px; border:1px solid var(--divider-color); border-radius:8px; }
.pick label { display:flex; align-items:center; gap:10px; padding:8px 12px; cursor:pointer; border-bottom:1px solid var(--divider-color); }
.pick label:last-child { border-bottom:0; }
.pick label:hover { background:var(--secondary-background-color); }
.pick small { color:var(--secondary-text-color); display:block; }
.presets { display:flex; gap:6px; flex-wrap:wrap; margin-top:8px; }
.presets button { font:inherit; font-size:13px; border:1px solid var(--divider-color); background:transparent; color:var(--primary-text-color); border-radius:16px; padding:4px 12px; cursor:pointer; }
.presets button:hover { background:var(--secondary-background-color); }
.err { color:var(--error-color, #db4437); margin-top:12px; min-height:1.2em; font-size:14px; }
.foot { display:flex; justify-content:flex-end; gap:8px; margin-top:16px; }
.linkbox { margin:16px 0 8px; padding:12px; border-radius:8px; background:var(--secondary-background-color); font-family:monospace; font-size:13px; word-break:break-all; user-select:all; }
.warn { background:rgba(255,167,38,.16); border-radius:8px; padding:10px 12px; font-size:14px; margin-top:8px; }
table { width:100%; border-collapse:collapse; }
th, td { text-align:left; padding:10px 8px; border-bottom:1px solid var(--divider-color); font-size:14px; vertical-align:top; }
th { color:var(--secondary-text-color); font-weight:500; }
td.t { white-space:nowrap; color:var(--secondary-text-color); }
.acts { display:flex; flex-wrap:wrap; gap:6px 14px; padding:0 12px 10px 42px; border-bottom:1px solid var(--divider-color); }
.acts label { display:flex; align-items:center; gap:6px; padding:0; border:0; font-size:13px; color:var(--secondary-text-color); }
.acts label:hover { background:none; }
.sw { display:flex; align-items:center; gap:10px; margin-top:16px; }
@media (max-width:600px) { .hide-narrow { display:none; } }
`;

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "value") el.value = v;
    else if (k === "checked" || k === "disabled" || k === "selected") el[k] = !!v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
const icon = (name) => h("ha-icon", { icon: name });

function fmt(iso) {
  return iso ? new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "";
}
function ago(iso) {
  if (!iso) return "never";
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return fmt(iso);
}
function toLocalInput(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

class GuestAccessPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._data = null;
    this._tab = "guests";
    this._audit = null;
    this._dialog = null;
    this._error = null;
    this._narrow = false;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._load();
  }
  set narrow(v) {
    if (v !== this._narrow) {
      this._narrow = v;
      if (this._data) this._render();
    }
  }
  set panel(_) {}
  set route(_) {}

  async _load() {
    try {
      this._data = await this._hass.callWS({ type: "guest_access/list" });
      this._error = null;
    } catch (e) {
      this._error = e.message || "Couldn't load.";
    }
    if (this._tab === "activity") await this._loadAudit(false);
    this._render();
  }
  async _loadAudit(render = true) {
    try {
      this._audit = (await this._hass.callWS({ type: "guest_access/audit" })).entries;
    } catch (e) {
      this._audit = [];
    }
    if (render) this._render();
  }

  async _call(msg) {
    const res = await this._hass.callWS(msg);
    await this._load();
    return res;
  }

  // ---------- rendering ----------
  _render() {
    const root = this.shadowRoot;
    root.textContent = "";
    root.append(h("style", {}, CSS));
    const header = h(
      "header",
      {},
      this._narrow
        ? h("button", { class: "icon", title: "Menu", onclick: () => this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })) }, icon("mdi:menu"))
        : null,
      h("h1", {}, "Guest Access"),
      h("button", { class: "icon", title: "Settings", onclick: () => this._openSettings() }, icon("mdi:cog")),
    );
    const main = h("main", {});
    if (this._error) main.append(h("div", { class: "card" }, this._error));
    else if (!this._data) main.append(h("p", { class: "muted" }, "Loading…"));
    else {
      main.append(
        h(
          "div",
          { class: "tabs" },
          this._tabBtn("guests", "Guests"),
          this._tabBtn("activity", "Activity"),
        ),
      );
      main.append(this._tab === "guests" ? this._renderGuests() : this._renderActivity());
    }
    root.append(header, main);
    if (this._dialog) root.append(this._dialog());
  }

  _tabBtn(id, label) {
    return h(
      "button",
      {
        class: "tab" + (this._tab === id ? " on" : ""),
        onclick: async () => {
          this._tab = id;
          if (id === "activity") await this._loadAudit(false);
          this._render();
        },
      },
      label,
    );
  }

  _renderGuests() {
    const wrap = h("div", {});
    const guests = this._data.guests;
    if (!guests.length) {
      wrap.append(
        h(
          "div",
          { class: "card empty" },
          icon("mdi:door-open"),
          h("div", { class: "name" }, "No guests yet"),
          h("p", {}, "Add a guest to get a private link. They can use only the devices you pick, like the front door buzzer, and nothing else in your home."),
          h("button", { class: "btn fill", onclick: () => this._openGuest(null) }, "Add a guest"),
        ),
      );
      return wrap;
    }
    wrap.append(
      h("div", { class: "row", style: "margin-bottom:12px" }, h("div", { class: "grow muted" }, `${guests.length} guest${guests.length === 1 ? "" : "s"}`), h("button", { class: "btn fill", onclick: () => this._openGuest(null) }, "+ Add a guest")),
    );
    for (const g of guests) wrap.append(this._guestCard(g));
    return wrap;
  }

  _guestCard(g) {
    let status = h("span", { class: "chip ok" }, "Active");
    if (!g.enabled) status = h("span", { class: "chip off" }, "Link off");
    else if (g.expired) status = h("span", { class: "chip bad" }, "Expired");
    return h(
      "div",
      { class: "card" },
      h(
        "div",
        { class: "row" },
        h("div", { class: "grow" }, h("div", { class: "name" }, g.name), h("div", { class: "muted" }, `Last used: ${ago(g.last_used)}`)),
        status,
      ),
      h(
        "div",
        {},
        g.entities.map((e) => h("span", { class: "chip" }, `${g.entity_names[e] || e}: ${(g.actions[e] || []).map((a) => (this._data.catalog[e.split(".", 1)[0]].actions.find((x) => x.id === a) || {}).label || a).join(", ")}`)),
        g.expires && !g.expired ? h("span", { class: "chip" }, icon("mdi:clock-outline"), `Until ${fmt(g.expires)}`) : null,
        g.expired ? h("span", { class: "chip bad" }, `Expired ${fmt(g.expires)}`) : null,
        !g.expires ? h("span", { class: "chip" }, "No expiry") : null,
        g.has_pin ? h("span", { class: "chip" }, icon("mdi:dialpad"), "PIN") : null,
      ),
      h(
        "div",
        { class: "actions" },
        h("button", { class: "btn", onclick: () => this._openGuest(g) }, "Edit"),
        h("button", { class: "btn", onclick: () => this._confirmNewLink(g) }, "New link"),
        h("button", { class: "btn", onclick: () => this._call({ type: "guest_access/set_enabled", guest_id: g.id, enabled: !g.enabled }) }, g.enabled ? "Turn off" : "Turn on"),
        h("button", { class: "btn danger", onclick: () => this._confirmDelete(g) }, "Delete"),
      ),
    );
  }

  _renderActivity() {
    const entries = this._audit || [];
    if (!entries.length) return h("div", { class: "card empty" }, h("p", {}, "Nothing yet. Presses, wrong PINs and changes show up here."));
    const tbody = h("tbody", {});
    for (const e of entries.slice(0, 200)) {
      const names = this._entityName(e.entity_id);
      tbody.append(
        h(
          "tr",
          {},
          h("td", { class: "t" }, fmt(e.time)),
          h("td", {}, h("span", { class: "chip " + (BAD_EVENTS.has(e.event) ? "bad" : e.event === "triggered" ? "ok" : ""), style: "margin:0" }, EVENT_TEXT[e.event] || e.event)),
          h("td", {}, [e.guest, names].filter(Boolean).join(" · ")),
          h("td", { class: "hide-narrow t" }, e.ip || ""),
        ),
      );
    }
    return h("div", { class: "card", style: "padding:4px 12px" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "When"), h("th", {}, "What"), h("th", {}, "Who / device"), h("th", { class: "hide-narrow" }, "Address"))), tbody));
  }

  _entityName(entityId) {
    if (!entityId) return "";
    const st = this._hass.states[entityId];
    return (st && st.attributes.friendly_name) || entityId;
  }

  // ---------- dialogs ----------
  _modal(title, body, footer, { onClose } = {}) {
    const close = () => {
      this._dialog = null;
      this._render();
      if (onClose) onClose();
    };
    const scrim = h("div", { class: "scrim", onmousedown: (e) => { if (e.target === scrim) close(); } }, h("div", { class: "dialog", role: "dialog" }, h("h2", {}, title), body, footer(close)));
    return scrim;
  }

  _openGuest(g) {
    const isNew = !g;
    const state = {
      name: g ? g.name : "",
      entities: new Set(g ? g.entities : []),
      actions: g ? JSON.parse(JSON.stringify(g.actions)) : {},
      expires: g ? toLocalInput(g.expires) : "",
      pin: "",
      removePin: false,
      filter: "",
      error: "",
      busy: false,
    };
    const catalog = this._data.catalog;
    const domainOf = (id) => id.split(".", 1)[0];
    const eligible = () =>
      Object.values(this._hass.states)
        .filter((s) => catalog[domainOf(s.entity_id)])
        .map((s) => ({ id: s.entity_id, name: s.attributes.friendly_name || s.entity_id }))
        .sort((a, b) => a.name.localeCompare(b.name));
    const all = eligible();
    // Keep entities that exist on the guest but aren't in the list anymore.
    for (const e of state.entities) if (!all.find((x) => x.id === e)) all.push({ id: e, name: e });
    const actionsFor = (id) => {
      const cat = catalog[domainOf(id)];
      if (!state.actions[id]) state.actions[id] = [...cat.default];
      return cat;
    };

    this._dialog = () => {
      let errBox, pickBox;
      const renderPick = () => {
        pickBox.textContent = "";
        const f = state.filter.toLowerCase();
        const rows = all.filter((x) => !f || x.name.toLowerCase().includes(f) || x.id.includes(f));
        if (!rows.length) pickBox.append(h("div", { class: "muted", style: "padding:12px" }, "No matching devices."));
        for (const x of rows) {
          const on = state.entities.has(x.id);
          const cat = catalog[domainOf(x.id)];
          pickBox.append(
            h(
              "label",
              {},
              h("input", { type: "checkbox", checked: on, onchange: (ev) => { if (ev.target.checked) { state.entities.add(x.id); actionsFor(x.id); } else state.entities.delete(x.id); renderPick(); } }),
              h("div", {}, x.name, h("small", {}, x.id)),
            ),
          );
          if (on && cat.actions.length > 1) {
            actionsFor(x.id);
            pickBox.append(
              h("div", { class: "acts" }, h("span", { class: "muted" }, "Can:"), cat.actions.map((a) =>
                h("label", {}, h("input", { type: "checkbox", checked: state.actions[x.id].includes(a.id), onchange: (ev) => { const l = state.actions[x.id]; if (ev.target.checked) { if (!l.includes(a.id)) l.push(a.id); } else state.actions[x.id] = l.filter((v) => v !== a.id); } }), a.label))),
            );
          }
        }
      };
      pickBox = h("div", { class: "pick" });
      errBox = h("div", { class: "err" }, state.error);
      const expiry = h("input", { type: "datetime-local", value: state.expires, oninput: (e) => (state.expires = e.target.value) });
      const preset = (label, hours) =>
        h("button", { type: "button", onclick: () => { const d = new Date(Date.now() + hours * 3600e3); state.expires = toLocalInput(d.toISOString()); expiry.value = state.expires; } }, label);
      const body = h(
        "div",
        {},
        h("label", { class: "f" }, "Name"),
        h("input", { type: "text", value: state.name, maxlength: "60", placeholder: "e.g. Brooke, Dog walker, Package courier", oninput: (e) => (state.name = e.target.value) }),
        h("label", { class: "f" }, "Devices they can use"),
        h("input", { type: "search", placeholder: "Search devices", oninput: (e) => { state.filter = e.target.value; renderPick(); } }),
        pickBox,
        h("div", { class: "help" }, "Any device that can be controlled: locks, lights, switches, fans, covers, scenes, scripts, buttons and more. For each one, tick what the guest may do."),
        h("label", { class: "f" }, "Link expires (optional)"),
        expiry,
        h("div", { class: "presets" }, preset("In 1 hour", 1), preset("Tonight (12 h)", 12), preset("In 1 day", 24), preset("In 1 week", 168), h("button", { type: "button", onclick: () => { state.expires = ""; expiry.value = ""; } }, "No expiry")),
        h("label", { class: "f" }, isNew || !g.has_pin ? "PIN (optional)" : "New PIN (leave empty to keep the current one)"),
        h("input", { type: "password", inputmode: "numeric", autocomplete: "new-password", placeholder: "4 to 8 digits", oninput: (e) => (state.pin = e.target.value) }),
        h("div", { class: "help" }, "With a PIN, a forwarded link isn't enough: they enter the PIN each time they press."),
        !isNew && g.has_pin ? h("div", { class: "sw" }, h("input", { type: "checkbox", id: "rmpin", onchange: (e) => (state.removePin = e.target.checked) }), h("label", { for: "rmpin" }, "Remove the PIN")) : null,
        errBox,
      );
      renderPick();
      return this._modal(isNew ? "Add a guest" : `Edit ${g.name}`, body, (close) =>
        h(
          "div",
          { class: "foot" },
          h("button", { class: "btn", onclick: close }, "Cancel"),
          h("button", {
            class: "btn fill",
            onclick: async (ev) => {
              const btn = ev.target;
              if (!state.name.trim()) return (errBox.textContent = "Enter a name.");
              if (!state.entities.size) return (errBox.textContent = "Pick at least one device.");
              for (const e of state.entities) if (!(state.actions[e] || []).length) return (errBox.textContent = `Tick at least one action for ${(all.find((x) => x.id === e) || {}).name || e}.`);
              btn.disabled = true;
              try {
                const msg = { type: "guest_access/save", name: state.name.trim(), entities: [...state.entities], actions: Object.fromEntries([...state.entities].map((e) => [e, state.actions[e]])), expires: state.expires ? new Date(state.expires).toISOString() : null };
                if (state.pin) msg.pin = state.pin;
                if (!isNew) { msg.guest_id = g.id; if (state.removePin) msg.remove_pin = true; }
                const res = await this._call(msg);
                if (res.link) this._showLink(state.name.trim(), res.link);
                else { this._dialog = null; this._render(); }
              } catch (e) {
                btn.disabled = false;
                errBox.textContent = e.message || "Couldn't save.";
              }
            },
          }, isNew ? "Create link" : "Save"),
        ),
      );
    };
    this._render();
  }

  _showLink(name, link) {
    this._dialog = () => {
      const note = h("span", { class: "muted" }, "");
      const copy = h("button", {
        class: "btn fill",
        onclick: async () => {
          try { await navigator.clipboard.writeText(link); note.textContent = "Copied."; }
          catch (_) { const r = document.createRange(); r.selectNodeContents(box); const s = getSelection(); s.removeAllRanges(); s.addRange(r); note.textContent = "Press Cmd/Ctrl+C to copy."; }
        },
      }, "Copy link");
      const box = h("div", { class: "linkbox" }, link);
      return this._modal(
        `Link for ${name}`,
        h("div", {}, h("p", { class: "muted" }, `Send this to ${name}. They open it on any phone or computer and see only their buttons.`), box, h("div", { class: "warn" }, "This link is shown only once. If you lose it, make a new one from the guest's card; the old link then stops working.")),
        (close) => h("div", { class: "foot" }, note, navigator.share ? h("button", { class: "btn", onclick: () => navigator.share({ title: "Guest access", url: link }).catch(() => {}) }, "Share…") : null, copy, h("button", { class: "btn", onclick: close }, "Done")),
      );
    };
    this._render();
  }

  _confirmNewLink(g) {
    this._confirm(`Make a new link for ${g.name}?`, "The old link stops working right away. You'll get the new one to send.", "Make new link", false, async () => {
      const res = await this._call({ type: "guest_access/new_link", guest_id: g.id });
      this._showLink(g.name, res.link);
    });
  }
  _confirmDelete(g) {
    this._confirm(`Delete ${g.name}?`, "Their link stops working and they're removed from the list. Past activity stays in the log.", "Delete", true, async () => {
      await this._call({ type: "guest_access/delete", guest_id: g.id });
      this._dialog = null;
      this._render();
    });
  }
  _confirm(title, text, label, danger, action) {
    this._dialog = () => {
      const err = h("div", { class: "err" });
      return this._modal(title, h("div", {}, h("p", { class: "muted" }, text), err), (close) =>
        h("div", { class: "foot" }, h("button", { class: "btn", onclick: close }, "Cancel"), h("button", { class: "btn fill" + (danger ? " danger" : ""), style: danger ? "background:var(--error-color,#db4437);color:#fff" : "", onclick: async (ev) => { ev.target.disabled = true; try { await action(); } catch (e) { ev.target.disabled = false; err.textContent = e.message; } } }, label)),
      );
    };
    this._render();
  }

  _openSettings() {
    const s = { ...this._data.settings };
    this._dialog = () => {
      const err = h("div", { class: "err" });
      const body = h(
        "div",
        {},
        h("label", { class: "f" }, "Public address of this Home Assistant"),
        h("input", { type: "url", value: s.base_url, placeholder: "https://home.example.com", oninput: (e) => (s.base_url = e.target.value) }),
        h("div", { class: "help" }, "Guest links start with this. It must be reachable from outside your home."),
        h("label", { class: "f" }, "Most lock/door presses per guest per minute"),
        h("input", { type: "number", min: "1", max: "30", value: s.rate_per_minute, oninput: (e) => (s.rate_per_minute = e.target.value) }),
        h("label", { class: "f" }, "Wait between presses of the same lock or door (seconds)"),
        h("input", { type: "number", min: "0", max: "600", value: s.cooldown_seconds, oninput: (e) => (s.cooldown_seconds = e.target.value) }),
        h("div", { class: "help" }, "These two limits apply to locks, covers and valves. Lights, switches and other devices allow up to 30 presses a minute with no wait."),
        err,
      );
      return this._modal("Settings", body, (close) =>
        h("div", { class: "foot" }, h("button", { class: "btn", onclick: close }, "Cancel"), h("button", { class: "btn fill", onclick: async (ev) => { ev.target.disabled = true; try { await this._call({ type: "guest_access/settings", base_url: s.base_url, rate_per_minute: Number(s.rate_per_minute), cooldown_seconds: Number(s.cooldown_seconds) }); this._dialog = null; this._render(); } catch (e) { ev.target.disabled = false; err.textContent = e.message; } } }, "Save")),
      );
    };
    this._render();
  }
}

customElements.define("guest-access-panel", GuestAccessPanel);
