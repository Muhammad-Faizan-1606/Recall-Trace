// Follow a yarn lot: the lot leaves the store, splits into the orders it was knitted for, and
// travels through dyeing, cutting and packing to the trucks. The figures are the server's.
(function () {
  "use strict";
  var pick = document.querySelector("[data-lot-pick]");
  if (pick) pick.addEventListener("change", function () { pick.submit(); });
  var stage = document.querySelector("[data-route]");
  if (!stage) return;
  var svg = stage.querySelector("[data-route-scene]"), again = stage.querySelector("[data-route-again]");
  var data = JSON.parse(stage.getAttribute("data-route"));
  var NS = "http://www.w3.org/2000/svg";
  var REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---------- Geometry (the same projection as the 3D factory) ----------
  var U = 22, COS = Math.cos(Math.PI / 6), SIN = Math.sin(Math.PI / 6), GAP = 5.2;
  var lanes = data.lanes, middle = (lanes.length - 1) * GAP / 2;
  var AT = { yarn: 0, dyed: 8.5, cut: 15, packed: 21.5, shipped: 28.5 };
  function P(x, y, z) { return [(x - y) * U * COS, (x + y) * U * SIN - (z || 0) * U]; }
  function pts(list) { return list.map(function (p) { return p[0].toFixed(1) + "," + p[1].toFixed(1); }).join(" "); }
  function el(name, attrs, parent) {
    var node = document.createElementNS(NS, name);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    if (parent) parent.appendChild(node);
    return node;
  }
  function box(parent, x, y, z, w, d, h) {
    el("polygon", { "class": "side-a", points: pts([P(x, y + d, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x, y + d, z + h)]) }, parent);
    el("polygon", { "class": "side-b", points: pts([P(x + w, y, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x + w, y, z + h)]) }, parent);
    el("polygon", { "class": "side-c", points: pts([P(x, y, z + h), P(x + w, y, z + h), P(x + w, y + d, z + h), P(x, y + d, z + h)]) }, parent);
  }
  function cylinder(parent, x, y, z, radius, h) {
    var a = P(x, y, z), b = P(x, y, z + h), rx = radius * U * 1.22, ry = radius * U * 0.7;
    el("path", { "class": "side-a", d: "M" + (a[0] - rx) + " " + a[1] + "A" + rx + " " + ry + " 0 0 0 " + (a[0] + rx) + " " + a[1] + "V" + b[1] + "H" + (b[0] - rx) + "Z" }, parent);
    el("ellipse", { "class": "side-c", cx: b[0], cy: b[1], rx: rx, ry: ry }, parent);
    el("ellipse", { "class": "side-b", cx: b[0], cy: b[1], rx: rx * 0.28, ry: ry * 0.28 }, parent);
  }

  var tags = [];
  // ---------- Ground, with one band for each step ----------
  var ground = el("g", {}, svg), roads = el("g", {}, svg), things = el("g", {}, svg), labels = el("g", {}, svg);
  var y0 = -2.6, y1 = middle * 2 + 2.8;
  el("polygon", { "class": "iso-ground", points: pts([P(-3, y0), P(34, y0), P(34, y1), P(-3, y1)]) }, ground);
  [["Yarn", "yarn"], ["Dyed fabric", "dyed"], ["Cut", "cut"], ["Packed", "packed"], ["Shipped", "shipped"]].forEach(function (step, index) {
    var x = AT[step[1]];
    if (index % 2) el("polygon", { "class": "route-band", points: pts([P(x - 3.2, y0), P(x + 3.2, y0), P(x + 3.2, y1), P(x - 3.2, y1)]) }, ground);
    var at = P(x, y1 + 0.5);
    el("text", { "class": "route-step", x: at[0], y: at[1] + 20, "text-anchor": "middle" }, ground).textContent = step[0];
  });

  // A label stands on a post above its object, or beside it at the end of a lane.
  function label(x, y, z, title, figure, tone, beside) {
    var at = P(x, y, z), g = el("g", { "class": "route-label is-" + tone, transform: "translate(" + at[0].toFixed(1) + " " + at[1].toFixed(1) + ")" }, labels);
    var inner = el("g", {}, g);
    if (!beside) el("path", { "class": "iso-post", d: "M0 -12V0" }, inner);
    var card = el("rect", { "class": "iso-label-bg", rx: 11 }, inner);
    var name = el("text", { "class": "iso-name", "text-anchor": "middle" }, inner);
    name.textContent = title;
    var value = figure ? el("text", { "class": "iso-figure", "text-anchor": "middle" }, inner) : null;
    if (value) value.textContent = figure;
    tags.push({ card: card, name: name, value: value, beside: beside, scale: inner });
    return g;
  }
  function drawTag(tag, compact, size) {
    var bare = compact && tag.value; // a phone: the number alone, the list below has the names
    tag.name.style.display = bare ? "none" : "";
    var width = Math.max(bare ? 0 : tag.name.getComputedTextLength(), tag.value ? tag.value.getComputedTextLength() : 0) + 24;
    var tall = tag.value && !bare ? 44 : 28, middleX = tag.beside ? width / 2 : 0, top = tag.beside ? -tall / 2 : -10 - tall;
    tag.card.setAttribute("x", middleX - width / 2); tag.card.setAttribute("y", top);
    tag.card.setAttribute("width", width); tag.card.setAttribute("height", tall);
    tag.name.setAttribute("x", middleX); tag.name.setAttribute("y", top + 18);
    if (tag.value) { tag.value.setAttribute("x", middleX); tag.value.setAttribute("y", top + (bare ? 20 : 36)); }
    tag.scale.setAttribute("transform", "scale(" + size.toFixed(2) + ")");
  }
  function thing(kind) { return el("g", { "class": "route-thing is-" + kind }, things); }
  function road(from, to, points) {
    var d = "M" + points.map(function (p) { var q = P(p[0], p[1], 0.02); return q[0].toFixed(1) + " " + q[1].toFixed(1); }).join("L");
    el("path", { "class": "iso-belt", d: d }, roads);
    var glow = el("path", { "class": "route-glow", d: d }, roads);
    var length = glow.getTotalLength();
    glow.style.strokeDasharray = length + " " + length;
    return { glow: glow, length: length, flow: el("path", { "class": "iso-lane route-flow", d: d }, roads) };
  }

  // ---------- The store and one lane for each order ----------
  var store = thing("yarn");
  [[-0.9, -0.9], [0.7, -0.9], [-0.9, 0.7], [0.7, 0.7]].forEach(function (o) { cylinder(store, AT.yarn + o[0], middle + o[1], 0, 0.62, 1.3); });
  cylinder(store, AT.yarn - 0.1, middle - 0.1, 1.3, 0.62, 1.3);
  var storeLabel = label(AT.yarn, middle, 3, data.lot, "", "lot");
  var steps = []; // [delay step, function when reached]
  lanes.forEach(function (lane, index) {
    var y = index * GAP;
    var last = lane.shipped ? "shipped" : lane.packed ? "packed" : lane.cut ? "cut" : "dyed";
    var parts = [];
    var first = y === middle ? [[1.8, y], [AT.dyed - 1.4, y]] : [[1.8, middle], [4.2, middle], [4.2, y], [AT.dyed - 1.4, y]];
    parts.push({ road: road("yarn", "dyed", first), node: thing("dyed") });
    [0, 1.05].forEach(function (dy) { cylinder(parts[0].node, AT.dyed, y - 0.5 + dy, 0, 0.55, 1.1); });
    if (last !== "dyed") {
      parts.push({ road: road("dyed", "cut", [[AT.dyed + 1.4, y], [AT.cut - 1.4, y]]), node: thing("cut") });
      for (var k = 0; k < 4; k += 1) box(parts[1].node, AT.cut - 1.1, y - 0.8, k * 0.3, 2.2, 1.6, 0.22);
    }
    if (last === "packed" || last === "shipped") {
      parts.push({ road: road("cut", "packed", [[AT.cut + 1.4, y], [AT.packed - 1.4, y]]), node: thing("packed") });
      [[-1.1, -0.9, 0], [0.05, -0.9, 0], [-1.1, 0.1, 0], [0.05, 0.1, 0], [-0.5, -0.4, 0.9]].forEach(function (b) { box(parts[2].node, AT.packed + b[0], y + b[1], b[2], 1.05, 0.95, 0.85); });
    }
    if (last === "shipped") {
      parts.push({ road: road("packed", "shipped", [[AT.packed + 1.4, y], [AT.shipped - 1.8, y]]), node: thing("truck") });
      box(parts[3].node, AT.shipped - 1.7, y - 0.8, 0.25, 2.5, 1.6, 1.7);
      box(parts[3].node, AT.shipped + 0.9, y - 0.7, 0.25, 0.9, 1.4, 1.15);
    }
    var name = label(AT.dyed, y - 0.4, 1.3, lane.order, "", "name");
    var end = lane.shipped ? label(AT.shipped + 2.3, y - 0.6, 0.8, lane.customer, lane.shipped.toLocaleString() + " shipped", "gone", true)
      : label(AT[last] + 1.7, y + 1.5, 0.1, "Still in the factory", lane.inside ? lane.inside.toLocaleString() + " pieces" : "dyed fabric", "here", true);
    parts.forEach(function (part, at) {
      steps.push({ at: at, part: part, name: at === 0 ? name : null, end: at === parts.length - 1 ? end : null });
    });
  });

  // Labels keep a readable size, and the drawing leaves room for them. Two passes settle both.
  function fit() {
    var compact = svg.clientWidth < 620, scale = 1;
    stage.classList.toggle("is-compact", compact);
    for (var pass = 0; pass < 3; pass += 1) {
      var size = Math.max(0.9, Math.min(1.9, 0.95 / scale));
      tags.forEach(function (tag) { drawTag(tag, compact, size); });
      var box = svg.getBBox();
      svg.setAttribute("viewBox", [box.x - 16, box.y - 14, box.width + 32, box.height + 28].map(Math.round).join(" "));
      scale = Math.min(svg.clientWidth / (box.width + 32), svg.clientHeight / (box.height + 28));
    }
  }
  fit(); window.addEventListener("resize", fit);

  // ---------- The journey ----------
  var timers = [], EACH = 1100;
  function reach(step) {
    step.part.node.classList.add("is-reached"); step.part.road.flow.classList.add("is-moving");
    if (step.name) step.name.classList.add("is-reached");
    if (step.end) step.end.classList.add("is-reached");
  }
  function play() {
    timers.forEach(window.clearTimeout); timers = [];
    svg.querySelectorAll(".is-reached, .is-moving").forEach(function (n) { n.classList.remove("is-reached", "is-moving"); });
    steps.forEach(function (s) { var g = s.part.road.glow; g.style.transition = "none"; g.style.strokeDashoffset = REDUCED ? 0 : s.part.road.length; });
    store.classList.add("is-reached"); storeLabel.classList.add("is-reached");
    if (REDUCED) { steps.forEach(reach); return; }
    void svg.getBoundingClientRect();
    steps.forEach(function (s) {
      timers.push(window.setTimeout(function () {
        s.part.road.glow.style.transition = "stroke-dashoffset " + (EACH - 100) + "ms ease-in-out";
        s.part.road.glow.style.strokeDashoffset = 0;
      }, 500 + s.at * EACH));
      timers.push(window.setTimeout(function () { reach(s); }, 500 + (s.at + 1) * EACH - 150));
    });
  }
  if (!REDUCED) { again.hidden = false; again.addEventListener("click", play); }
  play();
})();
