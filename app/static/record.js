// Phone screens for recording at a line: a number pad, plus and minus buttons, and defects
// counted by tapping. The forms are ordinary forms; this only makes them quicker with a thumb.
(function () {
  "use strict";
  var form = document.querySelector("[data-record]");
  if (!form) return;
  form.querySelectorAll("[data-step], [data-pad], [data-fill]").forEach(function (n) { n.hidden = false; });

  // ---------- Number pad: the phone's own keyboard stays down ----------
  var target = form.querySelector("[data-pad-target]");
  if (target) {
    target.setAttribute("inputmode", "none");
    form.addEventListener("click", function (event) {
      var key = event.target.closest("[data-key]"), fill = event.target.closest("[data-fill]");
      if (fill) target.value = fill.getAttribute("data-fill");
      if (!key) return;
      key = key.getAttribute("data-key");
      if (key === "clear") target.value = "";
      else if (key === "back") target.value = target.value.slice(0, -1);
      else if (target.value.length < 5) target.value = String(Number(target.value + key));
    });
  }

  // ---------- Plus and minus ----------
  form.addEventListener("click", function (event) {
    var button = event.target.closest("[data-step]");
    if (!button) return;
    var field = document.getElementById(button.getAttribute("data-for"));
    field.value = Math.max(0, Number(field.value || 0) + Number(button.getAttribute("data-step")));
    field.dispatchEvent(new Event("change", { bubbles: true }));
  });

  // ---------- Defects: every tap is one more ----------
  var fields = form.querySelector("[data-defect-fields]");
  if (!fields) return;
  var most = Number(form.getAttribute("data-most-defects")), counts = {}, typed = false;
  var note = form.querySelector("[data-defect-note]"), defective = document.getElementById("defective");
  defective.addEventListener("change", function () { typed = true; });
  function draw() {
    var codes = Object.keys(counts).filter(function (code) { return counts[code]; });
    var total = codes.reduce(function (sum, code) { return sum + counts[code]; }, 0);
    fields.textContent = "";
    codes.forEach(function (code, index) {
      [["defect_code_", code], ["defect_count_", counts[code]]].forEach(function (pair) {
        var input = document.createElement("input");
        input.type = "hidden"; input.name = pair[0] + (index + 1); input.value = pair[1];
        fields.appendChild(input);
      });
    });
    form.querySelectorAll("[data-defect]").forEach(function (tile) {
      var n = counts[tile.getAttribute("data-defect")] || 0, badge = tile.querySelector("[data-defect-count]");
      badge.textContent = n; badge.hidden = !n;
      tile.querySelector("[data-defect-less]").hidden = !n;
      tile.classList.toggle("is-on", !!n);
      tile.querySelector("[data-defect-add]").disabled = !n && codes.length >= most;
    });
    // Until the person corrects it, assume each defect was on its own piece.
    if (!typed || Number(defective.value) > total) defective.value = total;
    note.textContent = !total ? "" : total === 1 ? form.getAttribute("data-one-defect")
      : form.getAttribute("data-many-defects").replace("{n}", total);
  }
  form.addEventListener("click", function (event) {
    var add = event.target.closest("[data-defect-add]"), less = event.target.closest("[data-defect-less]");
    if (!add && !less) return;
    var code = event.target.closest("[data-defect]").getAttribute("data-defect");
    counts[code] = Math.max(0, (counts[code] || 0) + (add ? 1 : -1));
    draw();
  });
})();
