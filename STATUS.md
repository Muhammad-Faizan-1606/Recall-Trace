# RecallTrace implementation status

## Calmer screens, round 1: short menu, Today, Orders — 23 December 2026

- **Menu:** five places (Today, Orders, Floor, Machines, Trace) and Setup, down from up to 37 links. Defined in `app/services/navigation.py`. Each place has a few tabs and a "More" list; Ctrl K still lists every page. People see only the places their job uses. Planners start at Orders, everyone else at Today.
- **Today** (`/companies/<id>/home`): a headline, three numbers, the live 3D factory and up to three things to do first. It is shown to people who run or plan a factory; floor jobs keep their tiles until round 2.
- **3D factory:** pins show trouble on the building it is in (from open alerts), opening a building moves the camera to it, and labels keep a readable size on phones. Reduced motion is respected.
- **What problems cost** (`/factory/costs`): the rupee estimate, its four causes, its working and the rates. Rates are assumptions held in the signed-in session, not saved to the company.
- **Planning board:** three lanes, late orders first, shorter cards. The preview lists every other order whose finish date moves. Tapping a card offers the lanes as buttons, for phones. The five-priority board is under More; the calendar and load tables open from a link. "Release to floor" is on the order page.
- **From the review:** dates and times follow `DISPLAY_TIMEZONE` (Asia/Karachi by default), and a step that needs a fresh authenticator code now says so and links to it.
- **Not deployed.** Rounds 2 to 4 (Floor and phone entry, Machines and Trace, demo data) are not started.

## Evidence & reports pages in the RecallTrace language — 21 December 2026

- **Evidence & reports** (`/companies/<id>/evidence`, was "Private evidence and data tools"):
  - Lot-ticket figures: evidence files, in quarantine (amber when above zero), cleared to download, and your reports ready (or imports to commit for someone who can import but not export). They come from `figures.evidence()`, one query, `evidence.read`, every count filtered by company; the member-specific ones count only the member's own rows.
  - Files are hang-tags: a PDF / PNG / JPEG kind tag with an eyelet and a mint thread, the file name, a readable size (28.2 KiB, not 28925), the upload time, the first 12 characters of the SHA-256 and a scan tag in words ("Scanned clean", "Waiting for scan", "Scanner unavailable", "Infected"), with "In quarantine" written beside it while held. Pages of 30 with Newer / Older links.
  - The side panel holds the upload slot (a stitched pocket) and a three-stop route showing how a file is cleared.
  - CSV reports and catalog imports sit side by side. Each run is a tear-off stub: a report shows its expiry and a Download link while it is still valid, then "Expired"; an import shows its row count and "Waiting to commit", "Committed" or "Cancelled".
  - "Your notifications" is a button in the page header with the unread count.
- **A file's page** shows the full evidence tag (type, size, uploader, scan result), the SHA-256 on a copyable stub, a clearance route (uploaded, scanned, cleared) with a plain explanation of the current scan state, and "Request a fresh scan" while quarantined. The side panel lists where the file is used; Delete appears only for unlinked files and asks first. `evidence.references()` is the one place that counts links, and `remove_document()` uses it too.
- **Import preview** shows the source file name, a four-stop route (upload, check every row, review preview, commit), numbered rows with codes in type and kinds as chips, and a navy "Ready to commit" panel with Commit and a confirmed Cancel.
- **Your notifications** (breadcrumb now "Your notifications"): each message is a stub with its event icon and day, a readable event name, "New" while unread, a link when its payload names an investigation or recall notice (or the alerts list for factory alerts), and Mark read. Preferences are one line per event with Shown or Muted and a Mute / Show button.
- **Checks:**
  - New tests in `tests/test_evidence.py` (5): the evidence figures equal direct counts and ignore another member's and another company's rows; they refuse a company without `evidence.read`; `references()` counts an import's source and nothing across companies, and linked evidence cannot be deleted; the pages show readable kinds, sizes, scan words, reports, routes and no Delete for linked files; the notification page shows labels, the alerts link and the breadcrumb, and its per-event switches mute and show again.
  - `tests/test_evidence_size_limits.py`: the template test now supplies the figures and checks the configured limit in the new wording ("Up to 4 MiB.", "a file of at most 4 MiB").
  - `pytest tests/test_evidence.py tests/test_adversarial_evidence.py tests/test_evidence_size_limits.py tests/test_key_figures.py tests/test_preview.py`: passed after the fixes above (first run: two of the new tests had wrong expectations; each export also notifies its requester, and an import's CSV is a `source` document that is not listed).
  - Full suite (`timeout 1700 python -m pytest -q -p no:cacheprovider`): 650 passed and 16 failed. All 16 are the PostgreSQL 17 `MAINTAIN` tests in `tests/test_database_access.py`; this container runs PostgreSQL 16 and CI runs them on 17.
  - `ruff check .`, `ruff format --check .` and `bandit -q -r app -c pyproject.toml` are clean.
  - Playwright on the local demo (fictional files seeded into the local dev database only): screens at 1440 px light and dark and at 390 px with no page errors; no horizontal overflow at 360 px on the list, two file pages, the import preview and notifications; Mute then Show round-trips; the fingerprint copy button copies the exact hash; Delete opens the confirm dialog and Escape leaves the file in place; keyboard focus outlines the whole file card.

## Lot-ticket figures, hub dashboard figures and the factory rail — 21 December 2026

- **Key figures are separate lot tickets.** Each figure is its own card with a torn stub. The stub shows the serial ("No. 01") printed up it, a punched eyelet, a perforation and notches at the tear line.
  - **Colours:** status colours only. Red marks an alert, amber a warning or hold, green good. A colour appears only when its count is above zero.
  - **Links:** a figure with a link makes the whole ticket clickable, with a trail arrow.
  - **Layout:** four tickets a row on wide screens and two below 1200 px. A slimmer stub at 760 px and under keeps them two a row on phones.
  - The 22 existing strips use the new look without template changes. The five old stylesheet layers for the strip were removed and replaced by one block.
- **Delay risk tickets now have colours.** Critical is red, warning and caution are amber, on track is green.
- **Hub pages gained true figures** (`app/services/figures.py`: one query per page, `catalog.read`, every count filtered by company):
  - **Quality:** open quality issues, lots on hold (with the hold count when it differs), inspections in progress and published checklists. Each links to its section. They replace the old tab row.
  - **Investigations:** open, waiting for approval, recall under way, and closed.
  - **Operations:** lots in stock, locations holding stock, drafts not yet posted, and the journal check (reconciliation mismatches, green at zero). Each document type in the list shows how many are recorded, and how many are drafts.
  - **Master data:** partners, sites, storage locations and lots, each linking to its list. Every list entry shows its record count. The page title now names the company.
- **Factory dashboard side panel:**
  - Orders at risk are stops on a route: a coral pin for a late order and a mint ring for a tight one. Each shows its margin, such as "1 day late", in a chip. Any orders past the first eight are counted, with a link to Delay risk.
  - Latest alerts show the severity tag with the date first seen, then the alert on its own line, and end with a trail link to all alerts.
- **Breadcrumbs:** planner pages and buyer schedules said "Workspace". They now use their sidebar names (Delay risk, Plan vs actual, Trends and so on). The lookup moved from the base template to `app/presentation.py`, and the public preview registers it too.
- **Checks:**
  - `pytest tests/test_key_figures.py`: 4 passed. These are new tests:
    - Every figure equals a direct count of this company's rows.
    - Another company's partner and lot do not change Aurora's figures.
    - The figure functions refuse a company the reader does not belong to.
    - Each hub page shows its tickets, tones and record counts, and returns 404 for another company.
    - Section names are correct.
  - `pytest tests/test_planner.py`: its page smoke test now checks that each page's breadcrumb is not "Workspace" and checks five names exactly.
  - The first full run gave 628 passed and 33 failed. Seventeen failures were the preview tests (the breadcrumb helper was missing from the preview app); after the fix, `pytest tests/test_preview.py tests/test_preview_export.py` gave 49 passed. The other 16 are in `tests/test_database_access.py`: they need the PostgreSQL 17 `MAINTAIN` privilege, which this PostgreSQL 16 container lacks, and CI runs them on PostgreSQL 17.
  - Full suite after the fix: 645 passed and 16 failed. All 16 failures are the PostgreSQL 17 `MAINTAIN` tests in `tests/test_database_access.py`.
  - `ruff check`, `ruff format --check` and `bandit -q -r app -c pyproject.toml` are clean.
  - Playwright on the local demo, with no page errors:
    - Screens at 1440 px light and dark, 1024 px and 390 px.
    - No horizontal overflow at 360 px on Quality, Investigations, Operations, Master data, Factory dashboard, Delay risk, Overview or Maintenance.

## Account, sessions, audit, access and error pages in the same language — 20 December 2026

- **Your account** (`/security`, was "Account security"):
  - A RecallTrace pass on a lanyard: name, email and whether it is verified, then the number of companies, live sign-ins and whether an authenticator is on.
  - Sign-in protection shows on, off or not configured. When on, it shows how many of the ten recovery codes are left.
  - "Where you are signed in" adds **Sign out everywhere else** (`POST /account/sessions/revoke-others`). It locks the user row, then this user's other unrevoked sessions in id order, revokes them and leaves the current one alone.
  - "Your companies" lists only this user's memberships and roles.
  - Tabs link the account, sessions and company list.
- **Sessions:** the live sessions are stops on a trail. The current one is pinned "You are here". Ended sessions fold away and say whether they were signed out or timed out (8 hours, or 30 minutes idle).
- **Authenticator setup:** a four-stop route: password, key, code, recovery codes. The key and the codes are stubs with Copy (and Print for the codes) buttons that stay hidden until the script runs. The challenge and removal screens share the same guarded panel.
- **Audit history** is now in the Account menu for members with `audit.read`:
  - Entries are grouped by day.
  - Each names the person rather than a membership UUID; a removed member reads "A removed member".
  - It shows the area, a short record reference and the correlation reference. Details hide empty values.
- **Company access:**
  - Members are cards. Roles are tags. Protected and archived roles say so.
  - Removing a role asks first and explains delete versus archive.
  - Invitations are stubs.
  - The **role editor** replaces the raw multi-select. Permissions are labelled checkboxes grouped by business area, with a running "N of M chosen" count. Partner portal permissions are marked, and only permissions the editor holds are offered. The posted data and server-side checks are unchanged.
- **Error pages:**
  - 400, 403, 404, 405, 422 and 429 now use a branded page with a reference number and keep headers such as `Allow`. 403 and 404 read alike, so another company's records stay unconfirmed.
  - JSON-only clients, and requests with an untrusted Host header, still get Werkzeug's plain response. 413 stays plain on purpose: rendering a page would start a session for an oversized upload.
  - The 500 page is now styled too.
- **Smaller fixes found by a crawl of 40 pages at 390 px and 1440 px:**
  - Hidden CSRF and version fields no longer repeat `id="csrf_token"` on pages with several forms.
  - Pages without their own title now read "Section · Company".
  - At 360–390 px, the account pages no longer scroll sideways ("Your account" becomes a key button) and the member card no longer widens its avatar column.
  - Each permission checkbox no longer carries `required`, which would have demanded every box.
- **Checks:**
  - `pytest tests/test_account_pages.py tests/test_error_pages.py`: 11 passed. These are new tests. They cover the account page scope, sign-out-elsewhere (CSRF, POST only, never another user's sessions), audit names and scope, default titles, the role editor, branded 404/405 with `Allow`, JSON clients and the security headers on error pages.
  - `pytest tests/test_vercel.py`: 26 passed. The first full run caught that the branded 400/413 broke two Vercel host and body-limit tests; that is fixed as described above.
  - Full suite locally: 641 passed. The 16 failures are all in `tests/test_database_access.py`: those tests grant the PostgreSQL 17 `MAINTAIN` privilege, which this PostgreSQL 16 container lacks, and CI runs them on PostgreSQL 17.
  - `ruff check`, `ruff format --check` and `bandit -q -r app -c pyproject.toml` are clean.
  - Playwright on the local demo:
    - Authenticator setup ran end to end (enrol, ten codes, Copy shown), then removal.
    - Role editor: counter, a 422 that keeps the ticks, save, then Remove through the confirm dialog.
    - Screens at 1440 px light and dark and at 390 px light, with no page errors and no horizontal overflow at 360, 390 or 1440 px.

## Two more planner features from MCM: command palette and planning rules — 20 December 2026

- **Re-check of the MCM repository:** the owner downloaded the current GitHub copy of falconictech/MCM. Apart from Windows line endings it is identical to the 8 December archive (151 files, `diff -rq --strip-trailing-cr` reports nothing). A second pass over its pages found two features still missing here, now G13 and G14 in documentation/docs/15_MCM_Comparison.md.
- **G13 command palette:** Ctrl+K (Cmd+K on a Mac), or the compass button in the top bar, opens a "jump to" box. It lists the pages in the menu, which are only those this member may see, plus two actions: search records for the typed text, and switch theme. Typing filters, the arrow keys move, Enter opens and Esc closes. It is an ARIA combobox with a listbox, built with `textContent` only so the strict CSP still holds. Page access is still checked on the server.
- **G14 planning rules** (Factory → Planning rules, `/factory/rules`):
  - **Dispatch buffer**, 0–30 days, default 2. This was a fixed constant; Delay risk now reads the company's value.
  - **Client lines:** a sewing line can be kept for one or more clients. When the rule is on, the scheduler places a client's order only on lines kept for that client or kept for nobody. If every line is kept for other clients, the order stays unplanned with a clear problem message. When the rule is off, the assignments are kept but ignored.
  - Saving checks the `factory.plan` permission under the company lock, refuses a stale form, audits `factory.planning_rules_saved` and re-plans every open order. The rules also feed the optimizer fingerprint, so a scenario prepared before a rules change cannot be applied afterwards.
- **Schema:** migration `f12a01` adds `planning_rules` (one row per company) and `line_clients` (a line and client pair, with same-company composite foreign keys). The schema is now 110 tables: 72 Core and 38 Factory.
- **Checks:**
  - `pytest tests/test_planning_rules.py`: 10 passed. They cover the buffer changing risk, client lines steering sewing, the rule switched off, every line kept for others, validation, the stale form, the optimizer fingerprint, the page over HTTP with CSRF, and the permission check.
  - `pytest tests/test_catalog.py tests/test_clients.py tests/test_core_contract.py tests/test_planner.py tests/test_planning.py tests/test_planning_rules.py tests/test_vercel.py`: 95 passed. The table counts were updated from 108 to 110.
  - Full suite locally: 629 passed; 17 failed, all in `tests/test_database_access.py`. The extra one showed that `operations/database_access.py` still expected 108 application tables. With that set to 110, the file is back to its 16 known failures, which are PostgreSQL 17 `MAINTAIN` grants that this PostgreSQL 16 container cannot run; CI runs them on PostgreSQL 17. `ruff check`, `ruff format --check` and `bandit` are clean.
  - Playwright on the local demo: the rules page at 1440 px in light and dark and at 390 px rendered with no page errors and no overflow. A palette run opened it with Ctrl+K, filtered for "plan", moved with the arrow keys and closed with Esc. Enter then opened Planning rules, and Enter on unmatched text opened record search.

## Dashboards, stat tiles and launch tiles in the same language — 20 December 2026

- **Stat tiles:** each key figure is a numbered ticket ("No. 01"); the serial is drawn by CSS and hidden from screen readers. Where a figure is part of a whole, a trail meter runs out to it and ends in the trace node, coral when the tile needs attention, and a coral pin when over capacity. The meter is drawn in 5% steps from the server; the number beside it is the exact value.
  - This applies to orders on time and to the efficiency and OEE percentages on the factory dashboard, lines reporting on the shop floor, the dye-batch load and the busiest department on the planning board.
- **Home tiles:** hang-tags with a punched eyelet. The icon chip has the brand pin's sharp corner and a trace node that turns coral on hover. A trail arrow leads off each tag, and on hover the tag tilts slightly from its eyelet.
- **Role preview:** each job role is a small tag; the one being previewed has a coral eyelet.
- **Hub lists** (factory setup, master data, operations, company list): stops on a dotted route with a trail arrow, in place of ruled rows with chevrons. Factory setup is now an ordered list, drawn as numbered pins.
- **Capacity cells** (factory dashboard and planning board): each cell fills like a vat to its booked load in 10% steps, keeping the band colours. Over capacity adds a coral pin on the rim, and the legend draws the same vats. Numbers wear a thin halo so they stay readable across the fill line in both themes.
- **Fix found while checking:** on 20 December the factory demo seed put a relative calendar entry on the 25 December holiday at the same site, which broke the unique day constraint. The holiday is now placed first, and a clashing relative entry moves to the next free day.
- **Checks:**
  - `pytest tests/test_presentation.py tests/test_brand_icons.py tests/test_planner.py tests/test_factory.py tests/test_overview.py tests/test_trend_charts.py`: 60 passed, including new tests for the meter and fill steps.
  - Full suite locally: 620 passed. The 16 tests in `tests/test_database_access.py` fail here only because this container runs PostgreSQL 16 and they grant the PostgreSQL 17 `MAINTAIN` privilege; CI runs them on PostgreSQL 17.
  - Playwright at 1440 px in light and dark and at 390 px in light covered Home, the factory dashboard, factory setup, the planning board and master data. No page errors and no horizontal overflow.

## Empty states and loading in the same language — 8 December 2026

- **Empty lists, tables and lanes** open with one small drawing: a dotted trail ending in a hollow coral pin, meaning nothing has been traced here yet. It is a file served from 'self' (`brand/empty-trail.svg`), and its grey and coral read on both themes. In tables it sits centred above the message; in lists it sits beside the message. The mascot empty state now sits in a stitched pocket.
- **Page loading:** if the next page takes longer than 180 ms, a trail runs along the top of the window with the coral pin leading. Fast pages never flash it. Downloads and exports are skipped, and the trail clears itself after 10 s and when the browser restores a page from its back/forward cache.
- **Submitted forms:** the pressed button gets a running dotted underline, its arrow chip leans forward, and it is marked `aria-busy="true"`. A second submit of the same form is ignored while the first is in flight. The confirmation dialog runs first, so a cancelled delete never shows as busy.
- **Reduced motion:** the trail and the button stay still but remain visible.
- **Fix found while checking:** the table row-stripe rule had higher specificity and hid the table drawing. The empty-cell rule now names the row too.
- **Checks:**
  - `pytest tests/test_presentation.py tests/test_brand_icons.py tests/test_planner.py tests/test_factory.py tests/test_trend_charts.py`: 44 passed.
  - A syntax check of `app.js` with `node` passed.
  - Playwright at 1440 px in light and dark and at 390 px in light covered the empty states on Overview and Quality. A link click showed the loading class, which cleared after 10 s while the page stayed. The import button showed `is-busy`, `aria-busy="true"`, and its form blocked a second submit. No page errors.
  - Real navigation was cancelled in this test by a window listener, because Playwright drops the page while a request is held. The code path tested is the same one that runs before a real navigation.

## Top bar and search in the same language — 8 December 2026

- **Top bar:** a ticket with one sharp corner and a stitched inner seam.
  - Once the page scrolls, a dotted trail along its bottom edge shows how far down you are, with the coral pin riding its end.
  - `app.js` sets `--scroll` through the CSSOM, throttled to one update per frame. That is allowed under the strict CSP, which forbids only inline style attributes. Like the other scroll effects, it is off for reduced motion.
- **Search box:** a lot tag. The lens is a new glyph (`brand/glyphs/search-lens.svg`, a lens with a trace node and a short trail) in a stub behind a perforation.
  - On focus the stub lights coral, the box widens and a trail draws along the bottom.
  - The "/" shortcut is a small stitched key tag that hides while you type.
- **Small controls:** the theme switch shows a stitched rim on hover, and the phone menu button has the squircle corner.
- **Search results:** each hit is a stop on a dotted trail, and the hovered hit's node turns coral. The kind of result (Lot, posted …) sits in a stitched tag.
- **Checks:**
  - `pytest tests/test_presentation.py tests/test_brand_icons.py tests/test_overview.py tests/test_planner.py` passed. The glyph test covers the new lens.
  - Playwright at 1440 px in light and dark and at 390 px in light: the bar at rest, after scrolling (`--scroll` read back as 1.000 on desktop and 0.211 on the phone) and while typing after pressing "/"; then the results for "PO-270". No console errors and no horizontal overflow.

## Navigation and sidebar in the same language — 8 December 2026

- **Sidebar as a route map:** a dotted trail runs down each menu group, and every page is a stop on it. A stop turns mint on hover. The current page is the coral pin with a slow ping, on a mint wash, and the existing page transition slides the pin to the next stop.
- **Sidebar details:**
  - Group headings are small caps with a stitched rule.
  - The company switcher is a hang-tag with a dashed seam, a punched eyelet and a pin-shaped initial.
  - The profile area is sewn off with a stitched rule.
  - In the collapsed menu, the trail is hidden and the current page keeps a coral node.
- **Breadcrumbs:** the "/" separators are short dotted trails, and the last one ends in a coral node.
- **Back links:** "← Planning board" style links use a new back glyph (`brand/glyphs/back-trail.svg`, an arrowhead with a short trail), which nudges left on hover.
- **Tabs:** the active underline is a line ending in a coral node, and hovering another tab shows a dotted preview.
- **Checks:**
  - `pytest tests/test_presentation.py tests/test_brand_icons.py tests/test_planner.py tests/test_factory.py`: 40 passed. The glyph test covers the new back glyph.
  - Playwright on plan vs actual: at 1440 px in light and dark, the sidebar with hover, and the collapsed menu; at 390 px, the slide-out menu. No console errors and no horizontal overflow.

## Charts in the same language — 8 December 2026

- **Trends:** the twelve-week bar charts are now trail charts. A trail runs through weekly nodes and ends in the coral pin at the latest week.
  - A soft wash sits under the trail, with a dotted target line and label.
  - A week without data is a hollow ring on the baseline. The trail breaks there and is never drawn through it or as zero.
  - Hovering a week shows a crosshair and a label with the week and value. The "By week" table under the charts keeps every value.
  - The geometry is computed in `Chart.plot()` in `app/services/trends.py`. The scale starts at zero and always includes the target.
  - The trail colour is `#1a8a66` in light mode and `#46b58a` in dark. Both pass the palette validator's lightness band and 3:1 contrast with the card surface.
- **Line-balance skylines:**
  - Balanced stations use the trail colour, under-loaded a paler trail, over-loaded amber and the bottleneck coral.
  - The bottleneck also has a coral cap, so it doesn't rely on colour alone.
  - The legend now names all four states; before, it listed two.
  - The conveyor belt is stitched.
- **Load and progress bars:** a dotted trail track, with a node at the end of the filled part. The getting-started progress bar uses the same markup instead of a separate SVG.
- **Heat-map cells and Gantt bars:** a stitched seam inside the fill, like a fabric swatch.
- **Checks:**
  - New `tests/test_trend_charts.py` (4 tests): gaps break the trail, a lone week is a single node, the target stays on the scale, and values are formatted as the page shows them.
  - With the presentation, icon, planner, factory and balancing tests: 54 passed. `ruff check` and `ruff format --check` are clean.
  - Playwright on trends, getting started, the dashboard heat map, the planning board and line balancing, at 1440 px in light and dark and at 390 px in light: no console errors and no horizontal overflow.
  - The local demo has few weekly records, so most trend cards show only the latest point.

## Alerts and confirmation dialogs in the same language — 8 December 2026

- **Messages:** every `.alert` is drawn as a lot label.
  - A tinted stub with a perforated edge carries the state's glyph: the rosette tick, half-dial, stop octagon or ring the status tags already use.
  - Success notes show a mint trail that runs out over the 6 seconds before they leave; hovering pauses the trail.
  - The close button is a drawn cross that turns coral on hover.
- **Factory alert cards:** the plain coloured left border is now a perforated tag stub with an eyelet. The eyelet pings on critical alerts that are not cleared. The home page's unresolved-alerts link is pin-shaped with a pinging coral node.
- **Shop-floor toasts:** they carry the good or bad glyph.
- **Confirmation dialog:** destructive buttons (`.btn-danger` and `.btn-outline-danger`) used the browser's plain `window.confirm`. `app.js` now opens a RecallTrace `<dialog>` instead.
  - It names the action and the record. The record comes from a `data-record` label, else the first row cell that is not just a number, else the page title.
  - Cancel has the focus. Escape or a click on the backdrop cancels.
  - Confirming resubmits the same form with the same button.
  - Browsers without `<dialog>` keep the plain confirm box.
  - It is built with `textContent` only (no HTML injection), and the server still checks every request.
- **Checks:**
  - `pytest tests/test_presentation.py tests/test_brand_icons.py tests/test_planner.py tests/test_factory.py`: 40 passed.
  - Playwright at 1440 px in light and dark and at 390 px in light, on the home page with injected flash notes of all four kinds, the factory alerts page and a real "Stop using" milestone button.
  - The dialog opened with Cancel focused. Escape sent no request. Confirm sent the POST to the right archive URL; the test aborted it, so no data changed.
  - No JS or console errors, no native dialogs and no horizontal overflow.

## Forms in the same language — 8 December 2026

- **Labels:** each label starts with a mint trace node. The node fills coral while its field has focus and turns red when the field has an error.
- **Fields:** a focused field draws a mint dotted trail along its bottom edge, ending in a coral node.
  - Selects use our own chevron (`brand/glyphs/select-trail.svg`) instead of the browser's.
  - Checkboxes are coral tag-shaped boxes with a tick (`brand/glyphs/tick.svg`).
  - Radios are a ring around a coral node.
  - The file picker has a stitched button.
  - Units such as "%" sit in a stitched pocket.
- **Errors and help:** errors show the same stop glyph as the "bad" status tag, with a red wash on the field. Help text starts with a short trail. Form titles carry the panel's trail-and-node mark.
- **Fix:** the dye-batch roll checklist sits on the navy panel. Its roll names inherited the panel's white text and could not be read on the light list; they now use normal ink, and checked rows are tinted. This problem existed before the restyle.
- **Checks:**
  - `pytest tests/test_presentation.py tests/test_brand_icons.py tests/test_planner.py tests/test_factory.py`: 40 passed. The glyph test covers the two new files.
  - Playwright on sign-in, new order (submitted empty, so it shows errors), order import and dye batches, at 1440 px in light and dark and at 390 px in light. No unexpected failed requests and no horizontal overflow. The only error status was the deliberate 422 from the empty submit.

## Cards and tables in the same language — 8 December 2026

- **Summary cards (`.facts`):** each strip reads as a batch ticket. It has notched ends, punched-dot perforations between cells, uppercase labels with a mint trace-node ring and a dotted trail under each figure that widens on hover. Alert cells get a coral pin and a red wash.
- **Panels:** a dashed inner stitch seam, and headings marked by a short mint trail that ends in a coral node.
- **Tables:** squircle frame, small uppercase headers over a stitched rule and tabular figures. A coral rail slides in on the hovered row; the best row keeps a green rail. Empty states end in a trail and node.
- **Fix:** on phones the critical-path page scrolled sideways. This problem existed before the restyle. The cause was a `.visually-hidden` header label that escaped its table's scroll box. `.table-responsive` is now the positioning box.
- **Checks:**
  - `pytest tests/test_presentation.py tests/test_brand_icons.py tests/test_planner.py tests/test_factory.py`: 40 passed.
  - Playwright on the delay-risk, plan-vs-actual and critical-path pages, at 1440 px in light and dark and at 390 px in light: no console errors and no horizontal page overflow.

## RecallTrace's own icons, status tags and buttons — 8 December 2026

- **Why:** the owner found the status pills, the "Live" badge and the icons generic. Everything now uses one visual language taken from the logo: the coral runner, the mint trail and the map pin.
- **Icons:** a new sprite at `app/static/brand/icons.svg` has 42 icons drawn for this project on a 24 px grid. Most carry a coral "trace node", which lights up in the menu on hover and on the current page. The Lucide set and its licence were removed. Eight menu items that shared icons now have their own: factory map, trends, getting started, critical path, attendance, delay risk, changeovers and optimizer.
- **Status tags:** each tag is a lot hang-tag with a pointed end, a real punched eyelet and a glyph per state: a rosette tick for good, a half-dial for waiting, a stop octagon for bad and a ring for neutral. The state therefore reads without colour too.
- **Live badge:** an animated mint trail that ends in a pinging coral pin, then "LIVE" and the time.
- **Buttons:** squircle corners instead of pills. The primary chip is a trail-arrow cut out of the chip, so it takes the button's own colour in both themes. Quiet buttons show a stitched seam on hover. Count badges are shaped like map pins.
- **Checks:**
  - `tests/test_brand_icons.py`: the sprite and glyphs parse, every icon a template asks for exists, and lines and nodes are kept apart. An XML comment containing `--` had blanked every icon; this test now catches that.
  - Playwright at 1440 px, light and dark themes: no console errors.
  - Reduced motion stops the trail and pin animations.

## Planner features from the MCM base project — 8 December 2026

- **Source:** the owner supplied the Falconic Tech MCM project (`MCM.zip`) as the base to improve on. It was read only, never run, and none of its code was copied. `documentation/docs/15_MCM_Comparison.md` lists the twelve gaps (G1–G12) and how each was built.
- **Added (all four groups the owner chose):**
  - Attendance and overtime per sewing line and week, which change capacity and re-plan at once; frozen weeks that lock the plan.
  - Critical path: standard knitwear milestones, due dates derived from the plan, recorded completions, a load list per owner and a `milestone_overdue` alert.
  - Plan baselines (append-only) with plan-vs-actual adherence and CSV, and a delay-risk screen that explains each level.
  - Buyer schedules per client with print view, CSV and a revocable, expiring share link (only the token's SHA-256 is stored).
  - Order CSV import with a checked preview, and append-only order amendments with a reason.
  - Changeover report from bulletin machine classes, a scenario optimizer with a stale-plan check, a getting-started checklist and twelve-week trends with CSV.
- **Schema:** migration `f11a01` adds eight Factory tables (`line_attendance`, `frozen_weeks`, `milestone_templates`, `order_milestones`, `plan_baselines`, `baseline_lines`, `buyer_share_links`, `order_amendments`) and `production_orders.completed_at`. The schema is now 108 tables (72 Core plus 36 Factory). `plan_baselines`, `baseline_lines` and `order_amendments` are protected by the history trigger and have SELECT and INSERT grants only.
- **Demo:** `seed-factory-demo` now also adds the standard milestones with some recorded and some overdue, next week's attendance on three lines, one amendment and this week's baseline, all fictional.
- **Fixes found on the way:** a name clash that would have broken the import view; a share link could be revoked through another client's URL (now refused before any change); `test_linequality` posted a fixed date that had fallen outside the 7-day back-dating window.
- **Verification (local, PostgreSQL 16 and Redis):**
  - `ruff check app tests operations` and `ruff format --check`: clean.
  - `flask db upgrade`, `downgrade`, `upgrade` and `flask db check`: no drift.
  - `tests/test_planner.py` (15 tests): capacity factor; absence and overtime change sewing days; frozen weeks; milestones, overdue alert and reopen; baseline immutability and adherence; risk levels; amendment reason and append-only; CSV import preview, errors and update; changeover classes; optimizer apply and stale refusal; onboarding and trends; share link hash, revoke and expiry limit; every new screen renders; the share page works signed out, sends `no-store` and `noindex`, and 404s once revoked; read-only staff cannot freeze weeks.
  - The demo seed test now also opens every new screen.
  - Full suite: 604 passed, 16 failed. The 16 are the known `test_database_access` checks that need PostgreSQL 17; CI runs them.
  - Playwright at 1440 px against the seeded demo: all twelve new pages returned 200 with no console errors and no horizontal overflow.
- **Dependency:** CI's `pip-audit` flagged new advisories in `filelock 4.2.6`, which is used only in development. The dev lockfile was regenerated with `uv pip compile --upgrade-package filelock`, changing only `filelock` to 4.3.3; `pip-audit` on both lockfiles finds no known vulnerabilities.
- **Not done:** no email of schedules or digests (outbound mail stays unconfigured); changeover minutes are estimates and are not deducted from capacity.

## Security review against the claude-red web, API and supply-chain checklists — 18 November 2026

- **Method:** the review used `SnailSploit/claude-red` as reference checklists only. The pack was checked before use and not installed. Everything ran on the local demo database with an extra outsider company; the live site was not tested.
  - `scripts/security-review/sweep.py` crawls every page as the owner and replays every route and form as an outsider company's owner and as a signed-out visitor, then checks the victim companies' data for changes.
  - `scripts/security-review/fuzz.py` sends hostile input to every form and checks for crashes and unescaped output.
- **Confirmed sound:**
  - No cross-company read or write, and no signed-out access.
  - Partner users are blocked centrally.
  - No XSS, template injection or SQL injection, and no open redirect.
  - Upload checks hold.
  - Sessions, cookies and CSRF are sound.
  - Workflow permissions and secret handling are sound.
- **Fixed:**
  - NUL characters are refused with 400 for every request (one form crashed with a 500).
  - Added the `Permissions-Policy`, `Cross-Origin-Opener-Policy` and `X-Frame-Options` headers.
  - The logo upload is rate-limited.
  - The workflow actions that handle production secrets are pinned to commits.
  - Dependabot checks pip and GitHub Actions weekly.
- **Tests:** `tests/test_security_review.py` and a race test for simultaneous bundle moves. Three existing NUL tests now expect the earlier 400.
- **Report:** `documentation/SECURITY_REVIEW.md` (new section on top; the earlier reviews are kept below it).

## Demo walkthrough video and end-to-end check — 15 November 2026

- **`scripts/demo-video/`** drives a real browser through every section and operation. It checks every step against the server's response and records a 28-chapter walkthrough video with captions, a visible cursor and chapter markers. `FAST=1 ./run.sh` is the same run without video, as a quick end-to-end check. See its README.
- It runs on a separate local demo database rebuilt by `reset.sh` with fictional data. Demo passwords are generated at random into an ignored `demo.env.sh`, and notices go to a local mailbox (`MAIL_MODE=local`).
- **Verification:**
  - `./reset.sh`, `./serve.sh` and `FAST=1 ./run.sh` from the committed scripts: 221 of 221 steps passed.
  - The recorded run that produced the video (17 min) also passed 221/221.
  - `snap.sh` save and load were checked.
- **Found while recording, now fixed:**
  - **Notice wording.** Draft notices now name each lot by its code, with SKU and a plain quantity in the base unit: "Shipment SH-NHS-0001: lot LAMP-2611-B (C10-LAMP-01), potentially affected quantity 60 EA." They no longer show the lot's internal ID and "60.000000". The lots are loaded in one company-scoped query (`notices.exposure_text`), and unlike SKUs are still never combined.
  - **CSV import form.** It now explains the identifier rule (16 to 100 letters, digits, - or _). A rejected identifier shows the page again with the message under the field (status 422) instead of a bare error page. The shared `field` macro now shows a field's help text, linked with `aria-describedby`.
  - **Verification:** new assertions in `tests/test_notices.py` and `tests/test_adversarial_evidence.py`. Full suite: 585 passed, 16 failed (the known PostgreSQL 17 database-access checks). Walkthrough chapters 1–11 on a fresh demo database: 108/108 passed.

## Clients, planning board, section pictures and a collapsible menu — 15 November 2026

- **Clients** (`app/services/clients.py`, `app/blueprints/clients.py`, menu item "Clients"):
  - A client is an ordinary Core partner with the customer role. Adding one creates the partner, its customer role and its badge in one step.
  - Each client gets a badge name (up to 12 letters), a colour and an optional logo.
  - Who can do what: anyone with factory access can see the clients. Planners and factory managers can add them, edit them and change their logos.
  - Migration `f10a01` adds one Factory table, `client_brands`. The schema is now 100 tables: 72 Core plus 28 Factory. It has full CRUD grants like `items`, and RLS is disabled like the other Factory tables.
  - **Logos are re-encoded.**
    - Uploads must be PNG, JPEG or WebP, at most 2 MB and at most 16 million pixels (checked before decoding).
    - Pillow decodes the image, shrinks it to at most 256 × 256 and saves a fresh PNG of at most 256 KB.
    - Only that PNG is stored, so metadata (EXIF) and anything hidden in the original is gone. SVG is refused.
    - The logo is served only to signed-in members with factory access, at a private address. It carries the app's strict security headers, `nosniff` and an ETag.
  - The demo buyers get drawn geometric logos (not real brands) through the same re-encoder.
- **Client badges everywhere:** a coloured badge or logo appears on:
  - the production orders list, order page, bundle page and printed bundle tickets;
  - the planning board;
  - the factory map's bundle boxes (a shipping label in the client's colour, with the size and pieces);
  - the batch-card bins.
  - Colours are SVG attributes or set through the CSSOM, so the strict CSP still holds.
- **Planning board rework** (`templates/factory/board.html`, `static/board.js`):
  - Orders appear as cards in five priority lanes (Most urgent to Fill-in). Each card shows the client logo, style, colour, pieces, ex-factory and finish dates, the current stage, days late or spare, and the number of sewing lines.
  - **Drag a card to another lane** (mouse, touch by the grip, or keyboard: Enter on the card, then Enter on a lane), or use **− / +** for sewing lines.
  - Every change is first **previewed**, and nothing is saved. A drawer shows the new finish date, the days spare or late, and any other order that would become late. **Apply and re-plan** saves the change with the same `planning.save_order` used by the order screen, with a version check, `factory.plan`, a CSRF header and audit. It then re-plans every open order.
  - Released orders are fixed. Planned orders have a "Release to floor" button on the card.
  - Filter by client, by text, or late orders only. The order timeline shows client logos and follows the filters. The department heat map moved to the bottom.
- **Picture panels on each section** (`app/services/visuals.py`, `templates/factory/_visuals.html`). They show recorded data only, drawn on the server as SVG with CSS animation, and stay still under "reduce motion":
  - Production orders: a conveyor through the stages with each open order's token at the stage its saved plan has it in today.
  - Capacity: each department as a tank, filled to its booked share of capacity for the next 7 days.
  - Machines and Maintenance: every work centre as a room of machine lights (running, idle, down blinking). Maintenance adds open tickets and service due, and puts rooms with problems first.
  - Line balancing: each line's stations as a skyline against pitch time, with the bottleneck in red.
  - Batch cards: bundles in the cutting, on-line and sewn bins with client labels. The dye house shows each vessel with its batch's shade, and bubbles while dyeing.
  - Shop floor: the factory map's drag-and-drop sewing floor, now shared through `static/floor.js` and `templates/factory/_floor_board.html`.
- **Collapsible menu:** the sidebar's collapse button turns it into an icon rail on wide screens, with tooltips and the alert count kept. The choice is remembered in this browser and applied before paint, so the page does not jump.
- **Dependencies:** added `Pillow 13.0.0` (12.3.0 had two advisories that pip-audit reported; 13.0.0 fixes them). Both lockfiles were regenerated with hashes, and only Pillow changed.
- **Verification:**
  - `tests/test_clients.py` (7 tests) covers:
    - client creation, role and badge; duplicate codes, bad colours and stale versions refused;
    - logo re-encoding: JPEG with EXIF becomes a 256 px PNG with no metadata; SVG, GIF, oversized, empty and decompression-bomb files refused;
    - the upload screen, the private logo response (headers, 304), CSRF and sign-out refusals, and read-only staff refused;
    - board preview saves nothing; apply needs CSRF; stale versions get 409; released orders get 409; read-only staff get 403;
    - every section panel renders from recorded data, with client data on floor bundles.
  - The schema contract tests now expect 100 tables.
  - Full local suite: 583 passed, 16 failed. The 16 are the known `test_database_access` checks that need PostgreSQL 17; CI runs them.
  - Playwright at 1440 px: a card dragged from lane 4 to lane 2 previewed "finishes 09 Dec, 4 days spare, no other order becomes late". Apply re-planned it, and the client filter worked. All eight section pages loaded with no console errors and no horizontal overflow.

## 3D factory map with drag-and-drop bundles — 15 November 2026

- **3D factory scene** (`app/static/iso.js`, `templates/factory/map.html`): the map page is now an isometric 3D view of the mill in the style of a live energy-monitoring app.
  - Each department is a building (yarn store, knitting, dyeing with vessels and a smoking chimney, finishing, cutting, sewing with a sawtooth roof, packing, dispatch with a truck).
  - Machine lights on each building's wall show running (green), idle (grey) and down (blinking red).
  - Conveyors between departments carry moving parcels whenever work is waiting between them; they stop when nothing is waiting, and stay still under "reduce motion".
  - Tapping a building (or Enter on the keyboard) opens a details drawer: live figure, machines, booked load, next flow and a link to every machine.
  - Plain SVG and vanilla JavaScript; no new library and nothing inline, so the strict CSP still holds. The old `static/map.js` is removed.
- **Sewing floor with drag and drop** (`factorymap.floor`, `GET /map/floor.json`, `POST /map/bundles/<id>`):
  - Per site: a cutting buffer (cut bundles waiting), each sewing line drawn as a conveyor with its bundles as boxes, and a "Sewn" dock.
  - Drag a bundle (mouse or touch) from the buffer to a line to **issue** it, from one line to another to **transfer** it, and onto the dock to mark it **sewn**. Keyboard and tap-tap moves work too; Escape cancels.
  - Each drop calls the same `shopfloor.bundle_step` as the bundle forms: status rules, active sewing line, record version (a stale screen gets "reload"), company scope, `factory.record`, CSRF header, and an audit row naming the operation.
  - New service step `transfer` moves issued work to another line (refused for cut or sewn bundles and for the same line).
  - Read-only staff see the floor without the ability to move; the server refuses their moves with 403.
- **Live means recorded:** the scene and floor refresh every 15 seconds from recorded data. Nothing is simulated.
- **Verification:** `tests/test_floor_map.py` (4 tests): the service transfer step and its refusals with the audit trail, the floor data per site, the endpoint's issue → transfer → sewn path plus missing CSRF, stale version, unknown and wrong steps, and the read-only refusal. Full local suite: 577 passed, 16 failed (the known `test_database_access` checks that need PostgreSQL 17; CI runs them). Playwright at 1440 px and 390 px: the scene renders, the drawer opens, a mouse drag issued a bundle and a keyboard move transferred it, no console errors and no horizontal overflow.

## Job roles, simple mode, live factory map and visual lines — 15 November 2026

- **Permissions:** three new ones.
  - `factory.plan`: orders, planning board and line balancing. These actions moved here from `factory.manage`, which now means factory setup and engineering.
  - `factory.maintain`: breakdowns and maintenance jobs, moved from `factory.record`.
  - `factory.read_all`: see every factory screen without changing anything.
- **Who records what:** quality checks accept `factory.record` or `quality.inspect`. Posting to traceability needs `factory.record` plus `production.post`. Alerts can be acted on by any factory job (not viewers).
- **Areas** (`app/services/jobroles.py`): every factory page belongs to an area (dashboard, planning, floor, maintenance, machines, engineering, setup, lines) and checks it on the server. The sidebar shows only the areas and Core sections a person can use.
- **Ready-made job roles:**
  - Planner
  - Floor supervisor
  - Maintenance technician
  - Quality inspector
  - Manager (dashboard only)
  - Installation is idempotent and only grants permissions the installing admin holds. The demo seed installs them.
- **Simple mode:**
  - People without catalog access (factory-only jobs) land on a big-tile Home with only their job's actions, and the sidebar shows only those screens.
  - Admins can preview any job role: only the menu and Home change, never their real permissions. A banner offers the way back.
- **Team and access:** one person, one job role, with a pause switch, an invite form and plain descriptions of each role, built on the existing access services and their rules (grant only what you hold, keep an active owner, sign out on change). The advanced access screen is still linked.
- **Live factory map** (`app/services/factorymap.py`):
  - Yarn store → knitting → dyeing → finishing → cutting → sewing → packing → shipped.
  - Each station shows machines running, idle and down, today's booked load, and a live figure (yarn kg, batches in vessels, pieces cut waiting, good pieces, pieces to pack, shipped this week), coloured green, amber or red.
  - Animated flows show work waiting between stations and run only when something is waiting.
  - Figures refresh from a JSON endpoint (now 15 seconds, in `static/iso.js`; paused while the tab is hidden).
  - Each station drills down to every machine as a coloured square, grouped by work centre.
- **Visual line view:** each sewing line drawn as station tiles, showing the machine and its status, the operation chips with shares, the load bar against pitch time, and the bottleneck. On a draft balance, dragging an operation onto another station fills in the move form (press Move to confirm). Click or keyboard selection works too (`static/line.js`). "Rearrange the line" opens a draft from the published balance.
- **Verification:** `tests/test_jobroles.py` passes 12 tests:
  - each of the 5 job roles opens only its areas (403 elsewhere), and simple-mode landing and tiles
  - a planner refused output and breakdowns, and an inspector who can record checks but not output
  - admin preview without a permission change
  - a team role change, and a non-admin refused from team
  - the map JSON, station drill-down, the line view's drag form
  - The 64 existing factory tests were updated to the new permissions; the read-only tests now use `factory.read_all`.
  - The tests caught a real gap: quality inspectors were refused at the check routes. Fixed.

## Factory Suite step 8b: yarn-to-carton trace chain — 14 November 2026

- **Data:** migration `f09a01` adds lot links to existing factory records: `knit_rolls.yarn_lot_id`, `dye_batches.fabric_lot_id`, `cut_bundles.cut_lot_id` and `cut_bundles.garment_lot_id`. A check enforces that only sewn bundles with a cut lot can be packed. No new tables: still 99.
- **Posting** (`app/services/factory_trace.py`): each stage is an ordinary Core production run created and posted through `app.services.operations`. That means the same stock journal, idempotency, stock checks and genealogy cycle rules as the Operations screens:
  - **Knit and dye:** the yarn lots on a passed batch's rolls → fabric lot `FAB-<batch>`, by kilograms.
  - **Cut:** a lay's fabric (pieces × the style's kg per garment) → cut lot `CUT-<order>-<lay>`, refused clearly when the batch has too little fabric left.
  - **Sew and pack:** sewn, unpacked bundles → garment lot `<order>-G<n>`, linking the style to its finished item the first time.
  - **Shipping:** garment lots ship through the existing sales order and shipment workflow.
- **Retries and setup:** the run reference is the idempotency key, so a retried posting resumes safely. Units (KG, PCS), item variants and one factory WIP warehouse and location are created on first use.
- **Recall:** the existing trace is unchanged. Started from a yarn lot, it finds the fabric, cut panels and garments and the dispatched quantity.
- **Screens:**
  - Rolls record their yarn lot.
  - A passed batch can be posted to traceability.
  - The order page links to a yarn-to-carton chain page, with "Post cut lays" and "Post packed garments" buttons and a "Start an investigation" link.
- **Demo:**
  - 2 fictional yarn lots are received from a fictional spinner by purchase order and receipt.
  - Rolls carry their yarn lots, and both passed batches are posted as fabric.
  - PO-27006 is cut, packed (270 pieces) and shipped as SH-PO-27006-1.
  - PO-27010's lay is refused because its batch has 240 kg and the lay needs 270 kg. This is left on purpose to show the stock check.
  - A draft investigation, RC-YARN-2611-A, is opened on yarn lot YRN-2611-A. Locally, the unchanged trace reported 270 garments dispatched.
- **Verification:** `tests/test_factory_trace.py` passes 3 tests:
  - the full chain: yarn received, rolls, batch, fabric 80 kg, two lays posted and a third refused for 15 kg against 5 kg left, packing 100 pieces, a sales order and shipment, and the existing recall trace reporting 100 dispatched
  - yarn lot validation
  - screens, and read-only 403
- **Also:** a nondeterministic tie in the DHU alert text (CI failure on the 8a commit; all other tests had passed) is fixed: ties go to the alphabetically first defect.

## Factory Suite step 8a: line quality — 14 November 2026

- **Data:** migration `f08a01` adds `line_quality_checks` and `line_check_defects`, and adds `quality_dhu` to the alert kinds. The schema is now 99 tables: 72 Core plus 27 Factory.
  - A check records stage (in-line or end-line), hour, order, pieces checked, pieces with defects and total defects.
  - Defect rows are per type, naming the bulletin operation (and optionally the station) at fault.
  - Both tables are append-only quality evidence: the immutable-history trigger applies, the runtime has SELECT and INSERT only, and corrections restate a check.
- **Rules** (`app/services/linequality.py`):
  - Checks are only for released orders.
  - Defects ≥ pieces with defects ≤ pieces checked.
  - Defect operations must belong to the order's bulletin; each type is listed once per operation.
  - A correction needs a reason.
- **Figures:** DHU = defects ÷ pieces checked × 100; defect rate = defective pieces ÷ checked.
- **Alert:** end-line DHU above 7.5 over at least 50 checked pieces (critical above 15), naming the most frequent defect.
- **Screens:**
  - The tablet line page gains quality checks with in-line and end-line DHU, defects ranked by operation, a check form with three defect rows, and a correction page with history.
  - The floor overview gains an end-line DHU column.
- **Demo:** about 460 fictional checks on the lines running released orders; QIE2-L03 (DHU around 11) and PARK-L06 run worse than the rest.
- **Verification:** `tests/test_linequality.py` passes 4 tests:
  - the DHU worked example (4 defects in 30 = 13.3), defects by operation, correction, and immutability of both tables
  - validation
  - the DHU alert
  - screens, and read-only 403

## Factory Suite step 7: maintenance — 14 November 2026

- **Data:** migration `f07a01` adds `maintenance_plans` and `maintenance_tickets`, and adds `maintenance_overdue` to the factory alert kinds. The schema is now 97 tables: 72 Core plus 25 Factory.
  - **Plans:** preventive work per machine class (interval in days, duration, tasks), maintained in Factory setup.
  - **Tickets:** breakdown or preventive, open → in progress → closed. Database checks enforce the time order (reported ≤ started ≤ finished), that closing requires the work done, and that only preventive tickets have a plan. A partial unique index allows one unfinished ticket per machine.
- **Machine status follows tickets** (`app/services/maintenance.py`), and every change is an immutable machine status event, so planned capacity follows automatically:
  - Reporting a breakdown puts the machine into maintenance immediately.
  - A preventive job keeps the machine running until work starts.
  - Closing a ticket returns it to service.
- **Schedule:** a plan is due `interval_days` after its last closed job on each machine, or after commissioning.
- **Reliability over 90 days:**
  - MTTR = average report-to-repair hours.
  - MTBF = hours in service ÷ breakdowns.
  - Response = report-to-start time.
- **Alert:** one per plan for overdue jobs that have no ticket open. It carries the machine count, and becomes critical once any job is 14 days late.
- **Screens:**
  - **Maintenance overview:** unfinished tickets; jobs due by plan, with overdue and 14-day counts and an "Open job" button per machine; the machines that fail most; and a breakdown report by asset tag.
  - **Ticket page:** start, then close with the work done and parts.
  - **Machine maintenance history:** reached from each machine's page, with MTBF and MTTR.
- **Demo:**
  - 9 plans across knitting, dyeing, finishing, cutting and sewing.
  - A preventive history spread so about 5% of jobs are overdue: 3 alerts covering 13, 14 and 17 sewing stations.
  - 17 past breakdowns, including a repeat offender (KNT-SJ-03), and in-progress tickets for the 6 machines that were already down.
  - Machines are dated as commissioned on 1 March 2024 (fictional).
- **Verification:** `tests/test_maintenance.py` passes 5 tests:
  - capacity drops and recovers with a breakdown, one unfinished ticket per machine, and the start/close rules
  - the schedule after a preventive job
  - the MTTR/MTBF/response worked example
  - overdue alerts counting down as jobs are opened
  - screens, and read-only 403
- **Dependency audit:** CI's pip-audit flagged CVE-2026-128089 in dnspython 2.9.1, a dependency of email-validator; all 571 tests had passed. Both lockfiles now pin the fixed 2.9.2 (`uv pip compile --upgrade-package dnspython`, hashes regenerated); pip-audit is clean locally for both.

## Factory Suite step 6: alerts and factory dashboard — 13 November 2026

- **Data:** migration `f06a01` adds `factory_alerts`. The schema is now 95 tables: 72 Core plus 23 Factory.
  - Each alert has a kind, severity, a dedupe key and links to the line, machine, order or dye batch involved.
  - It records first seen, last seen and cleared times, an owner, acknowledgement, and resolution with a required note.
  - A partial unique index keeps one unresolved alert per condition.
- **Checks** (`app/services/alerts.py`):
  - **Efficiency:** over a line's last three logged hours, more than 5 points below plan (warning) or above it (info). The plan is target × balance efficiency.
  - **Machine down:** in maintenance for more than 30 minutes, or one stop over 30 minutes (critical after 24 h).
  - **Late orders:** critical once released.
  - **Starving lines:** for lines that use bundle tickets, issued work below one hour of planned output.
  - **Relaxation breach:** fabric cut before its relaxation time.
- **How alerts behave:**
  - `scan` reconciles findings with stored alerts: it adds new ones, refreshes ongoing ones and marks cleared ones. It runs on "Run checks now" and automatically after every floor and planning change; a failed check never undoes that change.
  - Acknowledging can assign an owner, who gets an in-app notification (`factory_alert`).
  - A resolved condition that still exists is raised again as a fresh alert.
- **Dashboard:**
  - Capacity booked for the next 14 days by site and department.
  - Sewing efficiency per site per day for the week to the latest day with entries.
  - OEE per site: availability × performance × quality.
  - Top downtime reasons by operator-minutes.
  - Orders on time and orders at risk (two days of slack or less), plus the latest alerts.
- **Navigation:** Dashboard and Alerts (with an unresolved count) lead the Factory group; the capacity overview is renamed "Capacity".
- **Demo:** the checks run on the fictional history (about 20 alerts across all five kinds), one is acknowledged with an owner, and an earlier resolved alert is kept.
- **Verification:** `tests/test_alerts.py` passes 6 tests:
  - the efficiency window, low to high on the same key
  - late orders, machine down escalating at 24 h, and clearing
  - relaxation breach and the starving threshold (80 pieces an hour)
  - acknowledge, assign, notify and resolve, including re-raising
  - screens, and read-only 403
- **CI fix:** the step 5 push failed bandit (B704, `Markup` around segno's SVG). All 560 tests had passed. QR codes are now drawn from escaped SVG path data built from the QR matrix, so no raw HTML is inserted; `bandit -r app -q` passes locally.

## Factory Suite step 5: shop floor execution — 13 November 2026

- **Data:** migration `f05a01` adds six tables. The schema is now 94 tables: 72 Core plus 22 Factory.
  - `downtime_reasons`: each says whether its time is off-standard (left out of efficiency) or counts against the line.
  - `output_logs`: hourly good pieces, rejects, operators and minutes, with the garment SAM copied in when recorded.
  - `downtime_events`: minutes and operators affected, optionally against one machine of the line.
  - `knit_rolls`, `dye_batches` and `cut_bundles`.
- **History is append-only:**
  - Output logs and downtime events have the reviewed immutable-history trigger. The runtime is granted SELECT and INSERT only, enforced by `operations/database_access.py` (IMMUTABLE).
  - A correction is a new row that restates the hour or stop, needs a reason, and points at the original. The newest row counts; zero minutes withdraws a stop.
  - A partial unique index allows one original entry per line, day and hour.
- **Rules** (`app/services/shopfloor.py`):
  - Output only for orders released to the floor, no future days, and late entries up to 7 days.
  - A stop's machine must belong to the line.
  - Rolls come from knitting machines and grade C rolls are never dyed. A batch must fit the vessel's rated kg (with a warning under half full); its steps are loaded → dyeing → passed / re-dye / rejected, and re-dye rolls can be loaded again.
  - Bundles are cut only for released orders, from passed batches. They are numbered after the order, capped at the order quantity plus a 5% cutting allowance, and move cut → issued to a line → sewn.
  - A new permission, `factory.record`, separates floor recording from factory setup (`factory.manage`).
- **Efficiency:** earned (good × SAM) ÷ (operators × minutes − approved off-standard minutes). The floor compares it with target × balance efficiency, because a line paced by its bottleneck cannot earn more.
- **Screens:**
  - **Shop floor overview:** every line by site, with hours logged, good pieces against plan, efficiency, rejects and downtime. With no entries yet today it shows the latest day that has them, and says so.
  - **Tablet line page:** hour-by-hour against plan, stops, large-touch entry forms for an hour and a stop, and correction pages with full history.
  - **Batch cards:** knit rolls, dye batches (load, start, result) and cut bundles. Bundles have cutting progress per order, a scan box, a bundle page with a QR ticket (segno 1.6.6, inline SVG, no external calls) and printable ticket sheets.
- **Demo:** 8 downtime reasons, plus two days of hourly output on the 16 lines running released orders (314 entries, one corrected), a power cut across the Apparel Park lines, a few line stops, 36 rolls, 3 dye batches and 56 bundles.
- **Verification:** `tests/test_shopfloor.py` passes 7 tests:
  - the efficiency worked example, with restatements and a withdrawn stop
  - output rules, corrections, and the database refusing UPDATE and DELETE
  - downtime off-standard handling
  - roll, batch and re-dye rules
  - bundle numbering and the cutting cap
  - screens through CSRF, QR tickets, and read-only 403

## Factory Suite step 4: line balancing — 13 November 2026

- **Data:** migration `f04a01` adds `line_balances`, `line_stations` and `station_operations`. The schema is now 88 tables: 72 Core plus 16 Factory.
  - A balance lays out one style's published bulletin on one sewing line, which is an existing sewing work centre. The newest published revision is what the line runs.
  - Published balances are frozen by the existing draft-document and draft-line triggers.
  - Assignments reference their station through a composite key that includes the balance, so the database proves a station's work belongs to the same balance.
  - A machine can serve only one station per balance.
- **Calculations** (`app/services/balancing.py`, pure functions):
  - station load = Σ share × SAM
  - pitch time = garment SAM ÷ stations
  - bottleneck = the busiest station
  - balance efficiency = SAM ÷ (stations × bottleneck)
  - output = productive minutes × efficiency ÷ bottleneck
  - output lost to imbalance compared with a perfectly balanced line
  - work not fully assigned, stations mixing machine types, and machine shortfalls per type on the line
- **Auto-balance:**
  - Operators are shared between machine types so the busiest type is as light as possible.
  - Each type's work is then divided evenly in sewing order, splitting an operation between neighbours only where a boundary falls inside it.
  - Working machines of the right type are assigned to stations. A machine under maintenance is not used.
- **Editing and history:**
  - Move all or part of an operation to another station or a new one. One operator works one machine type, and a stale version is refused.
  - Suggestions: the best single move off the bottleneck (whole operations preferred), and adding a floating operator. Each shows the new bottleneck and the extra pieces per day.
  - Publish (only when every operation is fully assigned), start a new revision from a published one, discard a draft.
- **Screens:**
  - A line balancing overview: every sewing line grouped by site, with what it runs, stations, balance efficiency and pieces a day.
  - A line page: balance history, machines on the line, and a "balance a style" form.
  - The balancing board: station load bars against the pitch line, the bottleneck highlighted, the cost of imbalance with its arithmetic, suggestions with Apply buttons, a move form and re-layout.
- **Demo:** all 38 fictional sewing lines are balanced and published, sized to the machines each line actually has. QIE2-L03 and PARK-L02 were left uneven on purpose (about 59% and 61%) to show the bottleneck tools. RWD-L01 has a changeover draft.
- **Verification:** `tests/test_balancing.py` passes 10 tests on a hand-calculable five-operation line:
  - operator split by machine type, the even split, metrics, and unassigned and mixed-type detection
  - suggestions, machine assignment with a down machine
  - moves, rejection of incompatible machine types and stale versions, publishing
  - the database refusing changes to a published balance
  - revision copy and discard, input validation, screens through CSRF, and read-only 403

## Factory Suite step 3: orders and capacity planning — 13 November 2026

- **Data:** migration `f03a01` adds `production_orders` and `capacity_bookings`, the day-by-day ledger per order, stage and work centre. The schema is now 85 tables: 72 Core plus 13 Factory.
- **Stage loads:** `app/services/planning.py` turns an order into stage loads from its style:
  - knitting kg = pieces × fabric kg × 1.10
  - dyeing kg = pieces × fabric kg × 1.05
  - finishing metres = Σ pieces × kg × 1000 ÷ (GSM × width)
  - cutting panels by product type
  - print impressions
  - sewing SAM minutes from the frozen bulletin
  - packing pieces
- **Booking rules:**
  - Each stage is booked day by day against real capacity (machine rates × productive shift hours, holidays), after earlier orders.
  - Orders are placed in priority order, then by ex-factory date.
  - Transit between sites and fabric relaxation are added, rounded up to whole days.
  - Sewing is split across the chosen number of lines, using those that finish earliest.
  - Released orders keep their bookings and later orders plan around them.
  - The result is deterministic, and late orders are detected.
  - What-if previews re-plan in memory without writing.
- **Screens:**
  - **Planning board:** a 4-week heat map per department (booked ÷ capacity, no-shift days marked) and a Gantt-style order timeline with ex-factory markers, with week paging. Each department drills down to its work centres.
  - **Orders:** a production order list, and an order page with the plan by stage. Each gap is explained (transit, relaxation, then waiting for capacity), along with the load arithmetic.
  - **What-if panel:** sewing lines and priority, showing the new finish and any order that would become late, with an apply button.
  - **Actions:** release, complete and cancel (which frees capacity).
- **Demo:** 14 fictional orders (18,000 to 90,000 pieces). Three are released and two finish late, so the board shows real pressure. Knitting is at capacity in week 1 and cutting in weeks 2 and 3. Cutter (4,000 panels/h) and packing (600 pieces/h per table) ratings were corrected to realistic values, including in a demo seeded earlier.
- **Verification:** `tests/test_planning.py` passes 8 tests on a hand-calculable two-site factory: loads, the 29 h transit-plus-relaxation offset, sewing split, carry-over across a holiday, priority order, frozen released plans, late detection, what-if without writes, cancel, the bulletin requirement, screens and actions through CSRF, and read-only 403. Full local suite: 527 passed. The only failures were the 16 PostgreSQL 16 `MAINTAIN` tests.

## Factory Suite step 2: styles and work content — 13 November 2026

- **Data:** migration `f02a01` adds `styles`, `fabric_specs`, `operation_bulletins` and `bulletin_operations`. The schema is now 83 tables: 72 Core plus 11 Factory. Published bulletins are frozen in the database by the existing draft-document and draft-line triggers. Runtime grants and RLS are handled exactly as in `f01a01`.
- **SAM:** `app/services/engineering.py` calculates operation SAM as basic × (1 + allowance), rounded half-up to 4 places; a database check enforces the same formula. It also gives garment SAM, the blueprint's target output and pitch time, and an operator split by machine type.
- **Revisions:** revision 1 starts empty. Each later revision copies the previous one, and only one draft can be open per style. Publishing needs at least one operation. A draft can be discarded.
- **CSV import:** operations can be pasted in a GSD-style CSV (sequence, operation, machine class code or name or "manual", basic minutes, optional allowance as 25 or 0.25). Every row is checked first and errors name the line. The import replaces or appends all-or-nothing, with at most 300 rows or 64 KB, and nothing is stored as a file. A downloadable template shows the columns.
- **Screens:** a styles list with current SAM, and a style page with fabric (kg per garment, relaxation hours) and bulletin revisions. The bulletin page has operations, totals, work content by machine, publish and discard, and a line preview with adjustable operators, minutes and efficiency. Operation add/edit forms and the import form complete it. Buyers are limited to customer partners.
- **Demo:** the seed now adds 3 fictional buyers and 8 styles (tee, long sleeve, polo, tank, leggings, sweatshirt, hoodie, jogger) with fabric specs and published bulletins: 98 operations, SAM 4.94 to 19.21. It also fills in styles for a demo seeded before step 2.
- **Verification:** `tests/test_engineering.py` passes 8 tests. They cover SAM rounding, targets, pitch and station split; the buyer rule; revision copy, publish freeze (service and database triggers) and discard; the all-or-nothing CSV rules; cross-company 404; the screens and forms through CSRF; and read-only 403. Full local suite: 519 passed. The only failures were the 16 PostgreSQL 16 `MAINTAIN` tests.

## Factory Suite step 1: factory model and machine register — 13 November 2026

First slice of the approved Factory Suite (Machine Capacity Management) plan in documentation/docs/14_Factory_Suite_MCM_Plan.md.

- **Data:** migration `f01a01` adds 7 company-owned tables, all with same-company composite keys: `shift_patterns`, `work_centers`, `machine_classes`, `machines`, `machine_status_events` (immutable history trigger), `calendar_exceptions` and `site_transit_times`. The schema is now 79 tables: 72 Core plus 7 Factory.
- **Production access:** the migration copies the runtime grants of `items` to the new tables (read and add only on the status history). It also revokes PUBLIC and Supabase API roles and disables automatic RLS on its own tables. A local check used a temporary stand-in runtime role, which got full DML on the new tables and SELECT/INSERT only on the history. `operations/database_access.py` now expects 79 tables, with the status history treated as immutable.
- **Capacity engine:** `app/services/capacity.py` implements the blueprint formulas for knitting, dye batches, stenters, rate machines and sewing stations, plus a shift-hour calendar. Every number carries its written working.
- **Screens:** Factory floor (capacity today by department and site; sewing lines grouped), a setup hub, list, detail and form pages for all six registers, and machine detail with the capacity working, status change and permanent history. Work-centre detail shows its machines and a 14-day capacity calendar.
- **Permissions:** new `factory.read` and `factory.manage`. These are in the Core catalogue, so `init-business` grants them to owners.
- **Demo:** `flask seed-factory-demo --owner-email …` (development mode) creates the fictional Lahore Knit Mills (demo): 6 sites, 47 work centres and 1,156 machines, with 7 down or idle. It takes about 2 seconds locally and is idempotent. The deploy workflow has a new `factory_demo` input.

Verification (local PostgreSQL 16, Redis 7):
- `tests/test_factory.py` passes 13 tests: formula examples (knitting, dyeing, 840 pieces per shift), shift and holiday hours, register rules, status history immutability, cross-company rejection, 403/404 access, the demo seed, and every factory screen.
- The table-count contracts were updated to the 72 Core tables plus exactly these 7.
- Upgrade, downgrade and re-upgrade succeeded, and the offline SQL contains no percent signs.
- Browser pass at 1440 px: no overflow, console errors or 5xx responses after replacing Bootstrap's blocked data-URI select and checkbox icons with native controls.

Live deployment:
- Deploy run 43439399109 applied migration `f01a01` to Supabase. Its seed step stopped because the deploy's owner email did not match the stored account exactly.
- Deploy run 43441136204 seeded the demo with `--owner-of recalltrace-demo`: "6 sites, 47 work centres and 1156 machines created". Health `/health/ready` returned `ready` and the factory CSS is served.
- CI on PostgreSQL 17 (run 43441131396) passed 526 of 527 tests, including every database-access test with the 79 tables. The single failure was the demo test refusing fixtures under `APP_ENV=testing`; fixed in the next commit.
- **Not verified here:** signed-in live factory pages. There are no owner credentials in this session, so the runtime role's access to the new tables has only been verified locally with a stand-in role.

## Live malware scanning — 11 November 2026

Azure VM `recalltrace-scan` (Ubuntu 24.04, Standard_B1ms, 2 GB) in India South Central, created after Central India and UAE North had no B1ms capacity for this subscription. Only ports 22, 80 and 443 are open; SSH is key-only. `operations/scanner/setup.sh` installed ClamAV, the token-protected service and Caddy HTTPS. Verified on the VM over HTTPS: clean file `clean`, EICAR test string `infected`, wrong token HTTP 401, about 1.45 GB of 1.9 GB memory used. Deploy run 43003273817 reported "Malware scanning: enabled" and readiness HTTP 200; the quarantine banner is gone from the live site. The owner starts and stops the VM in the Azure portal; while it is stopped, uploads stay quarantined. Azure's built-in auto-shutdown is not offered in this region, and the self-deallocation alternative (VM-scoped role assignment) awaits the owner's approval.

## Malware scanner prepared — 11 November 2026

Added `operations/scanner/` (service, one-command Ubuntu setup with ClamAV and Caddy HTTPS, README) and bearer-token support in the app (`SCANNER_TOKEN`, required in production for an HTTPS scanner). The deploy workflow enables real scanning when the `SCANNER_ENDPOINT` and `SCANNER_TOKEN` secrets exist. Tests: `tests/test_scanner_service.py` exercises the service against a fake ClamAV socket (clean, infected, wrong or missing token, oversized, ClamAV outage, weak token); evidence and configuration tests cover sending and requiring the token. **Not yet done:** the Azure VM itself, so the live site still runs with scanning unconfigured.

## Overview page and investigation workflow UX — 11 November 2026

- New company **Overview** (landing page after choosing a company, first sidebar item): counts of open investigations, lots on hold, open quality issues and lots in stock, each linking to its list; open investigations; your open tasks; lots on hold; recent activity written as plain sentences from the audit log.
- Investigation page: progress stepper (Draft, Submitted, Approved, Closed), a "Next step" panel holding the stage's main action, a summary row, affected shipments first, and secondary forms folded into disclosures. All forms, endpoints and rules are unchanged.
- Readable dates everywhere (`when`: "4 Nov 2026, 22:06 UTC"; `day`: "4 Nov 2026").
- `app/static/app.js` (same-origin, CSP-compatible, optional): confirmation before delete/archive/remove/revoke/reject buttons, and a quick row filter above tables with eight or more rows.
- Tests: new `tests/test_overview.py`. Full suite **488 passed, 16 failed** (the PostgreSQL-17-only privilege tests); Ruff and Bandit clean; desktop and phone screenshots without overflow or browser errors.

Live measurement after the performance deploy (run 42983306027): static assets served from Vercel's CDN (`x-vercel-cache: HIT`, about 0.17 s, one-year immutable caching). Sign-in page server time about 281 ms, of which about 279 ms is a single Redis call: the Upstash database is in a distant region from the Mumbai function. Moving it to ap-south-1 would remove about 0.3 s per Redis call; the owner chose to leave it for now.

## Request performance — 11 November 2026

See DECISIONS.md for the measured baseline and design. Locally, queries per signed-in page fell from 14 to 9 (investigations), 22 to 13 (operations) and 16 to 11 (quality); static requests make zero Redis calls. New `tests/test_performance.py` covers versioned immutable static caching without cookies, private pages with Server-Timing, the once-a-minute activity write, and authorization being re-read under the company lock. Full suite: **483 passed, 16 failed** (the PostgreSQL-17-only privilege tests); Ruff and Bandit clean. Live before/after numbers are recorded below once deployed.

## Recall desk interface — 11 November 2026

Later the same day: the owner's logo was added, the accent changed to the logo navy, and a brand layer added a navy sidebar, navy next-action cards, mascot empty states and a split sign-in page. A final pass switched to Poppins and Montserrat, pill buttons with arrow chips, soft status badges, and a motion system (page transitions, theme reveal, scroll reveal, count-up figures, clickable rows) that respects reduced motion (see DECISIONS.md).

The dark console look was replaced with a light-by-default "recall desk" design; dark follows the system setting or the toggle. The full rationale is in DECISIONS.md. The navigation now shows a company / section breadcrumb and a single Catalog entry with tabs. Overview, investigation, quality, operations, master data, catalog, company access, companies, search and trace pages were restructured. Templates and CSS changed; routes, permissions and business rules did not.

## Interface redesign and quantity formatting — 4 November 2026

New app shell and design system (see DECISIONS.md): grouped sidebar navigation, locally bundled IBM Plex Sans, quality-tag status colours, compact tables, a sign-in page that explains the product, and quantities without storage padding. `app/presentation.py` provides the `qty` and `tag` filters (tags built with auto-escaping `Markup.format`).

Local verification: full suite **479 passed, 16 failed** (the same PostgreSQL-17-only privilege tests); new `tests/test_presentation.py`; Ruff and application Bandit clean. Chromium screenshots of sign-in, companies, investigations, case, trace, operations, quality, items, master data and company access at 1440px and 390px showed no horizontal overflow and no browser errors.

## Readable labels and demonstration data — 4 November 2026

Screens now explain codes to first-time viewers: lots read "L1 — LED desk lamp" in stock, master data, investigations and the trace graph/table; investigation exposure shows "Shipment C10-S1 to Northside Home Stores (fictional retailer), lot L1 — LED desk lamp" instead of line UUIDs; trace evidence paths name production runs (C10-RUN-A) instead of UUIDs; SKU totals show product names; detail pages use plain labels ("Product (SKU)", "Supplier", "Warehouse") instead of "variant id"; the company heading no longer says "/ Catalog" on every page.

New idempotent, development-mode-only `seed-demo-extras` command (run by the deploy workflow's bootstrap) renames the generic fixture names (only while still unchanged) and adds fictional, `.test`-addressed records through the normal services: item categories and classifications, supplier/customer contacts and addresses, a supplier part number, a carrier, a published incoming-inspection checklist, a completed inspection of C10 with two failed checks, a high-severity quality issue linked to it, and an investigation task and discussion note. No holds, approvals or notices are created, so those remain live demo steps.

Local verification (PostgreSQL 16, Redis 7): full suite **470 passed, 16 failed**; the 16 are the same PostgreSQL-17-only `MAINTAIN` privilege tests in `tests/test_database_access.py`. New `tests/test_demo_extras.py` checks idempotency and the rendered labels. A local Chromium pass over operations, quality, lots, supplier item, investigation and trace pages showed the new labels with no page errors.

## Live Vercel backend — 4 November 2026

**https://recall-trace-three.vercel.app** is the real Flask backend (not the read-only preview). Deploy run [41909004874](https://github.com/Muhammad-Faizan-1606/Recall-Trace/actions/runs/41909004874) from `main` returned `/health/live` → `{"status":"alive"}` and `/health/ready` → HTTP 200 `{"status":"ready"}`, which executes PostgreSQL `SELECT 1` through the Supabase transaction pooler (restricted `recalltrace_runtime` role, `sslmode=verify-full` with the bundled Supabase root CA) and pings Upstash Redis over verified TLS for sessions and rate limits.

The operator bootstrap ([run 41898005923](https://github.com/Muhammad-Faizan-1606/Recall-Trace/actions/runs/41898005923)) applied `c72a04` to Supabase, created company `recalltrace-demo` with its owner and Core permissions, and seeded the fictional C10 case: 150 lamps produced (110 dispatched, 40 on hand) and 50 unused switches, matching the specification. Mail uses Resend's `onboarding@resend.dev` sender, which only delivers to the Resend account's own address; the owner chose not to change DNS on a business domain. Malware scanning is the explicit `SCANNER_MODE=unconfigured` opt-in, so uploads stay quarantined with a visible banner. Deployment problems found and fixed on the way: a newline in a pasted secret, the offline-SQL `%%I` trigger defect (`c72a04`), missing mail secrets and a runtime-role password mismatch.

Live Chromium check (1440px and 390px): `/login`, `/invitations/accept` and `/` (redirects to sign-in) return 200 with the quarantine banner and no horizontal overflow; a wrong login shows the generic "Invalid email or password"; a POST without a CSRF token returns 400; the session cookie is `__Host-recalltrace` with Secure/HttpOnly/SameSite=Lax; responses carry HSTS, a restrictive CSP and `nosniff`. The owner reported a successful sign-in on the live site.

**Not yet verified live:** the authenticated MFA/trace/approval walkthrough by an automated check (credentials are not shared with the agent), the scheduled outbox worker's first real delivery, evidence upload quarantine on Vercel and load/recovery behaviour. This is a university demonstration deployment, not a production-readiness or security certification.

## Vercel deployment workflow — 4 November 2026

**Production defect found and fixed by the first real bootstrap.** The Supabase schema had been applied from offline SQL, which escapes `%` to `%%`; the draft-line guard therefore executed the literal `%I` and rejected every document-line insert/update/delete (purchase orders, receipts, production, shipments). Migration `c72a04` rebuilds `recalltrace_child_guard` with `quote_ident` concatenation, which renders identically online and offline; `tests/test_offline_migration_sql.py` guards the offline rendering. The bootstrap run also confirmed live verified-TLS PostgreSQL access through the Supabase pooler and created the company, owner and Core permissions.

Added the manual `deploy-vercel.yml` operator workflow (optional company/owner/C10 bootstrap, production deployment, readiness check), the scheduled `outbox-worker.yml`, URL/host normalization in `app/vercel.py`, and the explicit `SCANNER_MODE=unconfigured` demonstration opt-in with a visible quarantine banner. See DECISIONS.md and documentation/VERCEL.md. Vercel Git auto-deployments are disabled.

Local verification on PostgreSQL **16** and Redis 7 (this session had no Docker): `pytest -q` gave **466 passed, 16 failed**. All 16 failures are in `tests/test_database_access.py` because PostgreSQL 16 lacks the `MAINTAIN` privilege; they fail identically without these changes. CI's PostgreSQL 17 is the authoritative run. 30 Vercel cases pass, including the new normalization, host, scanner-mode and Git-setting tests. Ruff check/format (102 files) and application Bandit passed. **Not yet executed:** the GitHub secrets, the Supabase root certificate, the real Vercel build, live database/Redis TLS and the bootstrap/seed against Supabase.

## Vercel backend preparation — 4 November 2026

The owner has a Vercel account and requested backend deployment; no Vercel project is created or authenticated here yet. Added a separate `index:app` entrypoint, explicit Python 3.13/Flask settings, hash-verified binary-wheel installation, Mumbai function region and a requested 60-second duration. The adapter requires production mode and Supabase storage, closes idle PostgreSQL connections with `NullPool`, bounds PostgreSQL/Redis connection waits, and retains the existing scanner/sender/TLS/host/cookie checks. The Vercel file ceiling is 4 MiB with explicit rejection of existing larger objects; other deployments retain 10 MiB. Local credentials/private reports are excluded from uploads; operational templates remain included. See documentation/VERCEL.md.

The full local PostgreSQL/Redis regression run passed **470 tests in 141.19s**, with deprecations treated as errors. After the final Vercel-only storage guard and isolated entrypoint case, **88 focused Vercel/evidence/preview cases passed in 2.45s**. The isolated import exercised the actual backend entrypoint, 72 models, an operational template and liveness without `.env`, `instance/` or operator files; provider calls were not made. Actual Git-style upload-ignore checks confirmed private paths are excluded and required backend/template files remain included. Ruff, application Bandit and diff checks passed. No production schema change was needed.

Render's current authenticated inventory returned HTTP 200 and no RecallTrace backend. Vercel API access remains missing: saved a `VERCEL_TOKEN` requirement and `api.vercel.com` destination to the environment draft, without supplying a token or publishing/applying the draft. A real Vercel project/build, hosting secrets, trusted database certificate, native database/Redis checks, scanner, sender, supervised worker and owner bootstrap remain outstanding. These local changes do not establish a live backend or production readiness.

## Upstash preparation — 4 November 2026

The owner supplied matching native TLS URLs in the direct runtime settings `SESSION_REDIS_URL` and `RATELIMIT_STORAGE_URI`. Both are observed ready and parse as database `/0` with explicit required certificate/hostname verification. Their existing distinct session/rate prefixes remain unchanged. Native verification failed before TLS/authentication at executor DNS; a public control hostname failed too. This workspace has no supported public raw-TCP route, so neither the password nor provider session/Lua behavior has been verified. Existing local development/test Redis configuration was preserved. See documentation/UPSTASH.md for Free-plan setup and safe provider checks; do not treat URI validation or a REST response as native application readiness.

## Public frontend published — 4 November 2026

The owner enabled Pages with GitHub Actions as its source. The previously blocked publishing workflow was rerun and **succeeded**, including build/export/artifact upload and deployment. The public read-only sample UI is **https://muhammad-faizan-1606.github.io/Recall-Trace/**, with enforced HTTPS and no login. [Publishing proof](https://github.com/Muhammad-Faizan-1606/Recall-Trace/actions/runs/41818371923) matches tested source `fae81b8`; its separate full integration/security workflow passed too. A sanitized live deployment report is retained privately in `instance/preview/pages-live-report.json`.

The static artifact was verified locally in Chromium across eight screens at 1440px/390px, including navigation, graph, assets and read-only behavior. Direct public HTTP/browser verification from this managed environment is not claimed: the Pages hostname is outside its active network allowlist. This publishes the requested fictional frontend preview only. Production database connectivity, email, Redis, worker/scanner, evidence/recovery and business readiness remain separate; no production credentials or business data are in the site.

## Read-only frontend preview — 4 November 2026

Render's actual free-service creation was blocked by HTTP 402 requiring payment information; no resource or upgrade was created. Prepared a free GitHub Pages alternative with a pinned deployment workflow and static exporter. GitHub's integration returned HTTP 403 when enabling Pages; the owner subsequently completed Settings → Pages → Source → GitHub Actions as recorded above. The static export contains only fictional UI/public assets, not credentials, application source or database files. **49 isolated preview/export cases passed in 0.45s**; all 16 HTML routes are exported under `/Recall-Trace`.

The owner authorized a public frontend demonstration while the remaining production services are arranged. Added an independent, explicitly enabled `app.preview:create_preview_app()` factory with eight fictional sample screens, a C10 SVG trace and separate preview styles/Render blueprint. It reuses the Jinja base through two default-preserving template blocks. It initializes no production clients, accepts no business mutations and includes no real database, storage, auth or delivery credentials. The normal production factory/Docker command and service requirements remain unchanged.

**36 isolated preview tests passed in 0.54s.** Actual Chromium passed all eight screens at 1440px and 390px, navigation/trace SVG, layout bounds, disabled mutations and no browser errors/cookies. Ruff check/format (96 Python files), application Bandit and diff checks passed. Public deployment status is recorded after the provider's actual build/health result; local success alone is not a live URL claim. See documentation/FRONTEND_PREVIEW.md.

## Live private storage — 4 November 2026

The user-supplied `SUPABASE_SERVICE_KEY` binding and project hostname are active. Created `recalltrace-private` with `public=false`, a 10 MiB limit and the adapter's `application/octet-stream` MIME type. The real application storage adapter passed upload/download byte and checksum checks, incorrect-digest rejection, anonymous denial on private/public object routes, and deletion followed by an independent listing check. The harmless test object was removed; no application/business rows were created. The real scanner remains unconfigured and returned `unavailable`. The storage key was used only through its secure binding, never downloaded or persisted locally. Sanitized proof is retained privately in `instance/production/storage-report.json`.

This validates provider storage behavior, not a complete deployed evidence/tenant/scanner/recovery workflow. No RecallTrace web service is public yet. Sender domain, authenticated TLS Redis and suitable free worker/scanner hosting remain unresolved. [GitHub CI passed for `d2a5f68`](https://github.com/Muhammad-Faizan-1606/Recall-Trace/actions/runs/41807505023), including tests, dependency audits and both image scans; application runtime source is unchanged by this storage setup.

## Cloud database setup — 4 November 2026

The existing dedicated Supabase `Recall Trace` project now contains the actual 72 Core tables plus Alembic metadata, head `c72a03`, with separate migration/runtime logins and reviewed object grants. A fresh cloud verifier completed **70 read-only catalog queries with zero findings**; every Core business table is empty. New restricted credentials are retained only in an ignored private directory (0700, files 0600); no existing PostgreSQL password, provider guard or non-application data was changed. Native PostgreSQL authentication/TLS from an application runtime remains unverified.

Database TLS enforcement was enabled through the provider API and read back as applied successfully. The application `public` schema was removed from both Data API exposure and its extra search path; `graphql_public` exposure and `extensions` search path were preserved. These verified provider settings supplement the direct API-role grant revocations. End-to-end native database and anonymous external API tests remain separate deployment gates. Sanitized reports are retained privately under `instance/production/` so they survive restoration with the checkout's private state.

Supabase's canonical automatic-RLS event function required a narrowly reviewed operator-tool opt-in; its exact body, ownership, return type and attachment are checked. Provider functions/event triggers remain intact. Only the 73 new backend application objects had automatic RLS disabled; Flask tenant authorization plus restricted database grants govern them. **41 database-access regressions passed in 5.59s** after restoration, with deprecations treated as errors. Ruff check/format (93 files), operator Bandit and diff checks passed. Runtime build inputs are unchanged from `95148b4` by Git comparison.

Management access to Render/Supabase/Resend is active. [GitHub CI passed for published commit `4ea28c2`](https://github.com/Muhammad-Faizan-1606/Recall-Trace/actions/runs/41688141146). No RecallTrace web service was created; the unrelated suspended Render service was preserved. Resend has no sending domain. Private storage was connected and verified later on 4 November as recorded above. Redis and free worker/scanner hosting remain unresolved; the owner confirmed no always-on local/university compute is available. No real email or paid resources were created. See documentation/PRODUCTION_LAUNCH.md for current external gates; earlier disconnected-account statements below describe the prior preparation stage.

## Production deployment preparation — 3 November 2026

The owner confirmed existing Render, Supabase and Resend accounts. No provider credentials, inspected resources or public production URL are connected here. Secure API-key requirements and API destinations were saved to the cloud environment draft; saving does not apply/publish the configuration or provision resources. GitHub source pushes work, but the Actions API request was forbidden in the current runtime. Redis and free-eligible worker/scanner hosting still need to be arranged. See documentation/PRODUCTION_LAUNCH.md for the explicit external release gates; none is marked passed based on local testing alone.

Added host-only `operations/database_access.py` with explicit atomic provisioning and a read-only verifier for a separate restricted runtime role, exact Core tables/functions, immutable history and direct API/default ACLs. Unexpected public views/definer routines fail for review; provider Data API exposure still requires separate validation. **19 new isolated PostgreSQL role/ACL tests passed in 6.12s**; temporary databases/roles were removed without changing development/test database grants. Independent static review found no blocking defect. Ruff check/format (93 files), operator Bandit and diff/credential-marker checks passed. The existing 343-test application result below is unchanged and was not repeated for this host-only tooling; all 119 previously scanned image build inputs remain unchanged. See documentation/DATABASE_ACCESS.md for privileged-operation scope and remaining Supabase boundaries.

## Latest remediation — 3 November 2026

Both requested follow-ups are implemented and tested. **343 PostgreSQL/Redis tests passed in 131.02s** with deprecations treated as errors, and catalog/access/Core Chromium checks passed with the live account worker. Runtime/development pip-audit and the application Bandit scan are clean. Ruff and schema drift checks passed; the schema remains exactly 72 Core tables at migration `c72a03`.

The supported Alpine web and separate PostgreSQL-tools images each have **zero Trivy 0.76.1 vulnerabilities across all severities**, with inventories retained and no findings suppressed. This removes the affected Debian package set; it does not invent upstream fixes. Final local image IDs: web `sha256:b7116147ccd8a6bc04185ebe4d6032a2186ca63501fcf0c42af38c460aa86f64`, tools `sha256:f8dd4035db79d2147439c8753d84a33c6ac75fcf4c2c4ebef8a4a4f592d38f56`. Native crypto/content checks, source permissions, PostgreSQL/Redis and Gunicorn readiness passed in the final web image. Fresh migrations and populated database backup/restore passed using the separate PostgreSQL 17.11 tools.

Public password-reset/email-verification requests now enqueue encrypted global intent before any user eligibility lookup or mail I/O. The worker creates codes in memory, stores their digests, commits and releases locks before transport. Key derivation/versioning, expiry, tampering, supersession, claim recovery and database job-scope constraints are covered. A supervised outbox worker is required for automatic account delivery; a bounded manual drain supports the demo. Authenticated invitations retain direct delivery. Shared database contention remains possible, so this is not a formal constant-time guarantee.

See [the security review](documentation/SECURITY_REVIEW.md) for dated scan evidence, reproduction and remaining deployment limits. This section supersedes the historical image/advisory/test records below. Public hosting and live provider integrations remain unprovisioned; local validation is not security certification.

## Historical adversarial review before remediation — 3 November 2026

The completed Core release was tested beyond its original happy-path/regression suite. **307 tests passed in 140.97s**, with deprecations treated as errors, including 119 additional adversarial cases. Catalog, access and Core Chromium smoke checks passed. Runtime 43 and development 76 locked distributions have no known pip-audit advisories; Bandit's application scan has zero findings. Combined line/branch coverage is 80.3% (83.0% statements, 69.6% branches), not proof of complete security coverage.

Confirmed permission, malformed-input, stale-parent, evidence-disclosure, provider-redirect, worker-payload, slow-I/O lock, overlapping-recovery and stale-notice defects were fixed with regressions. Unknown APP_ENV fails startup. Non-root runtime code is read-only; unneeded pip/ensurepip were removed. CI now audits both locks and the application and verifies runtime source permissions. No schema change or new model was required.

The final image has zero Python/CRITICAL Trivy matches in the HIGH/CRITICAL scan, but **48 HIGH Debian package records across nine distinct CVEs remain without an available vendor fix**. No findings were suppressed. Synchronous account-mail timing and untested live-provider/deployment limits remain documented. See documentation/SECURITY_REVIEW.md for exact fixes, evidence, reproduction commands, remaining advisories and final image digest. This section supersedes earlier validation counts/image hashes below; it is not a production security certification.


Updated 3 November 2026 (Asia/Karachi). The selected final release is the **72-model Core application**, not the original 100-model plan. The 28 Expanded models are excluded. The Core schema, connected local PostgreSQL/Redis environment, operational workflows and deployment artifacts are implemented and validated locally. **No public production deployment has been provisioned or verified.**

## Current Core implementation

- Exactly 72 related ORM tables, matching the Core table set in the original logical schema, with reviewed Alembic migrations through `c72a03`; Alembic's infrastructure table is not counted.
- Company/owner bootstrap for real empty installations; explicit 23-action permission catalogue, role/membership management, internal and partner invitations, recovery/verification and revocable shared sessions. Partner accounts require live portal grants and recipient scope; they cannot access internal catalog, evidence or genealogy.
- Encrypted TOTP enrollment, per-login verification, step replay protection, digest-only one-time recovery codes, recent independent approval/release controls and safe removal/revocation. Company-scoped audited operations and immutable audit history.
- Finite validated catalog/master forms for partners, roles/contacts/addresses, facilities/locations, categories, supplier SKUs and lot identities. Referenced identities freeze, linked records archive, and positive stock prevents unsafe lot/facility archival.
- Purchase orders, receipts, production inputs/outputs, transfers, sales orders, shipment lines/events, an atomic stock journal/balance projection, stable company-first/lot locking, Decimal precision, payload-bound idempotency, order fulfillment caps, holds and journal reconciliation. Receipt/transfer reversal preserves original history.
- Published inspection criteria/completed observations, nonconformances, lot holds with independent reviews, and accepted private evidence attachment. Database guards protect posted business documents/lines, quality snapshots and immutable journal/history rows.
- Upstream/downstream bounded trace snapshots, graph/table evidence, separate SKU totals and exposure deduplication. Complete current downstream scope, recent MFA and independent approval create holds atomically. Reopening preserves holds and requires fresh submission/approval; a later snapshot cannot silently expand approved scope.
- Investigation sources/tasks/comments/evidence, independent task verification, recovery/disposition with durable evidence references/payload checks and quantity caps, and reviewed closure conditions.
- Private bounded PDF/PNG/JPEG storage, integrity checks, fail-closed scanner integration, validated item CSV dry-run/atomic import, requester-restricted expiring exports, notifications/preferences, recipient notices, independent approval, durable outbox, execution-time authorization and safe retry/ambiguous reconciliation. Local delivery is visibly `local_written`.
- Non-root pinned-base Docker image, Gunicorn configuration, Render blueprint, fail-closed production configuration, CI workflow and private SHA-verified database backup/restore tooling. Requirements are hash locked, including cryptography 50.0.2 and an explicit runtime HTTP client.

## Executed current-instance verification

| Check | Observed result |
| --- | --- |
| `bash scripts/setup.sh`, repeated on final source | Passed; preserved private local credentials/MFA key and existing development business data, synced 73 packages, restarted/reused PostgreSQL 17 and Redis 7.4, migrated safely. |
| `.venv/bin/python -m pytest -q --tb=short` | **188 passed in 75.43s (0:01:15)**, no skips in the final run. Includes the original 60 regressions and new Core/security/operational/production-configuration tests. |
| Ruff check and format check | Passed, 82 Python files. |
| `.venv/bin/flask --app wsgi:app db check` | No new upgrade operations detected; current head `c72a02`. |
| Fresh isolated PostgreSQL database | All migrations from empty passed; 72 Core tables plus Alembic; verification database removed. |
| C10 public-service fixture and repeat seed | 150 affected lamp outputs, 110 dispatched, 40 lamps in stock; 50 unused switches reported separately; unrelated L3/S3 excluded. Repeat preserved posted stock and identities. |
| Original catalog Chromium smoke | Passed sign-in, narrow navigation, catalog/item CRUD, refresh, concurrent authenticated requests and signout; no JavaScript errors. |
| Access Chromium smoke | Passed role creation, invitation/limited member, recovery and session revocation. Verification request passed; consumption was not repeated because the existing demo owner was already verified. Synthetic access history retained. |
| New Core Chromium smoke | Passed narrow master CRUD, operations/quality navigation, C10 graph/totals, CSV preview/commit, actual private export download, quarantine/no download, notifications and signout; no JavaScript errors. Synthetic import/export history retained. |
| Final runtime image | `sha256:d980b615de5792b639626f3e4f3dc4a9199e8b22f048ccb974d9e1c08204472f`; built with verified runtime hashes. UID 10001, no copied .env/password, cryptography 50.0.2, 72 models; real Gunicorn inside the image reached ready against connected PostgreSQL/Redis. |
| Dependency consistency/audit | `pip check`: no broken requirements. Final `pip-audit --disable-pip --no-deps -r requirements.txt`: no known vulnerabilities found at execution time. Not certification. |
| Populated database backup/restore | Private custom archive+SHA manifest restored into a new random database, migration `c72a02`, 72 Core tables, 11 journal lines, 3 trace results, stock reconciliation passed; restore verification 0.953801s for this tiny fixture; temporary database removed. This is not a measured business RTO. |
| Original reference manifest | `sha256sum -c MANIFEST.sha256` from documentation passed; original specification/schema/rubric references retained. |
| Reusable environment configuration | Updated `install_script` and `start_skill` saved successfully to the draft. Saving did not publish a snapshot or deploy an app. |

Earlier integration runs correctly exposed problems: colliding composite-FK names, stale role catalogue/partner bindings, self-step-down auditing after deactivation, tests trying to mutate immutable traces, inaccessible duplicate file-control IDs, a runtime-only image missing its explicit HTTP dependency, and advisories against the initial MFA encryption-library selection. The relevant sources/locks/tests were corrected, the fixed encryption release audited, and the final checks above passed. Do not reuse earlier failing logs as current readiness evidence.

## Remaining external work and limits

1. No Render/Supabase/Redis/mail/scanner provider accounts or credentials are connected. The database created and tested here is **private local development PostgreSQL**, not a public Supabase database. Follow documentation/DEPLOYMENT.md to create resources and securely supply real values. Never send passwords/API keys in chat.
2. Production settings validation is tested, but live provider TLS/certificates, HTTPS ingress/cookies, least-privilege runtime/migration roles, private bucket persistence, malware scanning and real authorized email have not been exercised. Missing scanner leaves uploaded files quarantined. No real recall communication was sent.
3. Free plans can sleep/pause and may not provide durable workers, backups or an uptime commitment. A supervised outbox runner, monitoring/operator, retention policy and external backup/key recovery remain deployment responsibilities. Manual bounded local drains are available for the university demo.
4. Database restore passed for the synthetic populated fixture. External evidence-object restoration, separate MFA-key recovery, full end-to-end disaster recovery, target workload performance and a business SLA remain unverified. No production-readiness/security certification claim is made.
5. Core CSV import supports items; exports expose documented scoped kinds. Production/shipment history cannot be arbitrarily rewritten; receipt/transfer corrections use compensating events. The 28 Expanded workflows are excluded. The instructor's interpretation of CRUD for protected/security/history records still needs confirmation.
6. Source publication is recorded separately in Git history and the accompanying push result. GitHub Actions execution, public application publication and fresh-task snapshot restoration have not been verified here. Review/save environment settings and publish the environment snapshot to retain the prepared workspace.

README.md and documentation/CORE_GUIDE.md describe the runnable workflow. Continue from this implementation, not from the historical documentation-only state below.

---

## Historical pre-Core implementation records

# RecallTrace implementation status

Updated 1 November 2026 (Asia/Karachi). M1 and the first M2 access slice are implemented in the existing published checkout. The original specification and its 62 planned acceptance scenarios remain design references, not evidence that the full product works.

## Implemented — M1

- Python 3.13 Flask factory, auth/catalog blueprints, Jinja inheritance/macros and pinned locally served Bootstrap.
- Authenticated company selection and complete item, variant and base-unit list/detail/create/edit/delete UI, with archive behavior for referenced items/units.
- Server validation, same-company parent choices and composite database FKs, active membership/action permissions, read-only role, partner denial, CSRF, escaped output, flash feedback and 303 Post-Redirect-Get.
- Argon2id login, Redis-backed rotated server sessions, digest-only revocable auth registry, idle/absolute expiry and shared Redis rate counters. Live membership/role/session changes are checked on requests.
- Versioned catalog edits and database uniqueness for repeated create submissions; referenced unit semantic changes are rejected.
- Idempotent fictional seed command, private generated local configuration, Docker Compose services, hashed runtime/development locks and tested setup/start commands in README.md.

## M1 baseline schema inventory (31 October 2026)

Migration: `migrations/versions/f8f8a10682e5_m1_identity_sessions_and_company_catalog.py`.

11 implemented ORM tables: organizations, users, memberships, roles, permissions, role_permissions, membership_roles, auth_sessions, items, item_variants, units_of_measure. Alembic's version table is additional infrastructure and is not counted.

The full target remains 72 Core + 28 Expanded. The rubric requires at least 40 meaningful related tables; M1 does not meet that final submission minimum. `memberships.partner_id` is a deferred M2 relation with internal access denied whenever populated; partner records/screens do not yet exist.

## M1 verification evidence (historical)

Environment: existing `/workspace/Recall-Trace` checkout, initially no commits (unborn `work` branch). Python 3.13.5; Flask 3.1.3; SQLAlchemy 2.0.55; PostgreSQL 17.11; Redis 7.4.12. No commit SHA exists for this uncommitted implementation.

| Executed command/check | Observed result |
| --- | --- |
| Hashed lock resolution and installation with `uv pip compile --generate-hashes` / `uv pip sync` | Installed and exercised compatible runtime/development dependencies. |
| `bash scripts/setup.sh` | Passed after adapting for missing host ensurepip; preserves `.env`, restarts/reuses healthy services and reapplies migration safely. Fresh config creation and second-run preservation separately verified in a temporary directory, mode 0600. |
| `.venv/bin/flask --app wsgi:app db upgrade` | Clean PostgreSQL application migration passed; test database separately migrated from empty. |
| `.venv/bin/flask --app wsgi:app db check` | No new upgrade operations detected. |
| `.venv/bin/python -m pytest -q` | **36 passed in 11.94s**, no skips or warnings in the final run. |
| `.venv/bin/ruff check app tests scripts migrations wsgi.py` | Passed. |
| `.venv/bin/ruff format --check app tests scripts migrations wsgi.py` | Passed (22 files). |
| `.venv/bin/python -m pip check` | No broken requirements found. |
| `.venv/bin/pip-audit --disable-pip --no-deps -r requirements.txt` | No known runtime dependency vulnerabilities found at execution time; not a security certification. |
| `.venv/bin/gunicorn --workers 2 --bind 127.0.0.1:8000 wsgi:app` and `.venv/bin/python scripts/browser_smoke.py --password-file /tmp/recall-demo-password` | Real Chromium passed readiness, 390px viewport sign-in, all three catalog lists, item create/read/update/delete, refresh, eight concurrent authenticated GETs, and signout; no browser JavaScript errors. |

The 36 tests exercise positive CRUD for all three resources, invalid inputs, duplicate creates, stale edits/deletes, company read/write isolation, foreign parent rejection in forms and PostgreSQL, cross-company role assignment rejection, read-only action denial, live membership/partner/role revocation, reference archival, protected unit semantics, CSRF with controls enabled, session rotation/replay/revocation/expiry/auth-version checks, login limits shared between clients, local redirect handling, production refusal, repeatable seeds, and migration/ORM inventory agreement. Competing insert tests use two independent PostgreSQL transactions; stale ORM edits use separate sessions. These do not test stock locking or the later recall workflows.

Early runs failed and were corrected: the first generated migration duplicated unique-constraint names; initial login forms rejected reserved `.test` addresses; an initial pytest invocation lacked the project import path; a test fixture incorrectly reused application-context state between requests; and the first local-config helper used an unsupported Path.open argument. Corrected implementations and subsequent checks passed. WTForms tuple-choice deprecations were replaced with SelectChoice before the final suite run.

Original documentation integrity was rechecked with `sha256sum -c MANIFEST.sha256` from `documentation/`: all entries passed. The specification files and rubric were preserved.

Reusable environment `install_script` and `start_skill` were saved successfully to the configuration draft. They reference the tested setup and service startup commands and preserve the existing checkout. Saving did not publish a new environment snapshot; review/save in environment settings and publish when desired. Current services and application were validated in this instance only.

## Implemented — M2 access slice, 1 November 2026

- Owner bootstrap CLI for existing companies; explicit access.manage permission, protected owner role, and last-owner protection serialized on the company row.
- Company access screens for role create/read/edit, deletion of unused roles, archive of referenced roles, and membership role/status changes. Users cannot grant actions above their own current authority; affected sessions are revoked on access changes.
- Internal company invitations with issuer and role composite FKs, digest-only 48-hour codes, revocation, and single-use acceptance. Acceptance rechecks issuer/role/company eligibility. Existing accounts require their own authenticated session; new accounts set a password. Accepted invitations are retained.
- Email verification and password recovery with shared rate limits, CSRF, generic request responses, digest-only expiring codes, and atomic consumption. Reset increments auth_version and revokes all sessions. Login rechecks the verified password/version under a user lock, preventing an old-password login racing a reset.
- Own-session listing and revocation UI; cross-user registry access denied. Tokens/digests are not exposed in rendered session metadata.
- Opt-in private local account mailbox under instance/, mode 0600 per message; no external mail sent. Account codes are pasted into POST forms and never put into URLs.

Current inventory: **14 ORM tables**, adding invitations, password_reset_tokens and email_verification_tokens to M1's 11. Additive migration: `b048a3685ae0`, following `f8f8a10682e5`. No schema-count claim is made for unimplemented features, and the final rubric minimum of 40 models is still unmet.

## M2 execution evidence

Current source remains uncommitted on the existing unborn work branch. PostgreSQL/Redis services were restarted from the published environment; prior implementation files were preserved. No environment was published and no saved configuration was reapplied or rewritten in this task.

| Check | Observed result |
| --- | --- |
| `.venv/bin/flask --app wsgi:app db upgrade` | Applied the additive access migration to the existing development database. |
| `.venv/bin/python -m pytest -q` | **60 passed in 15.94s**, no skips or warnings. Includes all 36 M1 regression cases. |
| `.venv/bin/flask --app wsgi:app db check` | No new upgrade operations detected. |
| Fresh temporary PostgreSQL databases, Alembic upgrade/inspection | Clean install passed with all 14 models; M1-to-M2 upgrade preserved all four seeded users and showed no metadata drift. Temporary verification databases were removed afterward. |
| `.venv/bin/ruff check app tests scripts migrations wsgi.py` and matching `ruff format --check` | Passed. |
| `.venv/bin/python -m pip check` | No broken requirements; dependency locks unchanged. |
| `.venv/bin/python scripts/access_browser_smoke.py --password-file instance/owner-password.txt` against two Gunicorn workers | Real Chromium at 390px passed role creation, invitation acceptance, read-only membership navigation, password reset, session revocation and email verification; no browser JavaScript errors. Synthetic access records retained. |

The final browser smoke was repeated successfully after reloading the latest application. It explicitly reported that verification consumption was not rerun because the owner had already been verified by the first run. The original documentation SHA-256 manifest also passed unchanged.

New tests cover token expiry/replay/supersession and no secret echo, account/request CSRF, rate limits, reset revocation, separate-transaction competing reset consumption, old-password login/reset race, invitation company/role binding and issuer revocation, existing-account takeover rejection, protected role changes, stale roles, role delete/archive lifecycle, last-owner denial and simultaneous two-owner step-down, member session revocation, owner bootstrap repeatability, and own-session isolation.

An initial version of the new login/reset race test attempted to monkeypatch an immutable argon2 object method and failed (59 other tests passed). The test instrumentation was corrected to replace the module's hasher interface; the complete final run passed. No runtime failure remains in the executed checks.

## Remaining scope and limits

- Complete M2: privileged MFA and secure recovery, audit events, partner data, facilities/warehouses/locations, lot identity and broader account administration. This access slice is not all of M2.
- Email verification is recorded and invitation possession verifies the invited address; it is not yet a universal login prerequisite. The initial password blocklist remains minimal.
- The local mailbox is development delivery only. External mail, durable delivery intent/retry, production TLS/cookie validation and operational deployment remain unconfigured/unverified. APP_ENV=production deliberately refuses startup.
- M3–M7 remain: stock/production, quality/holds, tracing/recall investigation, durable notices/recovery, evidence, complete Core then Expanded workflows, operational/performance/backup validation.
- No full C10 fixture, full browser acceptance suite, workload benchmark, backup/restore exercise, production readiness or final rubric score is claimed.
- Test database recalltrace_test and Redis databases 2/3 remain isolated from development data. Secrets and local mail stay ignored and private.
- Instructor clarification about protected-history CRUD remains pending.

## Next task

Continue M2 with privileged MFA/audit controls and partner/facility/lot master data. Preserve the company constraints, last-owner lock protocol, session revocation, single-use token behavior and protected reference lifecycles. Update this record only from observed implementation and checks.
