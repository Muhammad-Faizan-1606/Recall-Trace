# MCM base project compared with the RecallTrace Factory Suite

Status: analysis, 8 December 2026; G1–G12 implemented the same day (section 5); G13–G14 added on 20 December 2026 (section 6). Source: the owner-supplied `MCM.zip`, a copy of the Falconic Tech MCM repository (Nuxt 4 / Vue 3 / Nitro / PostgreSQL, README dated 3 September 2026, `MCM_MVP_Plan.md` v1.0). The archive was read only. None of its code was run or copied into this repository.

MCM is the project base the Factory Suite is meant to improve on. This note records what MCM does, what RecallTrace already does better, and which MCM planner features RecallTrace still lacks.

## 1. What MCM is

MCM is a weekly capacity planner for denim and woven sewing lines. Its planning model:

- **Lines.** Each line has a resource group (Basic, Semi Fashion, Fashion, Jacket), operators, an efficiency per resource group and optional dedicated customers.
- **Orders.** WO, customer, style, resource group, balance, ex-factory date and a SAM. The SAM falls back to a fixed value per resource group.
- **Week buckets.** Capacity per bucket is `operators × 480 min × 6 days × efficiency`.
- **Scheduler.** It plans each order backward from ex-factory minus a 7-day lag, onto the line with the most free capacity. Overflow goes first to other lines in the same resource group, then later weeks ("plotted after agreed lag"), and finally an unallocated list.

Around that model it has screens for:
- Board, load list, production progress and a buyer schedule.
- WFM milestones, action items, attendance and overtime, changeover and an optimizer.
- Performance trends, users and an onboarding wizard.

Its 16 tables include `plans`, `plan_items`, `attendance_overrides`, `progress_entries`, `issues`, `wfm_events`, `buyer_schedule`, `changeover_events` and `daily_metric_snapshots`.

## 2. Where RecallTrace is already ahead

| Area | MCM | RecallTrace Factory Suite |
|---|---|---|
| Process scope | Sewing only, in week buckets | Knitting, dyeing, finishing, relaxation, cutting, embellishment, sewing, washing and packing, booked day by day on real work centres. Inter-site transit and fabric relaxation are hard constraints. |
| SAM | One number per order, defaulting by resource group | Versioned operation bulletins. The SAM is frozen per revision, so a planned order keeps the SAM it was planned with. GSD-shaped CSV import. |
| Capacity | `operators × 480 × 6 × eff` | Per-machine rates by machine class (RPM × feeders, vessel kg, m/min and others), shift patterns, holidays and shutdowns per site. Maintenance removes machines from capacity. |
| Explainability | Score not shown | Every planning number expands to its formula and inputs. |
| Line balancing | None | Stations, pitch time, bottleneck, balance efficiency, versioned publish and revise. |
| Shop floor | Weekly actual quantity per strip | Hourly output, rejects and downtime with reasons. Knit rolls, dye batches, cut bundles with QR tickets, and achieved efficiency per shift. |
| Maintenance, quality, trace | None | Preventive plans, breakdown tickets, MTBF/MTTR, DHU checks, and a yarn-to-carton trace connected to recall. |
| Company isolation | `WHERE factory_id = $n` written by hand in each route. The README lists "complete factory-level data scoping across every read API route" as pending. | Composite same-company foreign keys, central scoped lookups, row-level security grants. A cross-company sweep (314 POSTs) found no leak. |
| Concurrency | Last write wins, with no version check | Row locks and version checks on every update. |
| Sessions | JWT kept in `localStorage`; database TLS uses `rejectUnauthorized: false` | Server-side rotating sessions in a `__Host-` cookie, global CSRF, MFA and TLS-verified connections. |
| Data | Several screens fall back to mock data when the API fails | No mock fallbacks; every screen reads the database. |

## 3. MCM features RecallTrace does not have yet

These are planner-facing features from MCM and its MVP plan that RecallTrace lacks. A Notes column records where MCM's own version falls short, so ours can do better.

| # | Feature (MCM user story) | MCM behaviour | Notes |
|---|---|---|---|
| G1 | **Attendance and overtime per line per week** (US-08) | Absent operators and overtime minutes per line × week change the bucket capacity live. | RecallTrace has site holidays and overtime days, but no per-line headcount shortfall. The data sits in Pinia state and is only partly persisted. |
| G2 | **Frozen weeks / execution lock** | A frozen bucket blocks drag, auto-placement and attendance edits. | RecallTrace keeps released orders' bookings, but has no "freeze this week" control. |
| G3 | **Critical-path milestones (WFM)** | Seven milestones (CA, Fabric, FID, Pocket, PP sample, Bulk wash, Accessories) are dated backward from induction with editable lags and a load list per owner. | MCM marks a milestone overdue from the date alone and records no completion. Ours should record who completed it and when, and raise an alert when one is missed. |
| G4 | **Buyer shipment schedule and share link** (US-06) | A per-customer on-track/at-risk table with CSV and print export, plus a 30-day read-only link that an admin can revoke. | The share link is still on MCM's planned list (`POST /buyer/share` is not implemented). Ours needs a hashed token scoped to one client, revocation and an audit trail. |
| G5 | **Plan baseline and schedule adherence** (US-05) | "Lock week" stores planned quantities. Adherence = strips with actual ≥ 90% of plan ÷ strips with actuals. | RecallTrace has actual output, but no committed baseline to compare it with. |
| G6 | **Delay-risk indicator** | `(days left − buffer) − remaining ÷ daily rate` gives Critical, Warning, Caution or On track. | RecallTrace flags orders forecast past ex-factory from the plan, not from the achieved rate. |
| G7 | **Order CSV import with preview** (US-03) | Column mapping, row errors, skip or update duplicates. | MCM's import endpoint is planned but not built. |
| G8 | **Order amendments** | Quantity changes logged with a reason. | RecallTrace audits edits, but has no "revise quantity with reason" history on the order. |
| G9 | **Changeover-aware sequencing** | A matrix of changeover minutes; alerts and alternative-line suggestions when a drop causes a big changeover. | MCM's matrix uses dye shades (LIGHT/DARK) under the label "RG", which conflicts with its own spec's machine/jig/folder/gauge hierarchy. Ours should derive changeovers from bulletin machine types. |
| G10 | **Scenario optimizer** | Runs combinations of relaxed rules (ignore resource group, customer, repeat line, allow forward) and ranks the results. | RecallTrace has a single what-if per order. |
| G11 | **Onboarding wizard** (US-07) | Five steps: factory → lines → orders → first plan → review. | — |
| G12 | **Trend charts and export** | OTD, utilisation, changeovers and defect rate over 90 days with CSV export. | RecallTrace's dashboard has per-site daily trends, but no OTD or adherence trend, and no export. |

Out of scope for both: Stripe billing, MRP/BOM (MCM Phase 2), email digests (RecallTrace keeps outbound mail visibly unconfigured).

## 5. Implementation in RecallTrace (8 December 2026)

The owner chose all four groups. Each gap is built as a Flask/Jinja screen with server-side rules, a migration and tests. Nothing from MCM was copied; the behaviour was re-derived and, where MCM was weak, changed as noted.

| Gap | Where | How it differs from MCM |
|---|---|---|
| G1 Attendance and overtime | `services/attendance.py`, **Attendance & OT** screen, table `line_attendance` | Sewing capacity × present ÷ stations × (hours + overtime) ÷ hours, per line and week. Saving re-plans every open order. Absence cannot exceed the line's stations. |
| G2 Frozen weeks | same screen and board button, table `frozen_weeks` | A frozen week takes no new work, and an order with work in it keeps its whole plan (edits, imports and the optimizer leave it alone) until the week is unfrozen. |
| G3 Critical path | `services/milestones.py`, **Critical path** screen, tables `milestone_templates`, `order_milestones` | Due dates count back from plan start, sewing start or ex-factory and move with the plan; completions record who and when; a `milestone_overdue` alert is raised (critical when 7+ days late or sewing starts within a week). Standard knitwear set: lab dip, yarn, fit, PP sample, trims, final inspection. |
| G4 Buyer schedule and share link | `services/buyer.py`, **Buyer schedules** screen, public `/shared/schedule?t=…`, table `buyer_share_links` | Only the SHA-256 of a 256-bit token is stored; the link is shown once, scoped to one client, expires within 30 days, can be revoked, counts views, is rate-limited and sends `no-store`, `no-referrer` and `noindex`. The token sits in the query string so access logs (path only) never hold it. |
| G5 Baseline and adherence | `services/adherence.py`, **Plan vs actual** screen, append-only `plan_baselines`, `baseline_lines` | A lock stores each line's planned pieces for the week; re-planning never changes it (database trigger). A line meets plan at ≥ 90%; adherence counts only lines with output. |
| G6 Delay risk | **Delay risk** screen and order page | With output: remaining ÷ last-5-working-day rate against days to ex-factory minus a 2-day buffer. Before output: planned finish against ex-factory. Every level shows its arithmetic. |
| G7 CSV import | `services/order_import.py`, **Import orders** | Up to 500 rows, preview first, same validation as the order form, duplicates in the file refused, frozen orders skipped, one transaction and one re-plan. |
| G8 Amendments | append-only `order_amendments`, order page | Changing quantity or ex-factory on a planned order needs a reason; imports record "CSV import". |
| G9 Changeovers | `services/changeover.py`, **Changeovers** screen | Derived from bulletin machine classes (major = new machine classes, minor = other style, flow = colour only), not dye shade. Reported with alternative lines; used as a tie-break, not deducted from capacity. |
| G10 Optimizer | `services/optimizer.py`, **Optimizer** screen | All fifteen combinations of four levers simulated on a copy of the plan and ranked against the current plan; applying checks a fingerprint so a changed plan is not overwritten. |
| G11 Getting started | `services/onboarding.py` | Ten steps ticked from existing records, not checkboxes. |
| G12 Trends | `services/trends.py`, **Trends** screen and CSV | Twelve weeks of on-time delivery, adherence, sewing efficiency, end-line DHU and changeovers from recorded data; CSV cells are guarded against formula injection. |

## 6. Re-check against the GitHub copy (20 December 2026)

The owner downloaded the current GitHub copy of falconictech/MCM (`MCM-master.zip`). Apart from Windows line endings it is identical to the 8 December archive: 151 files, and `diff -rq --strip-trailing-cr` reports nothing. A second pass over MCM's pages and its scheduler found two more gaps.

| Gap | MCM feature | RecallTrace implementation |
| --- | --- | --- |
| G13 | Command palette (Ctrl/⌘+K) to jump to pages and run actions. | `app/static/app.js`: a `<dialog>` palette listing the menu pages this member can see, plus "search records" and "switch theme". It is an ARIA combobox and listbox, built without inline markup or styles. There is also a compass button in the top bar. |
| G14 | Planner rules: `lagDays` and per-line `customers`. | `services/planning_rules.py`, the **Planning rules** screen, and the `planning_rules` and `line_clients` tables (migration `f12a01`). The dispatch buffer (0–30 days) feeds Delay risk. With client lines on, the scheduler keeps a client's orders to lines kept for that client or for nobody. Saving re-plans every open order and makes older optimizer scenarios stale. |

Checked and not adopted:

- **Follow repeat** forces an order onto its previous line even when that makes it late. Our changeover tie-break already prefers a line that sewed the same style.
- **Follow family** and **utilisation first** are stored by MCM but not read by its scheduler.
- **Order cancel** and an **actions list** already exist here as order transitions and factory alerts (acknowledge and resolve).
- **Line efficiency** and **changeover threshold** already exist as work-centre target efficiency and machine-set changeover classes.

