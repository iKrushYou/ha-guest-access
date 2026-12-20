(function () {
  "use strict";
  var token = decodeURIComponent((location.hash || "").replace(/^#/, ""));
  var $ = function (id) { return document.getElementById(id); };

  function showError(text) {
    $("sub").hidden = true;
    $("error").hidden = false;
    $("error").textContent = text;
  }

  function api(path, opts) {
    opts = opts || {};
    opts.headers = Object.assign({ Authorization: "Bearer " + token }, opts.headers || {});
    opts.cache = "no-store";
    return fetch(path, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (body) {
        if (!r.ok) throw new Error(body.error || "Something went wrong.");
        return body;
      });
    });
  }

  var stateEls = {};
  function refreshStates() {
    api("/api/guest_access/me").then(function (info) {
      info.items.forEach(function (it) {
        if (stateEls[it.id]) stateEls[it.id].textContent = it.state && it.state !== "unavailable" ? it.state : "";
      });
    }).catch(function () {});
  }

  function render(info) {
    $("title").textContent = "Hi " + info.name;
    var sub = "Tap a button below.";
    if (info.expires) sub += " This link works until " + new Date(info.expires).toLocaleString() + ".";
    $("sub").textContent = sub;
    $("pin").hidden = !info.pin_required;
    var list = $("items");
    list.textContent = "";
    if (!info.items.length) { showError("Nothing has been shared with this link."); return; }
    info.items.forEach(function (item) {
      var card = document.createElement("div");
      card.className = "item";
      var h = document.createElement("h2");
      h.textContent = item.name;
      var st = document.createElement("span");
      st.className = "state";
      st.textContent = item.state && item.state !== "unavailable" ? item.state : "";
      stateEls[item.id] = st;
      h.appendChild(st);
      var row = document.createElement("div");
      row.className = "btns";
      var msg = document.createElement("div");
      msg.className = "msg";
      var buttons = [];
      item.actions.forEach(function (action) {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = item.available ? action.label : "Offline";
        btn.disabled = !item.available;
        buttons.push(btn);
        btn.addEventListener("click", function () {
          buttons.forEach(function (b) { b.disabled = true; });
          msg.className = "msg";
          msg.textContent = "Working…";
          api("/api/guest_access/trigger", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ item: item.id, action: action.id, pin: info.pin_required ? $("pin").value : null })
          }).then(function (res) {
            msg.className = "msg ok";
            msg.textContent = res.message || "Done.";
            setTimeout(refreshStates, 600);
            setTimeout(refreshStates, 2500);
          }).catch(function (e) {
            msg.className = "msg err";
            msg.textContent = e.message;
          }).then(function () {
            buttons.forEach(function (b) { b.disabled = !item.available; });
          });
        });
        row.appendChild(btn);
      });
      card.appendChild(h);
      card.appendChild(row);
      card.appendChild(msg);
      list.appendChild(card);
    });
  }

  if (!token) { showError("This link is incomplete. Ask for a new one."); return; }
  api("/api/guest_access/me").then(render).catch(function (e) { showError(e.message); });
})();
