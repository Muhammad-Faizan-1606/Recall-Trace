// Today, while it is open: what someone records on the floor shows here within seconds.
// Every figure comes from the server; this only asks for it and points at what changed.
(function () {
  "use strict";
  var three = document.querySelector("[data-pulse]");
  if (!three) return;
  var EVERY_MS = 4000;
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
    if (document.hidden || asking) return;
    asking = true;
    fetch(three.getAttribute("data-pulse") + "?seen=" + encodeURIComponent(seen || ""), { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (data) {
        var first = seen === null;
        if (!first && data.key !== seen && data.figures) show(data);
        seen = data.key;
      })
      .catch(function () { /* The next ask tries again. */ })
      .then(function () { asking = false; });
  }
  ask();
  window.setInterval(ask, EVERY_MS);
  document.addEventListener("visibilitychange", ask);
})();
