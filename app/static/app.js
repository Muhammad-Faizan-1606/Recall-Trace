/* Small progressive enhancements; every page works without this file. */
(function () {
  "use strict";

  // Ask before destructive actions (delete, archive, remove, revoke, reject).
  // A RecallTrace dialog names the action and the record; browsers without <dialog>
  // fall back to the plain confirm box. The server still checks every request.
  var confirmDialog = null;

  // Which record is about to change: a data-record label if the template gives one,
  // else the first table cell in the row that is not just a number, else the page title.
  function recordName(button) {
    var labelled = button.closest("[data-record]");
    var text = labelled ? labelled.getAttribute("data-record") : "";
    var row = button.closest("tr");
    if (!text && row) {
      Array.prototype.some.call(row.querySelectorAll("th, td"), function (cell) {
        var value = cell.contains(button) ? "" : cell.textContent.replace(/\s+/g, " ").trim();
        if (value && !/^[\d.,\s%-]+$/.test(value)) { text = value; return true; }
        return false;
      });
    }
    var heading = document.querySelector("main h1");
    text = text || (heading && heading.textContent) || "";
    text = text.replace(/\s+/g, " ").trim();
    return text.length > 60 ? text.slice(0, 57) + "…" : text;
  }

  function buildDialog() {
    var dialog = document.createElement("dialog");
    dialog.className = "rt-dialog";
    dialog.setAttribute("aria-labelledby", "rt-dialog-title");
    dialog.setAttribute("aria-describedby", "rt-dialog-text");
    var form = document.createElement("form");
    form.method = "dialog";
    form.className = "rt-dialog-body";
    var head = document.createElement("div");
    head.className = "rt-dialog-head";
    var mark = document.createElement("span");
    mark.className = "rt-dialog-mark";
    mark.setAttribute("aria-hidden", "true");
    var title = document.createElement("h2");
    title.id = "rt-dialog-title";
    head.append(mark, title);
    var record = document.createElement("p");
    record.className = "rt-dialog-record";
    var text = document.createElement("p");
    text.id = "rt-dialog-text";
    text.className = "rt-dialog-text";
    text.textContent = "Check this is the right record before continuing.";
    var actions = document.createElement("div");
    actions.className = "rt-dialog-actions";
    var cancel = document.createElement("button");
    cancel.className = "btn btn-outline-secondary";
    cancel.value = "cancel";
    cancel.textContent = "Cancel";
    cancel.autofocus = true;
    var go = document.createElement("button");
    go.className = "btn btn-danger";
    go.value = "confirm";
    actions.append(cancel, go);
    form.append(head, record, text, actions);
    dialog.append(form);
    // A click on the dimmed backdrop lands on the dialog itself: treat it as Cancel.
    dialog.addEventListener("click", function (event) { if (event.target === dialog) dialog.close("cancel"); });
    document.body.append(dialog);
    return { dialog: dialog, title: title, record: record, text: text, go: go };
  }

  document.addEventListener("submit", function (event) {
    var form = event.target;
    if ((form.getAttribute("method") || "").toLowerCase() === "dialog") return;
    var button = event.submitter || form.querySelector("button[type=submit], button:not([type])");
    if (!button || !button.matches(".btn-outline-danger, .btn-danger")) return;
    if (form.dataset.confirmed === "1") { delete form.dataset.confirmed; return; }
    var action = button.textContent.replace(/\s+/g, " ").trim();
    if (typeof HTMLDialogElement !== "function" || !form.requestSubmit) {
      if (!window.confirm(action + "?\n\nCheck this is the right record before continuing.")) event.preventDefault();
      return;
    }
    event.preventDefault();
    confirmDialog = confirmDialog || buildDialog();
    var name = recordName(button);
    // A button may explain its own consequence (data-confirm) and give a shorter title
    // and button label; otherwise the dialog repeats the button text.
    var title = button.getAttribute("data-confirm-title");
    var goLabel = button.getAttribute("data-confirm-action");
    confirmDialog.text.textContent = button.getAttribute("data-confirm") || "Check this is the right record before continuing.";
    confirmDialog.title.textContent = title || action + "?";
    confirmDialog.record.textContent = name;
    confirmDialog.record.hidden = !name;
    confirmDialog.go.textContent = goLabel || action;
    confirmDialog.dialog.returnValue = "";
    confirmDialog.dialog.addEventListener("close", function () {
      if (confirmDialog.dialog.returnValue !== "confirm") return;
      form.dataset.confirmed = "1";
      form.requestSubmit(button);
    }, { once: true });
    confirmDialog.dialog.showModal();
  });

  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var root = document.documentElement;

  // Light/dark theme toggle, remembered in this browser. Where supported, the new
  // theme spreads out from the button as a circle.
  function applyTheme(next) {
    root.setAttribute("data-theme", next);
    root.setAttribute("data-bs-theme", next);
    try { localStorage.setItem("recalltrace-theme", next); } catch (error) { /* ignore */ }
  }
  document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
    button.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      if (!document.startViewTransition || reduceMotion) { applyTheme(next); return; }
      var box = button.getBoundingClientRect();
      var x = box.left + box.width / 2, y = box.top + box.height / 2;
      var radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
      root.classList.add("theme-switching");
      var transition = document.startViewTransition(function () { applyTheme(next); });
      transition.ready.then(function () {
        root.animate(
          { clipPath: ["circle(0px at " + x + "px " + y + "px)", "circle(" + radius + "px at " + x + "px " + y + "px)"] },
          { duration: 560, easing: "cubic-bezier(.16, 1, .3, 1)", pseudoElement: "::view-transition-new(root)" }
        );
      });
      transition.finished.then(function () { root.classList.remove("theme-switching"); });
    });
  });

  // Collapse the desktop menu to an icon rail, remembered in this browser.
  function syncCollapse() {
    var collapsed = root.getAttribute("data-sidebar") === "collapsed";
    document.querySelectorAll("[data-sidebar-collapse]").forEach(function (b) {
      b.setAttribute("aria-pressed", collapsed ? "true" : "false");
      var label = collapsed ? "Expand the menu" : "Collapse the menu";
      b.setAttribute("aria-label", label);
      b.title = label;
    });
  }
  document.querySelectorAll("[data-sidebar-collapse]").forEach(function (button) {
    button.addEventListener("click", function () {
      var collapsed = root.getAttribute("data-sidebar") !== "collapsed";
      if (collapsed) root.setAttribute("data-sidebar", "collapsed");
      else root.removeAttribute("data-sidebar");
      try { localStorage.setItem("recalltrace-sidebar", collapsed ? "collapsed" : "open"); } catch (error) { /* ignore */ }
      syncCollapse();
      window.dispatchEvent(new Event("resize"));
    });
  });
  syncCollapse();

  // Slide-out sidebar on small screens.
  var sidebar = document.getElementById("sidebar");
  var backdrop = document.querySelector(".sidebar-backdrop");
  function setMenu(open) {
    if (!sidebar) return;
    document.body.classList.toggle("menu-open", open);
    if (backdrop) backdrop.hidden = !open;
    var opener = document.querySelector("[data-sidebar-open]");
    if (opener) opener.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) { var first = sidebar.querySelector("a, button"); if (first) first.focus(); }
  }
  document.querySelectorAll("[data-sidebar-open]").forEach(function (b) { b.addEventListener("click", function () { setMenu(true); }); });
  document.querySelectorAll("[data-sidebar-close]").forEach(function (b) { b.addEventListener("click", function () { setMenu(false); }); });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && document.body.classList.contains("menu-open")) setMenu(false);
    // "/" focuses the search box, as in many tools.
    if (event.key === "/" && !/input|textarea|select/i.test(document.activeElement.tagName)) {
      var search = document.getElementById("global-search");
      if (search) { event.preventDefault(); search.focus(); }
    }
  });

  // Copy and print helpers for one-time secrets (authenticator key, recovery codes).
  // The buttons are hidden until this script runs, so no dead buttons without it.
  document.querySelectorAll("[data-copy]").forEach(function (button) {
    var target = document.querySelector(button.getAttribute("data-copy"));
    if (!target || !navigator.clipboard) return;
    var label = button.textContent;
    button.hidden = false;
    button.addEventListener("click", function () {
      var codes = target.querySelectorAll("code");
      var text = codes.length
        ? Array.prototype.map.call(codes, function (code) { return code.textContent.trim(); }).join("\n")
        : target.textContent.trim();
      navigator.clipboard.writeText(text).then(function () {
        button.textContent = "Copied";
        button.classList.add("is-copied");
        setTimeout(function () { button.textContent = label; button.classList.remove("is-copied"); }, 1800);
      }, function () { button.textContent = "Copy failed: select and copy by hand"; });
    });
  });
  document.querySelectorAll("[data-print]").forEach(function (button) {
    button.hidden = false;
    button.addEventListener("click", function () { window.print(); });
  });

  // "3 of 24 chosen" beside a group of checkboxes, such as a role's permissions.
  document.querySelectorAll("[data-count-checked]").forEach(function (counter) {
    var group = counter.closest("fieldset");
    if (!group) return;
    var boxes = group.querySelectorAll("input[type=checkbox]");
    function update() {
      var chosen = group.querySelectorAll("input[type=checkbox]:checked").length;
      counter.textContent = chosen + " of " + boxes.length + " chosen";
    }
    group.addEventListener("change", update);
    update();
  });

  // A "More" list closes when the person clicks elsewhere or presses Escape.
  document.querySelectorAll("details[data-dismiss-outside]").forEach(function (more) {
    document.addEventListener("click", function (event) { if (!more.contains(event.target)) more.open = false; });
    more.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && more.open) { more.open = false; more.querySelector("summary").focus(); }
    });
  });

  // Command palette (MCM gap G13): Ctrl+K or Cmd+K jumps to any page in the menu, or runs
  // a few actions. It reads the page list the server put beside the menu, so it only offers pages
  // this member is allowed to see; the server still checks every request. Built with
  // textContent only, as the Content Security Policy allows no inline markup or styles.
  (function () {
    var links = Array.prototype.slice.call(document.querySelectorAll("[data-palette-pages] a, .sidebar .company-chip"));
    if (!links.length) return;
    var entries = links.map(function (link) {
      var item = link.closest("[data-group]");
      var label = link.querySelector("span") || link;
      var name = (link.classList.contains("company-chip") ? "Switch company" : label.textContent).trim();
      return { name: name, group: item ? item.getAttribute("data-group") : "Pages", href: link.getAttribute("href"), icon: link.querySelector("svg") };
    });
    var search = document.getElementById("global-search");
    var themeButton = document.querySelector("[data-theme-toggle]");
    var dialog, input, list, empty, shown = [], active = 0, opener = null;

    function build() {
      dialog = document.createElement("dialog");
      dialog.className = "rt-palette";
      dialog.setAttribute("aria-label", "Jump to a page or action");
      var box = document.createElement("div");
      box.className = "rt-palette-body";
      var field = document.createElement("div");
      field.className = "rt-palette-field";
      var label = document.createElement("label");
      label.className = "visually-hidden";
      label.setAttribute("for", "rt-palette-input");
      label.textContent = "Jump to a page or action";
      input = document.createElement("input");
      input.id = "rt-palette-input";
      input.type = "text";
      input.autocomplete = "off";
      input.spellcheck = false;
      input.placeholder = "Jump to a page, or type to search records";
      input.setAttribute("role", "combobox");
      input.setAttribute("aria-expanded", "true");
      input.setAttribute("aria-controls", "rt-palette-list");
      input.setAttribute("aria-autocomplete", "list");
      var esc = document.createElement("kbd");
      esc.textContent = "Esc";
      field.append(label, input, esc);
      list = document.createElement("ul");
      list.id = "rt-palette-list";
      list.className = "rt-palette-list";
      list.setAttribute("role", "listbox");
      list.setAttribute("aria-label", "Pages and actions");
      empty = document.createElement("p");
      empty.className = "rt-palette-empty";
      empty.hidden = true;
      empty.textContent = "No page matches. Press Enter to search records instead.";
      var foot = document.createElement("p");
      foot.className = "rt-palette-foot";
      [["↑↓", "move"], ["Enter", "open"], ["Ctrl K", "toggle"]].forEach(function (pair) {
        var key = document.createElement("kbd");
        key.textContent = pair[0];
        foot.append(key, " " + pair[1] + " ");
      });
      box.append(field, list, empty, foot);
      dialog.append(box);
      document.body.append(dialog);
      input.addEventListener("input", function () { active = 0; render(); });
      input.addEventListener("keydown", onKey);
      list.addEventListener("click", function (event) {
        var option = event.target.closest("[role=option]");
        if (option) { active = Number(option.dataset.index); run(); }
      });
      list.addEventListener("mousemove", function (event) {
        var option = event.target.closest("[role=option]");
        if (option && Number(option.dataset.index) !== active) { active = Number(option.dataset.index); mark(); }
      });
      dialog.addEventListener("click", function (event) { if (event.target === dialog) close(); });
      dialog.addEventListener("close", function () { if (opener) opener.focus(); });
    }

    function actions(query) {
      var found = [];
      if (search && query) found.push({ name: "Search records for “" + query + "”", group: "Actions", search: query });
      if (themeButton) found.push({ name: "Switch light or dark theme", group: "Actions", theme: true });
      return found;
    }

    function render() {
      var query = input.value.trim();
      var words = query.toLowerCase().split(/\s+/).filter(Boolean);
      var pages = entries.filter(function (entry) {
        var text = (entry.name + " " + entry.group).toLowerCase();
        return words.every(function (word) { return text.indexOf(word) !== -1; });
      });
      var extra = actions(query).filter(function (entry) {
        return entry.search || !words.length || words.every(function (word) { return entry.name.toLowerCase().indexOf(word) !== -1; });
      });
      shown = pages.concat(extra);
      list.replaceChildren();
      var lastGroup = null;
      shown.forEach(function (entry, index) {
        if (entry.group !== lastGroup) {
          var heading = document.createElement("li");
          heading.className = "rt-palette-group";
          heading.setAttribute("role", "presentation");
          heading.textContent = entry.group;
          list.append(heading);
          lastGroup = entry.group;
        }
        var option = document.createElement("li");
        option.id = "rt-palette-option-" + index;
        option.className = "rt-palette-option";
        option.setAttribute("role", "option");
        option.dataset.index = String(index);
        if (entry.icon) option.append(entry.icon.cloneNode(true));
        else { var dot = document.createElement("span"); dot.className = "rt-palette-dot"; dot.setAttribute("aria-hidden", "true"); option.append(dot); }
        var name = document.createElement("span");
        name.textContent = entry.name;
        option.append(name);
        list.append(option);
      });
      empty.hidden = shown.length > 0;
      if (active >= shown.length) active = 0;
      mark();
    }

    function mark() {
      list.querySelectorAll("[role=option]").forEach(function (option) {
        var on = Number(option.dataset.index) === active;
        option.setAttribute("aria-selected", on ? "true" : "false");
        if (on) option.scrollIntoView({ block: "nearest" });
      });
      if (shown.length) input.setAttribute("aria-activedescendant", "rt-palette-option-" + active);
      else input.removeAttribute("aria-activedescendant");
    }

    function run() {
      var entry = shown[active];
      var query = input.value.trim();
      if (!entry && search && query) entry = { search: query };
      if (!entry) return;
      dialog.close();
      if (entry.href) window.location.assign(entry.href);
      else if (entry.search) { search.value = entry.search; search.form.submit(); }
      else if (entry.theme) themeButton.click();
    }

    function onKey(event) {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        if (!shown.length) return;
        active = (active + (event.key === "ArrowDown" ? 1 : shown.length - 1)) % shown.length;
        mark();
      } else if (event.key === "Enter") {
        event.preventDefault();
        run();
      }
    }

    function open() {
      if (!dialog) build();
      if (dialog.open) { dialog.close(); return; }
      opener = document.activeElement;
      input.value = "";
      active = 0;
      render();
      dialog.showModal();
      input.focus();
    }

    document.addEventListener("keydown", function (event) {
      if ((event.ctrlKey || event.metaKey) && !event.altKey && (event.key === "k" || event.key === "K")) {
        event.preventDefault();
        open();
      }
    });
    document.querySelectorAll("[data-palette-open]").forEach(function (button) {
      button.hidden = false;
      button.addEventListener("click", open);
    });
  })();

  // Quick filter for longer tables: hides rows that do not contain the typed text.
  document.querySelectorAll(".table-responsive").forEach(function (wrapper, index) {
    var table = wrapper.querySelector("table");
    var rows = table ? table.tBodies[0] && table.tBodies[0].rows : null;
    if (!rows || rows.length < 8) return;
    var label = document.createElement("label");
    label.className = "table-filter";
    var id = "table-filter-" + index;
    label.setAttribute("for", id);
    label.textContent = "Filter";
    var input = document.createElement("input");
    input.type = "search";
    input.id = id;
    input.className = "form-control form-control-sm";
    input.placeholder = "Type to filter " + rows.length + " rows";
    label.appendChild(input);
    wrapper.parentNode.insertBefore(label, wrapper);
    input.addEventListener("input", function () {
      var needle = input.value.trim().toLowerCase();
      Array.prototype.forEach.call(rows, function (row) {
        row.hidden = needle !== "" && row.textContent.toLowerCase().indexOf(needle) === -1;
      });
    });
  });

  // The floating top bar gains depth once the page scrolls.
  var topbar = document.querySelector(".topbar");
  if (topbar) {
    // It also carries a trail along its bottom edge that shows how far down the page you
    // are (set through the CSSOM, which the strict CSP allows; no inline style attribute).
    var ticking = false;
    var onScroll = function () {
      topbar.classList.toggle("is-scrolled", window.scrollY > 8);
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(function () {
        var room = document.documentElement.scrollHeight - window.innerHeight;
        topbar.style.setProperty("--scroll", room > 0 ? Math.min(1, window.scrollY / room).toFixed(3) : "0");
        ticking = false;
      });
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  // Whole table rows open their record when the first cell holds the record link.
  document.querySelectorAll(".table-responsive tbody tr").forEach(function (row) {
    var first = row.cells[0] && row.cells[0].querySelector("a[href]");
    if (!first || row.querySelector("form, button, input, select, textarea")) return;
    row.setAttribute("data-href", first.getAttribute("href"));
    row.addEventListener("click", function (event) {
      if (event.target.closest("a, button, input, select, textarea, summary, label")) return;
      if (window.getSelection && String(window.getSelection())) return;
      window.location.href = row.getAttribute("data-href");
    });
  });

  // Flash messages: a close button, and success notes leave on their own.
  document.querySelectorAll(".content > .alert").forEach(function (alert) {
    var close = document.createElement("button");
    close.type = "button";
    close.className = "alert-close";
    close.setAttribute("aria-label", "Dismiss message");
    close.textContent = "\u00d7";
    alert.appendChild(close);
    function dismiss() {
      alert.classList.add("is-leaving");
      window.setTimeout(function () { alert.remove(); }, reduceMotion ? 0 : 300);
    }
    close.addEventListener("click", dismiss);
    if (alert.classList.contains("alert-success")) window.setTimeout(dismiss, 6000);
  });

  // Loading feedback. After 180 ms without a new page, a trail runs along the top of the
  // window; a submitted form marks its button busy and ignores a second submit. Both clear
  // themselves after 10 s (a CSV download never leaves the page) and when the browser
  // restores this page from its back/forward cache.
  var navTimer = null, resetTimer = null;
  function clearLoading() {
    window.clearTimeout(navTimer); window.clearTimeout(resetTimer);
    root.classList.remove("is-navigating");
    document.querySelectorAll(".is-busy[data-busy-by-submit]").forEach(function (el) {
      el.classList.remove("is-busy"); el.removeAttribute("data-busy-by-submit"); el.removeAttribute("aria-busy");
    });
    document.querySelectorAll("form[data-submitting]").forEach(function (form) { form.removeAttribute("data-submitting"); });
  }
  function startLoading() {
    window.clearTimeout(navTimer); window.clearTimeout(resetTimer);
    navTimer = window.setTimeout(function () { root.classList.add("is-navigating"); }, 180);
    resetTimer = window.setTimeout(clearLoading, 10000);
  }
  window.addEventListener("pageshow", clearLoading);
  document.addEventListener("click", function (event) {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    var link = event.target.closest("a[href]");
    if (!link || link.target || link.hasAttribute("download")) return;
    var url = new URL(link.href, window.location.href);
    if (url.origin !== window.location.origin) return;
    if (url.pathname === window.location.pathname && url.search === window.location.search && url.hash) return;
    if (/\.(csv|pdf|zip)$|\/export|download/i.test(url.pathname)) return;
    startLoading();
  });
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (event.defaultPrevented || form.target || (form.getAttribute("method") || "").toLowerCase() === "dialog") return;
    if (form.hasAttribute("data-submitting")) { event.preventDefault(); return; }
    form.setAttribute("data-submitting", "");
    var button = event.submitter;
    if (button && button.classList.contains("btn")) {
      button.classList.add("is-busy"); button.setAttribute("aria-busy", "true"); button.setAttribute("data-busy-by-submit", "");
    }
    startLoading();
  });

  if (reduceMotion) return;

  // Key figures count up once when the page opens.
  document.querySelectorAll(".facts dd").forEach(function (cell) {
    var target = cell.querySelector("a") || cell;
    var value = parseInt(target.textContent.trim(), 10);
    if (!(value > 0) || String(value) !== target.textContent.trim()) return;
    var start = null;
    target.textContent = "0";
    function step(time) {
      if (start === null) start = time;
      var progress = Math.min(1, (time - start) / 800);
      target.textContent = String(Math.round(value * (1 - Math.pow(1 - progress, 3))));
      if (progress < 1) window.requestAnimationFrame(step);
    }
    window.requestAnimationFrame(step);
  });

  // Blocks that start below the fold rise into view as they are reached.
  if ("IntersectionObserver" in window) {
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) { entry.target.classList.add("is-in"); observer.unobserve(entry.target); }
      });
    }, { rootMargin: "0px 0px -8% 0px" });
    document.querySelectorAll(".section, .split .rail > *, .directory > *, .result-groups > *, .facts, .feature").forEach(function (block) {
      if (block.getBoundingClientRect().top > window.innerHeight) {
        block.classList.add("reveal");
        observer.observe(block);
      }
    });    // Safety net: anything still waiting appears once the reader reaches the end.
    function revealRest() {
      if (window.scrollY + window.innerHeight < document.documentElement.scrollHeight - 40) return;
      document.querySelectorAll(".reveal:not(.is-in)").forEach(function (block) { block.classList.add("is-in"); });
    }
    window.addEventListener("scroll", revealRest, { passive: true });
    window.addEventListener("beforeprint", function () {
      document.querySelectorAll(".reveal").forEach(function (block) { block.classList.add("is-in"); });
    });
  }
})();
