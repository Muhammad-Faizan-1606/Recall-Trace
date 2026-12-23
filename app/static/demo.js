// Starting the demo over: ask the server for one short part after another, then swap.
(function () {
  "use strict";
  var form = document.querySelector("[data-demo-build]");
  if (!form) return;
  var steps = Number(form.getAttribute("data-steps")), button = form.querySelector("button");
  var box = form.querySelector("[data-demo-progress]"), bar = box.querySelector("progress"), now = box.querySelector("[data-demo-now]");
  function part(step) {
    var data = new FormData(form);
    if (step !== null) data.append("step", step);
    return fetch(form.getAttribute("data-demo-build"), { method: "POST", body: data, credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (body) { if (!r.ok) throw new Error(body.error || "It stopped. Press the button to try again."); return body; }); });
  }
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    button.disabled = true; box.hidden = false; bar.value = 0; now.textContent = "Preparing a new copy";
    var chain = part(null);
    for (var i = 0; i < steps; i += 1) {
      (function (step) {
        chain = chain.then(function (body) { now.textContent = body.next; return part(step); })
          .then(function (body) { bar.value = step + 1; return body; });
      })(i);
    }
    chain.then(function () { now.textContent = "Ready"; form.submit(); })
      .catch(function (error) { now.textContent = error.message; button.disabled = false; });
  });
})();
