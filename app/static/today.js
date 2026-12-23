// Today, while it is open: what someone records on the floor shows here within seconds.
// Every figure comes from the server; this only asks for it and points at what changed.
(function () {
  "use strict";
  var three = document.querySelector("[data-pulse]");
  if (!three) return;
  // Each ask costs the server a little, so a screen nobody is near slows down and then rests.
  var EVERY_MS = 4000, BUSY_MS = 30 * 60000, SLOW_MS = 60000, REST_MS = 2 * 60 * 60000;
  var used = Date.now(), asked = 0, resting = document.querySelector("[data-resting]");
  var opened = Number(three.getAttribute("data-total")), seen = null, asking = false;
  var strip = document.querySelector("[data-just-now]"), added = three.querySelector("[data-added]");
  var link = strip.querySelector("[data-just-link]");

  function rupees(value) {
    if (value >= 99950) return "Rs " + (value / 100000).toFixed(1) + " lakh";
    return "Rs " + (value >= 1000 ? Math.round(value / 100) * 100 : Math.round(value)).toLocaleString("en-US");
  }
  function restart(node, name) { node.classList.remove(name); void node.offsetWidth; node.classList.add(name); }
  function show(data) {
    three.querySelectorAll("[data-figure]").forEach(function (node) {
      var value = data.figures[node.getAttribute("data-figure")];
      if (value === null || value === undefined || node.textContent === String(value)) return;
      node.textContent = value;
      restart(node, "is-new");
    });
    var more = data.figures.total - opened;
    added.hidden = more < 1;
    if (more >= 1) { added.textContent = "+ " + rupees(more) + " since you opened this"; restart(added, "is-new"); }
    strip.querySelector("[data-just-text]").textContent = data.text;
    link.hidden = !data.href;
    if (data.href) { link.href = data.href; link.textContent = data.link; }
    strip.hidden = false;
    restart(strip, "is-new");
    window.dispatchEvent(new CustomEvent("factory:fresh", { detail: "sewing" }));
    window.dispatchEvent(new Event("factory:changed"));
  }
  function ask() {
    var idle = Date.now() - used;
    resting.hidden = idle < REST_MS;
    if (document.hidden || asking || idle >= REST_MS) return;
    if (idle >= BUSY_MS && Date.now() - asked < SLOW_MS) return;
    asking = true; asked = Date.now();
    fetch(three.getAttribute("data-pulse") + "?seen=" + encodeURIComponent(seen || ""), { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) {
        // Signed out, or the demo was started over: open the page the server points to.
        if (r.redirected) { window.location.assign(r.url); throw new Error("moved"); }
        if (!r.ok) throw new Error(r.status);
        return r.json();
      })
      .then(function (data) {
        var first = seen === null;
        if (!first && data.key !== seen && data.figures) { used = Date.now(); show(data); }
        seen = data.key;
      })
      .catch(function () { /* The next ask tries again. */ })
      .then(function () { asking = false; });
  }
  ask();
  window.setInterval(ask, EVERY_MS);
  document.addEventListener("visibilitychange", ask);
  ["pointerdown", "pointermove", "keydown", "wheel", "touchstart"].forEach(function (name) {
    window.addEventListener(name, function () {
      var slept = Date.now() - used >= BUSY_MS;
      used = Date.now();
      if (slept) ask();
    }, { passive: true });
  });
})();
