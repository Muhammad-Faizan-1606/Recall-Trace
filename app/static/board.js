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
  // On a phone the result is a sheet at the bottom of the screen. It moves to the body, because
  // the page sections keep a transform from their entrance that would trap a fixed panel.
  var small = window.matchMedia("(max-width: 760px)");
  var calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  if (small.matches) document.body.appendChild(drawer);
  var pending = null, dragging = null, picked = null;
  function laneName(priority) {
    var lane = laneOf(priority);
    return lane ? lane.querySelector(".lane-head strong").textContent : "priority " + priority;
  }
  function laneOf(priority) {
    return Array.prototype.find.call(lanes.querySelectorAll("[data-holds]"), function (lane) { return holds(lane, priority); });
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
  var client = "";
  function filter() {
    var words = (search && search.value || "").trim().toLowerCase();
    document.querySelectorAll(".plan-card, [data-plan-row]").forEach(function (n) {
      var show = (!client || n.getAttribute("data-client") === client) &&
        (!words || n.getAttribute("data-text").indexOf(words) !== -1);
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
  function days(n) { return n < 0 ? (-n) + (n === -1 ? " day late" : " days late") : n + (n === 1 ? " day spare" : " days spare"); }
  function change(p) {
    var parts = [];
    if (!pending.stays) parts.push("move it to " + laneName(p.priority));
    if (p.lines !== p.was_lines) parts.push("give it " + p.lines + " lines instead of " + p.was_lines);
    return parts.join(" and ");
  }

  // The order's finish and ship dates on one line. The finish mark travels from the old date to
  // the new one while the number above counts with it.
  function timeline(p, number) {
    var at = function (iso) { return Date.parse(iso) / 864e5; };
    var was = at(p.was || p.finish), now = at(p.finish), ships = at(p.ships);
    var first = Math.min(was, now, ships) - 2, span = Math.max(was, now, ships) + 2 - first;
    var place = function (day) { return (day - first) / span * 100 + "%"; };
    var box = el("div", undefined, "trip"), track = el("div", undefined, "trip-track");
    var over = el("span", undefined, "trip-over"); over.style.left = place(ships);
    var path = el("span", undefined, "trip-path");
    var flag = el("span", "Ships " + p.ships_text, "trip-flag"); flag.style.left = place(ships);
    var ghost = el("span", undefined, "trip-was"); ghost.style.left = place(was);
    var mark = el("span", undefined, "trip-now");
    var tip = el("span", undefined, "trip-tip"); mark.appendChild(tip);
    [over, path, ghost, flag, mark].forEach(function (n) { track.appendChild(n); });
    box.appendChild(track);
    var date = function (day) {
      return new Date(Math.round(day) * 864e5).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
    };
    function draw(day) {
      var spare = Math.round(ships - day);
      mark.style.left = place(day);
      path.style.left = place(Math.min(was, day)); path.style.width = Math.abs(was - day) / span * 100 + "%";
      tip.textContent = "Ready " + date(day);
      number.textContent = days(spare);
      box.classList.toggle("is-late", spare < 0);
      number.classList.toggle("is-late", spare < 0);
    }
    if (calm.matches || was === now) { draw(now); return box; }
    draw(was);
    var began = null, length = 1300;
    window.setTimeout(function () {
      window.requestAnimationFrame(function step(time) {
        if (began === null) began = time;
        var t = Math.min(1, (time - began) / length), ease = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
        draw(was + (now - was) * ease);
        if (t < 1) window.requestAnimationFrame(step);
        else if (ships >= now) number.classList.add("is-landed");
      });
    }, 450);
    return box;
  }

  function showDrawer(card, p, suggested) {
    unsettle();
    var stays = holds(laneOf(p.priority), p.was_priority);
    pending = { card: card, priority: p.priority, lines: p.lines, version: p.version, stays: stays };
    applyButton.hidden = false;
    applyButton.textContent = "Save the plan";
    drawerBody.textContent = "";
    drawer.className = "plan-result";
    var what = change(p);
    drawerTitle.textContent = suggested ? "Suggested fix for " + p.reference + ": " + what
      : p.reference + ": " + what;
    if (!p.finish) {
      drawerBody.appendChild(el("p", "This change leaves the order without a complete plan."));
    } else {
      var head = el("div", undefined, "trip-head");
      if (p.was) {
        var before = el("div", undefined, "trip-before");
        before.appendChild(el("span", "Now"));
        before.appendChild(el("strong", days(p.was_slack)));
        head.appendChild(before);
      }
      var after = el("div", undefined, "trip-after"), number = el("strong");
      after.appendChild(el("span", "After this change")); after.appendChild(number);
      head.appendChild(after);
      drawerBody.appendChild(head);
      drawerBody.appendChild(timeline(p, number));
      drawerBody.appendChild(el("p", "Ready " + p.finish_text + ", " + days(p.slack) + ".", "visually-hidden"));
    }
    var others = p.moved ? p.moved.length : 0;
    if (p.newly_late.length) {
      drawerBody.appendChild(el("p", "This makes " + p.newly_late.join(", ") + " late.", "plan-warning"));
    } else if (!others) {
      drawerBody.appendChild(el("p", "No other order moves.", "trip-others"));
    }
    if (others) {
      var more = el("details", undefined, "quiet-details trip-others");
      more.appendChild(el("summary", others + " other order" + (others !== 1 ? "s move" : " moves") + (p.newly_late.length ? "" : ". No new order becomes late")));
      var table = el("table", undefined, "table plan-moves"), top = el("tr"), body = el("tbody");
      ["Order", "Ready now", "Ready after"].forEach(function (name) { var th = el("th", name); th.scope = "col"; top.appendChild(th); });
      p.moved.forEach(function (m) {
        var row = el("tr");
        row.appendChild(el("td", m.reference));
        row.appendChild(el("td", m.was));
        row.appendChild(el("td", m.now + (m.slack < 0 ? ", " + days(m.slack) : ""), m.slack < 0 ? "is-late" : ""));
        body.appendChild(row);
      });
      var thead = el("thead"); thead.appendChild(top); table.appendChild(thead); table.appendChild(body);
      var scroll = el("div", undefined, "plan-moves-wrap"); scroll.tabIndex = 0; scroll.appendChild(table);
      more.appendChild(scroll);
      drawerBody.appendChild(more);
    }
    if (!stays) settle(card, laneOf(p.priority));
    drawer.hidden = false;
    if (!small.matches) drawer.scrollIntoView({ block: "nearest", behavior: calm.matches ? "auto" : "smooth" });
    applyButton.focus({ preventScroll: true });
  }

  // While the result is open the card waits in its new lane; Cancel puts it back.
  function settle(card, lane) {
    unsettle();
    pending.home = [card.parentNode, card.nextSibling];
    lane.querySelector(".lane-cards").prepend(card);
    card.classList.add("is-tentative");
  }
  function unsettle() {
    document.querySelectorAll(".plan-card.is-tentative").forEach(function (card) { card.classList.remove("is-tentative"); });
    if (pending && pending.home) { pending.home[0].insertBefore(pending.card, pending.home[1]); pending.home = null; }
  }
  function closeDrawer() {
    drawer.hidden = true;
    unsettle();
    if (pending && pending.card) pending.card.focus({ preventScroll: true });
    pending = null;
  }

  // ---------- "Fix late orders": the app suggests the smallest change that works ----------
  var fix = document.querySelector("[data-plan-fix]");
  function suggest() {
    fix.disabled = true; fix.textContent = "Finding a fix";
    fetch(fix.getAttribute("data-plan-fix"), { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) { return r.json().then(function (body) { return { ok: r.ok, body: body }; }); })
      .then(function (res) {
        var card = res.ok && lanes.querySelector('[data-order="' + res.body.order + '"]');
        if (!card) { say(res.body.error || "Could not find a fix; reload the page.", true); return; }
        if (pending) closeDrawer();
        showDrawer(card, res.body, true);
      })
      .catch(function () { say("Could not reach the server; try again.", true); })
      .then(function () { fix.disabled = false; fix.textContent = "Fix late orders"; });
  }
  if (fix) {
    fix.addEventListener("click", suggest);
    if (/[?&]fix=1/.test(window.location.search)) suggest();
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
        drawer.classList.add("is-saved");
        drawerTitle.textContent = "Saved";
        // Without ?fix=1, so the next suggestion comes only when it is asked for.
        window.setTimeout(function () { window.location.assign(window.location.pathname + (/levels=5/.test(window.location.search) ? "?levels=5" : "")); }, calm.matches ? 0 : 700);
      })
      .catch(function () { applyButton.disabled = false; say("Could not reach the server; try again.", true); });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      if (!drawer.hidden) closeDrawer();
      if (picked) { picked.classList.remove("is-picked"); picked = null; say("Move cancelled."); }
    }
  });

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
    if (!lane || !lane.hasAttribute("data-lane")) return;
    var priority = lane.getAttribute("data-lane");
    if (holds(lane, card.getAttribute("data-priority"))) {
      say(card.classList.contains("is-late")
        ? "It is already set to " + laneName(priority) + " and will still be late. Try an earlier lane, or more lines."
        : "That order is already in this lane.");
      return;
    }
    preview(card, priority, card.getAttribute("data-lines"));
  }
  // Tap or click a card: choose the lane from buttons. The way to move an order on a phone,
  // where the other lanes are off the screen.
  function choose(card) {
    if (pending) closeDrawer();
    pending = { card: card };
    drawer.className = "plan-result is-choice";
    applyButton.hidden = true;
    drawerTitle.textContent = "Move " + card.querySelector(".plan-card-title a").textContent + " to";
    drawerBody.textContent = "";
    var row = el("div", undefined, "plan-choices");
    lanes.querySelectorAll("[data-lane]").forEach(function (lane) {
      if (holds(lane, card.getAttribute("data-priority"))) return;
      var button = el("button", lane.querySelector(".lane-head strong").textContent, "btn btn-outline-secondary");
      button.type = "button";
      button.addEventListener("click", function () { dropOn(card, lane); });
      row.appendChild(button);
    });
    drawerBody.appendChild(row);
    drawer.hidden = false;
    if (!small.matches) drawer.scrollIntoView({ block: "nearest" });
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
    var lane = under && under.closest(".plan-lane[data-lane]");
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
