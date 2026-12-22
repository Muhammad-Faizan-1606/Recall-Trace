// Planning board: filter orders, drag an order card to another priority lane, or change its
// sewing lines. Every change is previewed first (nothing saved), then applied on request by
// the same planning service as the order screen, which re-plans every open order.
(function () {
  "use strict";
  var lanes = document.querySelector("[data-plan-lanes]");
  if (!lanes) return;
  var base = lanes.getAttribute("data-preview-base");
  var csrf = lanes.getAttribute("data-csrf");
  var canPlan = lanes.classList.contains("can-plan");
  var drawer = document.querySelector("[data-plan-drawer]");
  var drawerTitle = drawer.querySelector("[data-drawer-title]");
  var drawerBody = drawer.querySelector("[data-drawer-body]");
  var applyButton = drawer.querySelector("[data-drawer-apply]");
  var toast = document.querySelector("[data-plan-toast]");
  // The page sections keep a transform from their entrance, which would trap a fixed panel.
  document.body.appendChild(drawer);
  var pending = null, dragging = null, picked = null;
  function laneName(priority) {
    var lane = laneOf(priority);
    return lane ? lane.querySelector(".lane-head strong").textContent : "priority " + priority;
  }
  function laneOf(priority) {
    return Array.prototype.find.call(lanes.querySelectorAll(".plan-lane"), function (lane) { return holds(lane, priority); });
  }
  function holds(lane, priority) { return lane.getAttribute("data-holds").split(" ").indexOf(String(priority)) !== -1; }

  function say(message, bad) {
    toast.textContent = message;
    toast.className = "floor-toast is-shown" + (bad ? " is-bad" : "");
    window.clearTimeout(say.timer);
    say.timer = window.setTimeout(function () { toast.className = "floor-toast"; }, 4200);
  }
  function el(tag, text, cls) {
    var n = document.createElement(tag);
    if (text !== undefined) n.textContent = text;
    if (cls) n.className = cls;
    return n;
  }

  // ---------- Filters: client, text and late only ----------
  var search = document.querySelector("[data-plan-search]");
  var late = document.querySelector("[data-plan-late]");
  var client = "";
  function filter() {
    var words = (search && search.value || "").trim().toLowerCase();
    var lateOnly = late && late.checked;
    document.querySelectorAll(".plan-card, [data-plan-row]").forEach(function (n) {
      var show = (!client || n.getAttribute("data-client") === client) &&
        (!words || n.getAttribute("data-text").indexOf(words) !== -1) &&
        (!lateOnly || n.getAttribute("data-late") === "1");
      n.hidden = !show;
    });
    document.querySelectorAll(".plan-lane").forEach(function (lane) {
      var visible = lane.querySelectorAll(".plan-card:not([hidden])").length;
      lane.querySelector(".count-pill").textContent = visible;
    });
  }
  var clientPick = document.querySelector("[data-plan-client]");
  if (clientPick) clientPick.addEventListener("change", function () { client = clientPick.value; filter(); });
  if (search) search.addEventListener("input", filter);
  if (late) late.addEventListener("change", filter);

  // ---------- Preview, then apply ----------
  function preview(card, priority, lines) {
    var url = base + card.getAttribute("data-order") + "/preview.json?priority=" + priority + "&lines=" + lines;
    card.classList.add("is-busy");
    fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) { return r.json().then(function (body) { return { ok: r.ok, body: body }; }); })
      .then(function (res) {
        card.classList.remove("is-busy");
        if (!res.ok) { say(res.body.error || "Could not preview that change.", true); return; }
        showDrawer(card, res.body);
      })
      .catch(function () { card.classList.remove("is-busy"); say("Could not reach the server; try again.", true); });
  }
  function showDrawer(card, p) {
    applyButton.hidden = false;
    pending = { card: card, priority: p.priority, lines: p.lines, version: p.version };
    drawerTitle.textContent = p.reference + ": " + laneName(p.priority) + ", " + p.lines + " line" + (p.lines !== 1 ? "s" : "");
    drawerBody.textContent = "";
    var finish = el("p");
    if (p.finish_text) {
      finish.appendChild(document.createTextNode("Finishes "));
      finish.appendChild(el("strong", p.finish_text));
      if (p.was_text && p.was_text !== p.finish_text) finish.appendChild(document.createTextNode(" (now " + p.was_text + ")"));
      finish.appendChild(document.createTextNode(". "));
      finish.appendChild(el("span", p.slack < 0 ? (-p.slack) + " days late" : p.slack + " days spare", p.slack < 0 ? "tag tag-bad" : "tag tag-good"));
    } else {
      finish.textContent = "This change leaves the order without a complete plan.";
    }
    drawerBody.appendChild(finish);
    drawerBody.appendChild(el("p", p.newly_late.length ?
      "Other orders that would become late: " + p.newly_late.join(", ") + "." :
      "No other order becomes late.", p.newly_late.length ? "plan-warning" : "fine-print"));
    if (p.moved && p.moved.length) {
      var table = el("table", undefined, "table plan-moves"), head = el("tr"), body = el("tbody");
      ["Also moves", "Was", "New finish"].forEach(function (name) { var th = el("th", name); th.scope = "col"; head.appendChild(th); });
      p.moved.forEach(function (m) {
        var row = el("tr");
        row.appendChild(el("td", m.reference));
        row.appendChild(el("td", m.was));
        row.appendChild(el("td", m.now + (m.slack < 0 ? ", " + (-m.slack) + " d late" : ""), m.slack < 0 ? "is-late" : ""));
        body.appendChild(row);
      });
      var top = el("thead"); top.appendChild(head); table.appendChild(top); table.appendChild(body);
      var scroll = el("div", undefined, "plan-moves-wrap"); scroll.tabIndex = 0; scroll.appendChild(table);
      drawerBody.appendChild(scroll);
    }
    drawer.hidden = false;
    applyButton.focus();
  }
  function closeDrawer() {
    drawer.hidden = true;
    if (pending && pending.card) pending.card.focus();
    pending = null;
  }
  drawer.querySelector("[data-drawer-cancel]").addEventListener("click", closeDrawer);
  applyButton.addEventListener("click", function () {
    if (!pending) return;
    applyButton.disabled = true;
    fetch(base + pending.card.getAttribute("data-order") + "/change", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRFToken": csrf },
      body: JSON.stringify({ priority: pending.priority, lines: pending.lines, version: pending.version })
    })
      .then(function (r) { return r.json().then(function (body) { return { ok: r.ok, body: body }; }); })
      .then(function (res) {
        applyButton.disabled = false;
        if (!res.ok) { say(res.body.error || "The change was refused.", true); closeDrawer(); return; }
        window.location.reload();
      })
      .catch(function () { applyButton.disabled = false; say("Could not reach the server; try again.", true); });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      if (!drawer.hidden) closeDrawer();
      if (picked) { picked.classList.remove("is-picked"); picked = null; say("Move cancelled."); }
    }
  });

  // On a phone only one lane fits: start at the first one with a late order.
  var firstLate = lanes.querySelector(".plan-card.is-late");
  if (firstLate && lanes.scrollWidth > lanes.clientWidth) {
    lanes.scrollLeft = firstLate.closest(".plan-lane").offsetLeft - lanes.offsetLeft;
  }

  if (!canPlan) return;

  // ---------- Sewing lines stepper ----------
  lanes.addEventListener("click", function (e) {
    var step = e.target.closest("[data-lines-step]");
    if (!step) return;
    var card = step.closest(".plan-card");
    var lines = Number(card.getAttribute("data-lines")) + Number(step.getAttribute("data-lines-step"));
    if (lines < 1 || lines > 20) return;
    preview(card, card.getAttribute("data-priority"), lines);
  });

  function dropOn(card, lane) {
    if (!lane) return;
    var priority = lane.getAttribute("data-lane");
    if (holds(lane, card.getAttribute("data-priority"))) { say("That order is already in this lane."); return; }
    preview(card, priority, card.getAttribute("data-lines"));
  }
  // Tap or click a card: choose the lane from buttons. The way to move an order on a phone,
  // where the other lanes are off the screen.
  function choose(card) {
    pending = { card: card };
    applyButton.hidden = true;
    drawerTitle.textContent = "Move " + card.querySelector(".plan-card-title a").textContent + " to";
    drawerBody.textContent = "";
    var row = el("div", undefined, "plan-choices");
    lanes.querySelectorAll(".plan-lane").forEach(function (lane) {
      if (holds(lane, card.getAttribute("data-priority"))) return;
      var button = el("button", lane.querySelector(".lane-head strong").textContent, "btn btn-outline-secondary");
      button.type = "button";
      button.addEventListener("click", function () { dropOn(card, lane); });
      row.appendChild(button);
    });
    drawerBody.appendChild(row);
    drawer.hidden = false;
    row.querySelector("button").focus();
  }
  var dragged = false;
  lanes.addEventListener("click", function (e) {
    if (dragged) { dragged = false; return; }
    var card = e.target.closest(".plan-card");
    if (movable(card) && !e.target.closest("a, button, form")) choose(card);
  });
  function movable(card) { return card && !card.classList.contains("is-fixed"); }

  // ---------- Drag with mouse, pen or touch ----------
  lanes.addEventListener("pointerdown", function (e) {
    var card = e.target.closest(".plan-card");
    if (!movable(card) || e.button > 0 || e.target.closest("a, button, form")) return;
    // On touch screens drag by the grip, so the page still scrolls normally.
    if (e.pointerType === "touch" && !e.target.closest(".plan-grip")) return;
    dragged = false;
    dragging = { card: card, x: e.clientX, y: e.clientY, moved: false, ghost: null, over: null };
  });
  document.addEventListener("pointermove", function (e) {
    if (!dragging) return;
    if (!dragging.moved) {
      if (Math.abs(e.clientX - dragging.x) + Math.abs(e.clientY - dragging.y) < 6) return;
      dragging.moved = dragged = true;
      var box = dragging.card.getBoundingClientRect();
      dragging.ghost = dragging.card.cloneNode(true);
      dragging.ghost.className = "plan-card is-ghost";
      dragging.ghost.style.width = box.width + "px";
      dragging.dx = e.clientX - box.left; dragging.dy = e.clientY - box.top;
      document.body.appendChild(dragging.ghost);
      dragging.card.classList.add("is-lifted");
      lanes.classList.add("is-dragging");
    }
    e.preventDefault();
    dragging.ghost.style.transform = "translate(" + (e.clientX - dragging.dx) + "px," + (e.clientY - dragging.dy) + "px) rotate(-2deg)";
    var under = document.elementFromPoint(e.clientX, e.clientY);
    var lane = under && under.closest(".plan-lane");
    if (dragging.over && dragging.over !== lane) dragging.over.classList.remove("is-target");
    if (lane) lane.classList.add("is-target");
    dragging.over = lane;
  });
  function endDrag() {
    if (!dragging) return;
    var d = dragging; dragging = null;
    if (!d.moved) return;
    d.ghost.remove();
    d.card.classList.remove("is-lifted");
    lanes.classList.remove("is-dragging");
    if (d.over) d.over.classList.remove("is-target");
    dropOn(d.card, d.over);
  }
  document.addEventListener("pointerup", endDrag);
  document.addEventListener("pointercancel", function () {
    if (!dragging) return;
    if (dragging.ghost) dragging.ghost.remove();
    dragging.card.classList.remove("is-lifted");
    lanes.classList.remove("is-dragging");
    dragging = null;
  });

  // ---------- Keyboard and tap: pick a card, then choose a lane ----------
  lanes.addEventListener("keydown", function (e) {
    if (e.key !== "Enter" && e.key !== " ") return;
    if (e.target.closest("a, button, input")) return;
    var card = e.target.closest(".plan-card");
    var lane = e.target.closest(".plan-lane");
    if (card && e.target === card && movable(card)) {
      e.preventDefault();
      if (picked) picked.classList.remove("is-picked");
      picked = card; card.classList.add("is-picked");
      say("Picked " + card.querySelector(".plan-card-title a").textContent + ". Move to a lane and press Enter.");
    } else if (lane && e.target === lane && picked) {
      e.preventDefault();
      var chosen = picked; picked.classList.remove("is-picked"); picked = null;
      dropOn(chosen, lane);
    }
  });
})();
