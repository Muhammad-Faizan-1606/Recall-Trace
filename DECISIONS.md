# RecallTrace decision log

## Selected product

RecallTrace is the selected course project. ProcureFlow, Meridian and DataSteward were explored but are not the selected implementation.

## Product identity

Preserve recorded batch genealogy, evidence paths and coordinated approved recall actions as the main workflow. General inventory functions support that workflow.

## Stack and baseline

Keep the graded backend in Flask, Jinja and SQLAlchemy with PostgreSQL. The detailed stack and baseline version families are documented. Exact patch compatibility remains a bootstrap verification task. Dependency and environment plan files are not finalized runnable setup files.

## Scope

The full logical design targets 100 related ORM models. Core has 72; Expanded adds 28. Every included model requires a meaningful feature and lifecycle. The original rubric's hard minimum is 40; counts alone do not establish working CRUD or a high grade.

## Integrity

Protected history uses controlled corrections/reversals. Trace scope is conservative unless recorded allocations justify precision. Stale or partial traces do not authorize responses. Company/partner isolation and stock correctness take priority in every release.

## Still to confirm

Exact submission date, weekly availability, named module owners, any hosting budget, and the instructor's protected-record CRUD interpretation. None of these has an invented answer in the supplied files. Continue independent local foundation work while they are pending.

## Later entries

Append material implementation decisions, their reason, affected requirements and verification evidence. Preserve earlier decisions rather than rewriting history to match the current code.

## 31 October 2026 — M1 implementation

- Imported the supplied handoff into the existing `/workspace/Recall-Trace` checkout. Started from an unborn `work` branch with no application or commits; no worktree or remote changes were needed.
- Kept Python 3.13/Flask 3.1/SQLAlchemy 2.0/PostgreSQL 17 as specified. Resolved artifact-hashed runtime/development locks and tested Python 3.13.5, PostgreSQL 17.11 and Redis 7.4.12. Used available `uv` because the host Python lacks ensurepip; setup retains a conventional venv/pip fallback for machines with it installed.
- M1 implements 11 logical model tables, with same-company composite foreign keys and meaningful catalog/access behavior. Deferred `memberships.partner_id`'s FK until M2 introduces partners; every non-null partner restriction denies internal catalog access. No unimplemented table is counted.
- Added explicit `catalog.read` alongside documented `catalog.manage`, so auditor read rights are an actual grant rather than an admin bypass. Seeded catalog editors, not privileged owners; full role administration and owner/MFA workflows remain M2.
- Catalog paths use `/companies/<uuid>/catalog/...` and login uses `/login`; routes are explicitly registered for items, units and variants. This is a naming refinement of the documented route inventory, with UUID converters and the same HTTP/authorization semantics.
- Natural company code/SKU uniqueness prevents duplicate creates. Row locks plus version checks reject stale edits. Do not extrapolate this into stock-posting idempotency or stock concurrency guarantees. Unit dimension/precision become immutable once referenced by a variant; archival preserves existing relationships.
- Implemented Redis sessions/rate counters and a digest-only PostgreSQL auth session registry now. Session touch uses an atomic update to avoid concurrent browser requests conflicting on the registry ORM version. Production deliberately refuses startup until the remaining security/deployment controls are implemented.
- Reserved `.test` identities require syntax validation with email-validator's test environment mode. This is a development-only application; it does not send email or assert verification of those addresses.
- Local Bootstrap 5.3.8 is served without a CDN and includes its license. CSS SHA-256: `d85327d99c7a3ee1f9b5d0500d1370acea3ad2db39c163c2f51f232baedbdede`.
- Verification: PostgreSQL/Redis suite, separate-transaction tests, migration drift check, real Chromium/two-worker HTTP smoke, lint/format, dependency consistency and runtime dependency audit. Actual results and early corrected failures are recorded in STATUS.md. Instructor clarification about protected-history CRUD remains unanswered.


## 1 November 2026 — M2 access slice

- Continued the existing M1 implementation after publication. No environment publication or configuration-draft rewrite was performed.
- Added three implemented Core tables: invitations, password_reset_tokens and email_verification_tokens. Invitation.role_id and revoked_at extend the logical design to bind a grant at issue time and preserve revocation. Partner invitations are deferred; this migration has no dependency on the absent partners table.
- Added the explicit access.manage permission and a local, password-prompted create-owner bootstrap. Subsequent access changes are authorized web operations, with no is_admin bypass. UI membership editing assigns one role at a time. Protected owner role definitions cannot be edited/deleted, and the final active owner is preserved under a company-row lock.
- Role and membership changes invalidate affected users' sessions rather than carry privileged sessions across a grant change. Authentication checks the verified password hash/auth_version under the same user-row lock used for recovery; stale passwords cannot win a reset/login race.
- Account codes are entered in POST bodies, never URLs. Only digests are stored in PostgreSQL. Development messages are written opt-in under the private instance directory, with 0600 files; this is synchronous local delivery without external SMTP or outbox guarantees. Production remains disabled.
- Accepted invitations establish verified email possession. Existing M1 users can verify separately; universal verification enforcement and privileged MFA remain follow-up controls, not completed claims.
- Kept original specification files intact. Current schema/route refinements and evidence are recorded here, README.md and STATUS.md. Full M2/master data, Core scope and rubric minimum remain incomplete.

## 3 November 2026 — Final Core scope and deployment boundary

The user selected exactly 72 Core models as the final release, excluded the original 28 Expanded models, and specified a university project with no hosting budget and business-quality behavior. The active instructions/plan/handoff now reflect this choice; original specifications and rubric are retained as references. The executable table inventory is checked against the exact Core set.

Core operational writers share a company-row transaction guard before current authorization and per-record/lot reads. This intentionally favors understandable stock/hold/trace/access serialization over maximum per-company throughput. Membership identity-map refresh prevents cached partner/status flags from bypassing a concurrently committed revocation. Posted business documents/lines, journal, audit, quality snapshots and trace snapshots receive database guards in addition to service checks. Receipt/transfer correction uses a compensating journal event; arbitrary retroactive production/dispatch rewrites are unavailable.

Recall approval requires a current, complete downstream trace and an independent recently MFA-verified reviewer. Approved cases cannot compute replacement operational scope; reopening preserves holds and requires retracing/submission/independent reapproval. Approval time also bounds the accepted snapshot. Recovery references provide repeat-payload checking, and acknowledgement remains distinct from verified physical resolution.

The Core delivery runner claims committed PostgreSQL outbox records directly. A Celery broker/always-on worker is not required for a local demonstration; free hosting must not silently depend on a paid background-worker feature. The runner supports bounded manual drains and separately supervised watch mode. Inactive companies fail queued work safely; ambiguous external attempts require independent evidence-backed reconciliation. Real mail/storage/scanner adapters remain unconfigured until provider authorization can be tested. Local mailbox writes are marked local_written, never external delivery.

Trace visualization uses a bounded server-rendered SVG plus an accessible evidence table, preserving Flask/Jinja and the complete authorized server result without a CDN or additional browser dependency. Partial computations never authorize operational decisions; quantities remain separated by SKU/base unit.

The initial MFA dependency selection was rejected by the final vulnerability audit. The lock was updated to cryptography 50.0.2 with verified artifact hashes; the runtime audit then reported no known vulnerabilities. This is an observed dependency check, not security certification.

Render web, Supabase PostgreSQL/private storage, authenticated TLS Redis, Resend and a trusted scanner form the documented deployment path. No provider accounts, credentials, public database or site have been provisioned. Production configuration rejects insecure/missing connections, public storage, missing scanner/mail and relaxed cookies. Non-root image/local database verification is separate from live deployment validation. Free tiers do not establish an always-on business service, backup guarantee, legal retention policy or SLA. Database backup/restore verification excludes external evidence bytes and encryption-key recovery.

## 3 November 2026 — Adversarial review and security regressions

A local defensive review expanded validation to 307 cases, including malformed input, distributed authentication guessing, role/action boundaries, stale operational parents, private metadata, redirecting providers, corrupt worker payloads, external-I/O locking, overlapping physical recovery and unsendable notice withdrawal. Fixes preserve CSRF/MFA/tenant/transaction controls; no schema expansion was needed. Shared recovery evidence retains its original company/case/reference and resolves physical units once across overlapping scopes. Never-sent notices may be independently withdrawn with recent MFA; processing/ambiguous/sent attempts remain protected.

The final image removes unneeded installers and prevents UID 10001 from modifying source. Trivy still reports nine distinct HIGH Debian CVEs with no vendor fix; they are not suppressed or described as harmless. Source-level and dependency checks are not a full production clearance. See documentation/SECURITY_REVIEW.md for evidence and remaining limits.

## 3 November 2026 — Container and account-delivery remediation

The preceding Debian advisory record is historical. Replace the default web base with supported, digest-pinned official Python 3.13 Alpine and install the existing hash-locked native musllinux wheels. Keep PostgreSQL administrative clients in a separate digest-pinned official PostgreSQL 17 Alpine tools target. This avoids carrying unrelated OS/backup packages in the web runtime, preserves host-operated backup/restore, and needs no additional APK download destination. Package inventories remain intact; both final images returned zero Trivy findings at all severities without exclusions. Native crypto, content validation, real database/cache readiness and populated backup/restore were verified. Future advisories still require rebuilding and rescanning.

Public recovery/verification must not branch on account eligibility or provider latency. Persist the same encrypted request for every syntactically valid address; a separately supervised outbox worker checks current eligibility and sends after committing the challenge digest and releasing locks. Raw challenge codes exist only in worker memory/private delivery, never in the outbox. HKDF separates encryption and pseudonym keys from the existing MFA key; versions, authenticated payload binding, short queue TTL and per-recipient/purpose serialization govern rotation, supersession and consumption. Ambiguous/abandoned account attempts are not automatically resent; users submit fresh intent. Existing authenticated invitations remain direct delivery because they do not perform the public eligibility branch.

Reuse `job_outbox` to preserve the agreed 72 models. Migration `c72a03` permits a NULL company only for actor-free `account.challenge` system rows, enforced by a database CHECK and partial indexes; all other jobs require their company and scoped company UI/retry paths exclude global jobs. This is a deliberate bounded exception to company-owned job rows, not removal of tenant authorization. The downgrade refuses to erase existing system/security history. Tests and independent review support the change; shared database contention prevents a formal constant-time claim. The mail worker is now a required startup process for automatic recovery/verification, and its keys/settings must match the web process.

Final local validation: 343 tests with deprecations treated as errors, three browser workflows, clean runtime/development lock audits, application static analysis and both exact-source image scans. See documentation/SECURITY_REVIEW.md for hashes and evidence; provider deployment, always-on free hosting and external evidence/key disaster recovery remain separate operational work.

## 3 November 2026 — Dedicated production database access

The user requested hands-on production deployment and confirmed Render, Supabase and Resend accounts. Access is not connected; save secure API requirements and explicit external release gates rather than inventing provider resources or claiming deployment. Preserve zero budget, and inspect free eligibility before provisioning; continuous worker/scanner hosting and Redis remain unresolved.

Implement host-only database ACL provisioning and read-only verification in `operations/`, outside Docker COPY paths, to prepare the separate runtime/migration roles required by the deployment guide. Require explicit dedicated-database acknowledgement, exact current object ownership/inventory and atomic verification; never create/change passwords or alter business rows. Revoke direct API/public/column/default grants, prevent runtime DDL/escalation, and preserve immutable triggers. Three existing history workflows require `SELECT FOR UPDATE`; grant only `UPDATE(id)` on stock_transactions, trace_runs and case_comments and verify their unconditional enabled history guard, so actual mutation remains forbidden. Unexpected public views or definer functions require review; this is not tenant RLS or a substitute for disabling/reviewing Supabase Data API exposure and other schemas. Nineteen isolated PostgreSQL tests and independent review support the policy. Existing application data/grants and scanned web image inputs are unchanged.

## 4 November 2026 — Actual Supabase provisioning and provider policy

The user connected management API access. Reuse the existing empty dedicated Recall Trace Supabase project rather than creating another project or altering an unrelated Render app. Apply the reviewed 72-model migrations and new separate migration/runtime roles atomically through the authenticated management API. Do not reset the existing provider PostgreSQL password, copy fictional business data or create paid resources. A fresh live catalog verification passed 70 queries with zero findings; native runtime login/TLS is a separate unverified gate.

The provider installs `public.rls_auto_enable()` as a security-definer event-trigger function. Its event-trigger return type prevents ordinary RPC invocation. Preserve that provider object and recognize it only behind an explicit operator flag with exact raw/normalized source hashes, owner/language/search-path checks and the single canonical event-trigger attachment; arbitrary definer routines remain rejected. Automatic RLS on the 73 newly migrated backend objects was deliberately disabled because the current backend uses Flask authorization and exact object grants, with API/public defaults revoked. This is not a claim of tenant RLS or generic acceptance of provider-definer functions. Forty-one local regression cases and independent review cover the exception.

Keep storage credentials in secure bindings/provider settings; no existing service-role key was downloaded. The user has no always-on local/university host and Resend has no sending domain. Worker/scanner capacity, verified TCP/TLS Redis, sender authorization, storage persistence and full recovery/operational acceptance remain external prerequisites to production clearance.

Enable the dedicated project's database TLS enforcement and remove only the backend application schema `public` from the Data API's exposed schemas and extra search path, preserving the existing provider schemas. Read back both settings before recording them as applied. This hardens the remote database without treating management-API catalog verification as proof of native runtime TLS, external anonymous authorization or a public application deployment.

## 4 November 2026 — Real private-storage verification

Use the newly supplied secure storage binding directly at its allowed project hostname; do not download a privileged service-role key or persist its value. Create a private bucket with the same 10 MiB bound as the application and allow the server adapter's `application/octet-stream` content type. A PDF/JPEG/PNG-only bucket header allowlist would reject the existing adapter even when its validated bytes are legitimate; content validation and mandatory scanning remain application controls.

Verify the real adapter with one harmless disposable object, matching bytes/digest, rejected integrity mismatch, denied anonymous object routes and independent cleanup confirmation. Do not create accepted Document rows or substitute a clean scanner. These checks passed and the object was removed. Record the result as storage-provider connectivity/privacy/integrity only; deployed tenant behavior, scanner operation, evidence persistence through web replacement and full recovery still require their own acceptance checks.

## 4 November 2026 — Public frontend preview before production launch

The user explicitly requested deployment now to see the frontend and deferred the remaining infrastructure. Deploy a separate read-only preview with bundled fictional sample views rather than relaxing the production factory's requirements or exposing real data. Preserve the complete Flask/Jinja/PostgreSQL application; the default `wsgi:app` entry point and production blueprint remain unchanged. The preview uses its own explicit opt-in, trusted hostname, security headers and GET-only routes, with no login, production extensions, provider credentials or active data-changing controls.

Use a separate free Render web service and command override, one Gunicorn worker, and no automatic redeploy until reviewed. Existing unrelated services remain untouched. The preview demonstrates navigation, C10 trace scope and representative screens; it does not claim functional production delivery, scanning, persistence or recovery. Local verification passed 36 isolation/security cases plus actual desktop/mobile browser navigation. Continue the real deployment through the existing production launch gates when its external prerequisites are supplied.

Render's actual free-service request required billing information (HTTP 402), so preserve the zero-budget constraint and prepare GitHub Pages static publishing instead. Render's server deployment option remains available for later; no service or paid resource was created. Export the same fictional Jinja views with the repository URL prefix and approved public assets only. The exporter rejects symlinks, unsafe prefixes and nonempty output directories. Keep the original application source/configuration/database out of the artifact.

The connected GitHub integration cannot enable Pages (HTTP 403) even though the owner has repository administration. Use the supported one-time owner setting, Source → GitHub Actions; do not attempt to bypass the permission with the workflow token. The official configure-pages action requires a different appropriately privileged token for enablement, while normal deployment can use the workflow's narrowly scoped Pages/OIDC permissions after the owner enables it. The build artifact is prepared before this provider gate, so the owner can review a concrete tested result.

After the owner enabled the Pages source, rerun the authorized publishing workflow and verify success plus the provider's actual HTTPS URL. The frontend was published at https://muhammad-faizan-1606.github.io/Recall-Trace/ from tested source `fae81b8`. Keep it publicly read-only with fictional data, no login and no production credentials. Provider deployment and local browser proof do not substitute for an unexecuted public-browser check or completion of the separate production backend.

## 4 November 2026 — Upstash connection and scanner sizing

The user selected Upstash and confirmed an account without a database. Use the dashboard's explicit Free database route and only its native TCP/TLS connection credentials, avoiding an unnecessary account-wide management key. Configure both backend stores against database 0 with existing distinct prefixes, verified TLS and hostname checks. These are direct process settings, not HTTP-only proxy credentials; the public static preview does not use them. Preserve local/test Redis and never flush a remote store for connectivity checks. Native authentication, expiry/session round-trip and Lua verification remain pending the actual endpoint, credentials and supported network access.

Worker/scanner sizing is planning guidance, not a measured capacity claim. The sequential outbox worker is lightweight; ClamAV's official Docker guidance specifies 3 GiB minimum and 4 GiB preferred for the scanner alone because signature loading/reloading consumes memory. A modest 2-core, 6–8 GiB combined Linux host with operating-system headroom is a reasonable small-pilot target; no GPU is required. Continuous availability and private/authenticated scanner access matter alongside hardware.

## 4 November 2026 — Vercel university demonstration deployment

Deadline-driven decision by the owner: deploy the real Flask backend to Vercel (Hobby) for the course demonstration. The owner configured Resend, so mail remains strictly required. No free malware-scanner hosting exists, so the owner chose an explicit `SCANNER_MODE=unconfigured` opt-in. It is the only relaxation: production still refuses to start without it, refuses it when a scanner *is* configured, and keeps every upload quarantined because `scan_bytes` returns `unavailable`. A visible banner states this on every page. Download/acceptance of evidence therefore cannot be demonstrated live; it remains covered by the scanner-injected tests.

Deployments run from the manual `deploy-vercel.yml` GitHub Actions workflow, with values held as GitHub repository secrets and passed as per-deployment Vercel variables. Vercel Git auto-deployments are disabled so a build without those settings cannot replace production. The adapter derives the allowed host from Vercel's `VERCEL_PROJECT_PRODUCTION_URL`, adds `verify-full` plus the bundled public Supabase root certificate to a pasted pooler URL, and adds certificate/hostname verification to a pasted Upstash URL; explicitly weaker settings are preserved so validation rejects them.

The workflow's optional bootstrap job is the authorized operator runtime: it applies migrations, creates the company/owner/permissions and seeds the fictional C10 investigation (development mode on the runner only, so the fixture's development guard is unchanged). `outbox-worker.yml` runs a bounded `outbox-run` every five minutes as the supervised external worker; GitHub schedules are best-effort, so a delayed run can let a 15-minute account request expire but cannot send it twice. This is a university demonstration, not a business uptime or security certification.

## 4 November 2026 — Interface design system

Owner request: a more professional, user-friendly interface that does not look generated, with practicality first. Direction taken from the subject (factory quality control and warehouses) rather than generic SaaS defaults, after reviewing published guidance on the common tells of generated interfaces (cream/terracotta palettes, identical shadowed cards, all-caps eyebrows, "A · B · C" meta strings, decorative gradients):

- Palette: cool paper grey background, white surfaces, slate ink, one signal blue for actions and links. Status colours follow physical quality tags: green released/complete, amber held/waiting, red failed/severe, grey neutral.
- Type: IBM Plex Sans (400/500/600) bundled locally under its SIL Open Font License (`app/static/vendor/fonts`), because the strict CSP blocks external fonts. Tabular numbers in tables.
- Layout: app shell with a grouped left sidebar (Recall; Stock and quality; Records; Administration) and current-page highlighting; a horizontally scrolling strip on phones. Compact tables, neutral secondary buttons, no decorative shadows.
- One distinctive element: status tags shaped like hanging inspection tags. The sign-in page explains the product in one sentence beside a small C10 → L1/L2 → shipped diagram.
- Quantities display without storage padding (50.000000 → 50) through a `qty` filter; stored Decimal values are unchanged.

Templates keep every link name and flow, so the change is presentational. The separate read-only preview keeps its own stylesheet.

## 11 November 2026 — Request performance

Measured on the live deployment before the change: about 8.7 s on a cold start, about 1.0–1.2 s for a warm sign-in page (0.43 s of that network), static files served through the Python function with `Cache-Control: no-store`, and 14–22 database queries per signed-in page.

- Static assets get content-hashed URLs and a one-year immutable policy so Vercel's CDN serves them. Static requests skip the server-side session and the rate limiter, so they make no Redis or database call and set no cookie. Pages keep `no-store`.
- Every response carries `Server-Timing` (database time and query count, connection time, Redis time and calls, total). Requests over one second are logged with that breakdown. Only durations and counts are exposed.
- Session activity ("last seen") is written at most once a minute. The per-request SELECT still enforces revocation, expiry, account version and the 30-minute idle limit, so idle expiry keeps one-minute precision.
- Membership and permission codes are read once per request and cached in the request only. The cache is discarded when the company lock is taken and on every commit or rollback, so locked mutations still re-check authorization under the lock.
- Lot names are cached per product variant within a request (removes an N+1).
- Vercel uses a small bounded SQLAlchemy pool (2 + 3 overflow, pre-ping, 120 s recycle) through the Supabase transaction pooler instead of a new TLS connection per request, with Fluid compute enabled so warm instances are reused. Alembic loads only outside Vercel request functions.

## 11 November 2026 — Malware scanner on an Azure VM

The owner has Azure for Students credit. ClamAV needs about 1.2 GB of RAM for its signatures, so the scanner runs on a B1ms-class VM (2 GB) rather than the free 1 GB size or a serverless function. Microsoft Defender malware scanning was not used because it scans only Azure Storage, and evidence lives in Supabase storage.

The VM runs a standard-library HTTP service in front of the local ClamAV socket, with Caddy providing automatic HTTPS. Because the endpoint is public and Vercel has no fixed outbound IP to allowlist, the service requires a bearer token (`SCANNER_TOKEN`, at least 32 random characters, compared in constant time). Production now refuses an HTTPS scanner endpoint without a strong token. Any non-definite outcome (wrong token, ClamAV down, malformed reply) is reported as unavailable, so files stay quarantined. The deploy workflow enables scanning only when both `SCANNER_ENDPOINT` and `SCANNER_TOKEN` secrets exist; otherwise it keeps the explicit `SCANNER_MODE=unconfigured` opt-in.

## 11 November 2026 — Operating-system security updates in images

CI's Trivy scan began failing after new Alpine advisories (zlib in both images; krb5-libs and libxslt in the database-tools image), all with fixed packages available. Python dependencies had no findings. Both images keep their digest-pinned bases and now run `apk upgrade --no-cache` at build time, so published distribution fixes are applied without waiting for a new base digest. No findings are suppressed.

## 11 November 2026 — Dark console redesign

Owner request: a more engaging, easy-to-navigate interface inspired by dark product dashboards (teal-glow and violet-glass task boards) and the Tranquil site (near-black, DM Sans-style headlines, pill buttons). Implemented as a dark-first theme with a light theme toggle (saved per browser, applied before paint by a same-origin script, so the strict CSP is unchanged):

- DM Sans (400–700) bundled locally under the SIL Open Font License; IBM Plex removed.
- Lucide icons (ISC) as a 28-symbol local SVG sprite.
- App shell: fixed sidebar with icons, company switcher and profile card with sign-out; sticky top bar with greeting, date, global search (press "/" to focus) and the theme toggle; on phones the sidebar becomes a slide-out drawer (Escape closes it).
- New company-scoped search across investigations, lots, items, partners, quality issues and shipments, with LIKE wildcards escaped.
- Design tokens for both themes; semantic status colours unchanged in meaning. The read-only preview omits the theme toggle because its pages must expose only disabled buttons.

## 11 November 2026 — "Recall desk" redesign replaces the dark console

Owner feedback: the dark console still read as generic AI-generated UI and was not easy enough to understand. The owner pointed to four public anti-slop design guides (Vanszs/Anti-AI-UI, pbakaus/impeccable, Leonxlnx/taste-skill, nextlevelbuilder/ui-ux-pro-max-skill). Their shared list of tells matched the previous design: dark by habit, an accent glow, pill buttons everywhere, a "Welcome, name" greeting, and gradient big-number tiles. The redesign follows their rules for data-dense operational tools:

- Theme is chosen from the use scene. Investigators work in offices and warehouses during the day, so light (warm paper surfaces, ink text) is the default. Dark follows the operating-system setting or the toggle, uses warm neutrals and has no glow.
- One accent (ink blue), used only for actions, the current navigation item, focus rings and the current progress step. Green, amber and red are reserved for status, and the written status always accompanies the colour.
- Two type families: Bricolage Grotesque (600, SIL OFL, bundled locally) for page and section titles only; DM Sans for everything else, with tabular figures.
- Small radii (6px controls, 8px panels), border-only panels with no shadows and no nesting, rectangular buttons, and transitions of colour only. `prefers-reduced-motion` disables all transitions.
- Signature element: status tags styled as printed quality labels (square swatch plus label).
- Navigation and structure:
  - The greeting is replaced by a company / section breadcrumb.
  - Items, Variants and Units are one Catalog entry with tabs.
  - Every list page has the same header (title, one-line purpose, primary action on the right).
  - The Overview shows a plain facts line and tables instead of hero tiles, and groups activity by day.
  - The investigation page uses two columns: evidence on the left, and a sticky rail with next step, progress and key facts on the right. On phones the rail comes first.
  - Master data and Operations show a grouped directory with one-line explanations instead of an identical card grid.
  - The quality dashboard uses tables with jump links.
- No change to routes, permissions, forms or business rules. Visible wording that tests and the presenter guide rely on is unchanged.

## 11 November 2026 — Owner-supplied logo

The owner supplied the RecallTrace logo: a running coral "R" with a mint trace path and a location pin, beside a navy and coral wordmark. It was cut from the supplied image with a colour-preserving matte (no redrawing) and served as local WebP assets under `app/static/brand/`. A dark-theme copy swaps only the navy ink for a light ink so the wordmark stays readable. It is used in the sidebar, the sign-in page and the phone top bar (mark only); the 32px favicon and the 180px home-screen icon use the mark on the logo's cream background. The logo's coral is close to the red used for failed and severe status, so it remains a brand colour only. At the owner's request the interface accent now matches the logo's navy (#11263f) for buttons, the current menu item, tabs, focus rings and progress; links use a slightly bluer navy (#22497a) so they stay distinct from body text. The dark theme inverts this: light navy buttons with logo-navy text.

## 11 November 2026 — Brand layer for a premium feel

Owner feedback: the light design felt dull. Personality now comes from the brand rather than generic effects (still no glow, gradients, glass or hero-metric tiles):

- The canvas uses the logo's warm cream, and white cards get a 1–2px shadow instead of a hairline alone.
- The sidebar is the logo's navy, with the light-ink logo, a coral company initial and a mint icon on the current item.
- Each page has one navy feature card that carries the next action. On the Overview it names the next investigation and what to do with it, beside the running-R mascot and a dotted mint trace path ending in a coral pin. On an investigation it is the Next step panel.
- Progress shows completed steps in mint and the current step as a coral dot. Empty states show the mascot with a short explanation.
- Larger titles (32px) and display-face figures in the facts line. Coral and mint stay decorative and never mean status.
- One entrance animation as the page loads (6px rise, 320ms, staggered), disabled under reduced motion. Buttons move 1px when pressed.
- Sign-in uses a split layout: a navy story panel with the logo and the trace example, beside the form.

## 11 November 2026 — Poppins and Montserrat, pill buttons and a motion system

Owner request: smoother motion and flow, Poppins and Montserrat as the only fonts, status labels that do not look like buttons, real-looking buttons, and the Tranquil site as reference. This deliberately overrides the earlier choice of small-radius rectangular buttons, because the owner's brief wins.

- **Fonts.** Montserrat (500–700) for titles and key figures, Poppins (400–600) for everything else. Both are bundled locally under the SIL Open Font License. DM Sans and Bricolage Grotesque were removed.
- **Buttons.** Rounded pills. A main action ends in a round arrow chip, as on the Tranquil site; the arrow turns on hover. Buttons with an icon show it in a round chip that spins a quarter turn. Main buttons gain a soft navy shadow on hover and press in slightly when clicked. The chip arrows are two small same-origin SVG files, because the strict security policy blocks inline data images.
- **Status labels.** Soft, borderless pills with a round dot, so they read as labels and never as buttons.
- **Page flow.**
  - Browsers that support cross-document view transitions cross-fade between pages. The sidebar stays still and the current-page highlight slides to its new position.
  - Switching theme spreads the new theme in a circle from the toggle.
  - The first visit staggers content in. Blocks below the fold rise into view on scroll; everything appears once the reader reaches the end of the page or prints it.
  - Key figures count up when the page opens.
  - The top bar floats with a light blur and gains depth on scroll.
  - Folded forms open smoothly where the browser supports it.
  - Flash messages slide in, can be closed, and success messages leave after six seconds.
  - Whole table rows open their record.
  - The mascot gently bobs and its dotted trail moves.
- **Reduced motion.** Under the reduced-motion setting all animation, view transitions and scroll reveal are off and content shows immediately. No content or control depends on JavaScript.

## 13 November 2026 — Factory Suite step 1 schema and access

- **Schema expansion.** The owner approved growing the product beyond the 72-model Core release (documentation/docs/14_Factory_Suite_MCM_Plan.md). Step 1 adds 7 tables. The Core 72 stay exactly as specified, and contract tests check "Core 72 plus exactly the factory tables" rather than a looser count. The 28 historical Expanded models remain excluded.
- **Capacity is derived, never stored.** It is always calculated from the machine register, efficiency, shift pattern and calendar, so a status change or holiday shows up immediately. Each machine class names its formula (knit, batch, continuous, rate, sewing), and identity fields that history depends on are frozen once a record is in use.
- **Status changes have their own action.** Machine status is changed through a dedicated action with a required reason. Each change appends a row to `machine_status_events`, which is immutable in the database, like the other history tables.
- **Production database access is applied by the migration.** Production uses a restricted runtime role and Supabase may auto-enable RLS on new tables. The migration therefore copies the runtime grants of an existing mutable Core table (`items`) instead of hard-coding a role name, revokes PUBLIC and the provider API roles, and disables RLS only on its own tables. This mirrors the original Core provisioning; authorization stays in the Flask policies.
- **The demo seed is bulk.** The fictional factory has about a thousand machines, so it is inserted in one transaction with one summary audit event. Running the per-record service over a remote database would take many minutes. The company is new and owned only by the seeding account, and real records still go through the locked, audited service.
- **Native form controls.** Bootstrap's select arrows and checkbox ticks are data-URI images that the strict CSP blocks. Native controls (with the accent colour) are used instead of weakening the CSP.

## 13 November 2026 — Factory Suite step 2: work content

- **SAM is stored and checked.** Operation SAM is stored rounded to 4 places, and the database checks it against basic × (1 + allowance), so reports and plans never recompute a different figure.
- **Published bulletins are immutable.** They reuse the existing draft-document and draft-line triggers instead of new mechanisms. Planning will always use the latest published revision, and orders will record the revision they were planned with (step 3).
- **CSV import is pasted, not uploaded.** The rows are parsed in memory, validated in full, then applied in one transaction; nothing is stored as a file. Evidence-file rules (private storage, malware scan) therefore do not apply, and the import is bounded by size and row count.
- **Manual work is first-class.** An operation without a machine class counts toward garment SAM and line operators but not toward any machine type.

## 13 November 2026 — Factory Suite step 3: how planning works

- **Day-level finite capacity.** Each work centre offers its hourly rate × productive hours per day. Bookings consume it in priority order. Waits (transit, relaxation) are rounded up to whole days. This is coarser than shift-level scheduling but explainable and deterministic, which matters more for a planning conversation than minute precision.
- **Stored ledger, not a stored plan description.** Bookings are stored per order, stage, work centre and day. The board, order timelines and utilisation all read from the same ledger.
- **Re-planning.** Saving, cancelling or completing an order re-plans every draft and planned order. Released orders are frozen, so the floor's committed work never moves.
- **Planning factors.** Process-loss factors (1.10 knitting, 1.05 dyeing) and panels per piece by product type are documented constants. They can become per-style settings when a factory supplies real figures.
- **No scenario table.** The plan doc's `plan_scenarios` table was not created: what-if previews are computed in memory and applied by saving the order, so a scenario table would have been an empty model.
- **Demo ratings corrected.** The step 1 demo underrated cutters (900 panels/h) and packing tables (180 pieces/h), which made them artificial bottlenecks. They now use 4,000 and 600, and the seed corrects an existing demo in the fictional company only.

## 13 November 2026 — Factory Suite step 4: line balancing

- **Sewing lines are the existing sewing work centres.** The plan doc listed a `sewing_lines` table. A sewing line already exists as a work centre in the sewing department, with its site, shift pattern and machines, so a second table would have duplicated it. Balances point at the work centre.
- **What the line runs is derived, not stored.** It is the newest published balance revision for the line. Published balances stay as history, frozen by the existing draft guards, so no status update on old rows is needed when a line changes style.
- **One station is one operator with one machine type.** Manual work (trimming, folding) may join any station, but two machine types never share one, which is how sewing floors are physically laid out. Splitting an operation between operators is allowed and recorded as a share with 4 decimal places that the service keeps summing to 1.
- **The auto-balance is explainable rather than optimal.** It shares operators between machine types in proportion to their work, then divides each type evenly in sewing order. It typically reaches 89–93% balance efficiency on the demo styles. Exact optimisation (integer programming with precedence) is out of scope; an industrial engineer refines the result with moves and suggestions.
- **Balances do not yet change the planning engine.** Planning still uses operators × minutes × efficiency for sewing capacity. Applying each line's balance efficiency to its capacity is a natural follow-up once a factory confirms that is how they plan; it is not done silently.

## 13 November 2026 — Factory Suite step 5: shop floor execution

- **Output and downtime are append-only with restating corrections.** Floor figures feed efficiency and, later, pay and buyer reports, so they follow the protected-history rule. A correction restates the whole hour, so the newest row counts, rather than a signed delta. That keeps every row readable on its own, and an operator count can be corrected without arithmetic on products. Corrections require a reason.
- **Hours are numbered within the production day** (hour 1, hour 2, …) rather than stored as clock times. Shift start times are not modelled yet, and supervisors' hourly boards are filled by hour slot anyway.
- **A separate `factory.record` permission.** Supervisors record output and batch cards without being able to change machines, shifts or plans.
- **The efficiency plan accounts for balance.** Comparing achieved line efficiency with the operators' target alone would make every line look behind by its balance loss. The floor compares with target × balance efficiency and says so on screen.
- **QR tickets use segno.** It is pure Python, MIT-licensed and has no dependencies; it is pinned with hashes in requirements.txt and requirements-dev.txt. Codes are rendered as inline SVG (allowed by the strict CSP) and encode the bundle's in-app URL, which still requires login and company access.
- **Stenter runs and the lot genealogy link are deferred to step 8.** Rolls, batches and bundles carry the chain (knitting machine → batch → bundle → line); posting them as lots and production runs belongs to the trace connection step.

## 13 November 2026 — Factory Suite step 6: alerts and dashboard

- **`factory_alerts`, not `alerts`.** The Core release already has in-app `notifications`; the prefix keeps factory conditions distinct. Assigning an owner sends one of those notifications rather than adding a second messaging system.
- **Checks run on events, not on a timer.** There is no scheduler running in the current Vercel deployment. Checks run after each floor and planning change, and on demand. When a worker or cron is deployed, `alerts.scan` is the one function to call.
- **A recent window for efficiency.** Judging the whole day so far flags every line for its normal slow first hour. The last three logged hours show how the line is running now.
- **Starving checks only lines that use bundle tickets.** A line with no tickets has no recorded work in progress, so the system cannot know it is starving and does not pretend to.
- **OEE is reported per site for sewing.** The plan said "by machine class". Sewing lines record people-time rather than machine-time, so availability, performance and quality are computed from line output per site. Machine-level OEE needs counter data (out of scope: IoT).
- **QR rendering without Markup.** The QR matrix is turned into SVG path numbers and rendered through normal Jinja escaping, so nothing bypasses auto-escaping.

## 14 November 2026 — Factory Suite step 7: maintenance

- **Tickets drive machine status.** A breakdown makes the machine unavailable at once, and closing the ticket restores it. Both changes write the same immutable status events as a manual change, so capacity, alerts and history agree without a second source of truth.
- **Calendar-based reliability.** MTBF uses calendar hours in service, because machine run-hour meters are not connected (IoT is out of scope). With counters, MTBF would switch to running hours.
- **Day-based preventive intervals.** Intervals are in days for the same reason; run-hour intervals need counter data.
- **One alert per overdue plan.** A plan covering a thousand sewing stations must not open hundreds of alerts. The alert carries the count and the first few asset tags.

## 14 November 2026 — Factory Suite step 8a: line quality

- **Defects name the operation, not a person.** Each defect points at the bulletin operation (and optionally the station) that caused it. The balance shows who works that station, so no operator names are stored, which keeps personal data out of quality records.
- **Checks are evidence, so they are append-only.** They use the same restatement pattern as hourly output.
- **The DHU limit is a constant (7.5).** It becomes a per-buyer or per-style setting once a factory supplies its targets; buyers commonly ask for end-line DHU at or below 5–7.5.
- **AQL final audits stay in the existing Core inspections**, which work on lots. They connect to factory orders once garments are posted as lots in step 8b.

## 14 November 2026 — Factory Suite step 8b: trace chain

- **The factory posts through the existing operations services, not around them.** Fabric, cut and garment lots are created by ordinary production postings, so the stock journal, idempotency, stock checks, holds and genealogy-cycle rules all apply, and the recall trace and investigations work unchanged. That is the requirement in the plan, and it keeps one source of truth for genealogy.
- **One factory WIP location.** Work in progress is held in one `FACTORY-WIP` warehouse at the first site. Moves between sites are planned (transit times) but not posted as stock transfers. Genealogy, which is what a recall needs, is complete; site-level WIP stock would need posted transfers between site warehouses.
- **Knitting and dyeing are posted as one step.** Greige rolls are not separately stocked: yarn lots go straight to the dyed fabric lot. A greige lot can be added when a factory tracks greige stock.
- **Kilograms per lay come from the style's fabric specification.** The pieces cut × kg per garment is consumed from the batch's fabric lot. A shortfall is refused, not silently cut.
- **AQL final audits.** Garment lots are ordinary lots, so the existing inspection templates and inspections apply to them directly.

## 15 November 2026 — Job roles, simple mode and the visual factory

- **Areas, not page-by-page rules.** Each factory screen declares one area, and each area lists the permissions that open it. That keeps "who sees what" in one table (`jobroles.AREAS`) that can be explained and tested, while every action still checks its own permission in the service.
- **Finer factory permissions.** Planning (`factory.plan`) and maintenance (`factory.maintain`) are separated from setup and floor recording, so a technician cannot replan orders and a planner cannot edit machines. Quality inspectors record line checks with their existing `quality.inspect`.
- **Simple mode is for factory-only jobs.** People without catalog access (supervisors, technicians, viewers, planners) land on big tiles. Office staff keep the existing workspace, so nothing changes for current Core users.
- **Preview, not test accounts.** Admins preview a job role's menu and Home in their own session. No extra logins or passwords are created for demos, and the preview never changes real permissions.
- **The map shows recorded data only.** Station figures and flows come from machines, bookings, rolls, batches, bundles, lots and shipments; nothing is simulated. "Live" means a 30-second refresh of what has been recorded. Live machine counters would make it truly real-time and remain out of scope.
- **Dragging prepares a move; it does not commit it.** A drop fills the move form, and the person presses Move. Accidental drags never change a line, and the same form works without a mouse.

## 15 November 2026 — 3D factory map with drag-and-drop bundles

- **Isometric SVG, not WebGL.** The 3D look is drawn as isometric SVG with vanilla JavaScript. It needs no new dependency, works on low-end phones, keeps the strict CSP and stays readable to screen readers and the keyboard. A full 3D engine would add weight without adding information.
- **On the floor, a drop is the operation.** Unlike the line-balance view (where dragging only fills a form), dropping a bundle issues, transfers or finishes it straight away. These are single, reversible floor moves already allowed by the bundle forms, and the same service enforces them with a version check, so a stale screen cannot overwrite newer work. Balances stay confirm-first because they change the whole line.
- **Transfer is a new step, not a reissue.** Moving issued work between lines keeps the bundle "issued" and records the operation in the audit trail, so the history shows where work went.
- **Still recorded data only.** Animation speed and parcels show that work is waiting; they are not machine telemetry.

## 15 November 2026 — Clients, the planning board and section pictures

- **A client is a Core partner, branded in one Factory table.** Clients reuse `partners` and the customer role, so styles, orders and traces keep their existing links. Only the badge (name, colour, logo) is new, in `client_brands`. Planners and factory managers may add customer partners from the Clients screen. This is a narrow factory permission for one partner role; other partner editing still needs `catalog.manage`.
- **Logos are stored re-encoded in the database, not as uploaded files.** A logo is a small PNG (at most 256 KB) that the server drew itself, so it needs no object storage, no malware scanning queue and no quarantine. That is unlike evidence files, which must stay as uploaded. SVG is refused because it can carry script. Logos are served only to members with factory access.
- **Moving a card on the board previews first.** Changing priority or lines re-plans every open order, so a drop never saves straight away. The planner sees the new finish date and any order that would become late, then applies. This is unlike a bundle drop on the floor, which is a single reversible move.
- **Pictures are drawn on the server.** The section panels are SVG built from the same recorded data as the tables, with CSS animation. They need no JavaScript library, work without JavaScript, and keep the strict CSP because colours are attributes, not inline styles. They show recorded data only; animation means "work is here", not machine telemetry.
- **Pillow 13.** It was added for logo re-encoding. 12.3.0 had pip-audit advisories, so 13.0.0 is pinned and verified by the tests.

## 18 November 2026 — Security review outcomes

- **NUL is refused at the edge.** PostgreSQL text cannot store NUL, and no field needs it. A single `before_request` check now returns 400 for any NUL in query values, form fields or upload filenames, instead of relying on every service to check. Services keep their own validation.
- **Offensive skill packs are references, not installed skills.** Only the relevant web, API, supply-chain and CI/CD checklists from `SnailSploit/claude-red` were read, after checking the files for hidden instructions. Nothing was installed into Claude's skill folders, and testing used local fictional data only.
- **Actions pinned to commits** in every workflow that handles production secrets. Dependabot proposes updates, which must pass CI before merging.

## 8 December 2026 — Planner features adapted from MCM

- **Capacity changes re-plan at once.** Attendance, overtime, freezing and unfreezing re-plan every open order in the same transaction, so finish dates on every screen agree with the inputs.
- **A frozen week locks orders, not just days.** If any of an order's work falls in a frozen week, the whole order keeps its plan. Partly moving it would let later stages drift away from the frozen ones.
- **Overtime is minutes per working day per present operator.** It scales the shift hours (8 h + 2 h = × 1.25), which is how supervisors talk about it.
- **Changeover time is shown, not deducted.** Estimated minutes (major 4 h, minor 60 min, flow 20 min) are planning guidance; deducting them would hide capacity behind guesses. The planner only prefers an already set-up line when two lines finish on the same day.
- **Milestone due dates are derived.** Only completions are stored, so moving the plan moves every due date without rewriting rows.
- **Baselines and amendments are append-only.** Like other history, they are protected by the `immutable_history` trigger and grants of SELECT and INSERT only. A newer baseline supersedes an older one without changing it.
- **Share links are bearer tokens with a short life.** The token is never stored or logged; it can be revoked and expires within 30 days. Anyone holding the link sees one client's schedule (no prices, no other clients). No email is sent; the planner copies the link.
- **The optimizer refuses a stale apply.** Its results are tied to a fingerprint of the open orders and attendance, so applying after someone else changed the plan asks for a new run.

## 8 December 2026 — A visual language of RecallTrace's own

- **Taken from the logo, not a UI kit.** The hang-tag (a lot label), the trail and the pin (trace and location) and the stitch (garments) all describe what the product does. Coral marks trace nodes and attention, and never replaces a status colour.
- **Status never relies on colour alone.** Each state has its own glyph shape.
- **CSP stays strict.** Glyphs are files served from `'self'` and applied as CSS masks; there are no inline styles or `data:` URIs.
- **Cards and tables follow the same language (8 December 2026).** Summary strips are drawn as perforated batch tickets, panels and table headers as stitched seams, and row hover as a coral trace rail. All of it is plain CSS on existing markup, so no template or data changed. Every hover movement is disabled under reduced motion.
- **Forms follow the same language (8 December 2026).** Focus is shown three ways: the label node, the field trail and the existing focus ring. The trail is decoration; the focus ring stays as the accessible indicator. Checked boxes use coral, because the theme's accent is too light in dark mode for a white tick. The select chevron and tick are separate files, which keeps the CSP free of `data:` URIs. Multi-line selects keep the plain box.
- **Our own confirmation dialog (8 December 2026).** The browser's confirm box cannot be styled and does not say which record is affected, so a `<dialog>` replaces it as a progressive enhancement. It is not a security control: the confirm step stops slips, and authorization stays on the server. Cancel is the default focus, because the action is destructive.
- **Trends are trail charts (8 December 2026).** Change over time reads best as a line, and a trail ending in a pin is the logo's own mark. Each chart has a single series, so it needs no legend. Gaps are shown, not interpolated. Hover labels are SVG drawn on the server with no script, and the weekly table remains the accessible view of the numbers.
- **The menu is a route map (8 December 2026).** RecallTrace follows lots along a route, so the menu is drawn as one: pages are stops on a trail, and the current page is the pin. It is all CSS on the existing links, so keyboard focus, `aria-current` and the collapsed and mobile menus behave as before.
- **Empty and loading states (8 December 2026).** An empty list shows a trail that has not reached its pin yet, in place of a generic illustration. Loading feedback appears only after 180 ms, so quick pages do not flicker, and it always clears itself. Blocking a second submit is a convenience against double clicks, not a guarantee: the server keeps its own idempotency keys and locking rules for anything that posts stock or history.
- **Meters and vats show real values only (20 December 2026).** A trail meter appears only where the figure has a true whole: a count out of a total, a load out of a capacity, or a percentage. Figures with no whole, such as alert counts, keep the plain trail. The steps are coarse on purpose (5% for meters, 10% for vats) and the exact number is always printed. The drawings are hidden from screen readers, because the text already says it.

## 20 December 2026 — Planning rules and the command palette (MCM G13, G14)

- **Only rules that change the plan were adopted.** MCM's lag days became the dispatch buffer, and its line customers became client lines.
  - "Follow repeat" was not adopted. It forces an order onto its previous line, which can make it late; our changeover tie-break already prefers a line that sewed the same style.
  - MCM's "follow family" and "utilisation first" flags have no effect in its scheduler, so there was nothing to copy.
  - Line efficiency and changeover thresholds already exist here, on work centres and machine-set classes.
- **Client lines are off until switched on.** Assignments are stored either way, so a planner can prepare them before turning the rule on. A line kept for nobody takes anyone's orders, so turning the rule on never strands a client that has no lines of its own.
- **The palette reads the menu rather than a second list of pages.** The menu is already filtered by permission and role preview, so the palette cannot offer a page the member would not see. It is a convenience: the server checks access as before.

## 20 December 2026 — Account pages, readable audit history and error pages

- **Sign out everywhere else is a separate, CSRF-checked POST** that revokes only the signed-in user's other sessions. It takes the user row lock first, then the session rows in id order, the same order as the existing single sign-out, so the two cannot deadlock.
- **Audit history shows names, not identifiers.** The page resolves actor memberships to display names, limited to this company. It still never shows details that `safe_details` drops (passwords, tokens, evidence contents). The full record id stays in a tooltip for support.
- **Branded error pages do not change what an error reveals.** 403 and 404 keep the same wording for another company's records.
  - JSON-only clients keep the plain response.
  - An untrusted Host header gets the plain 400, because no link can be built for it.
  - 413 is not branded: a templated page builds the sign-out form, which writes a CSRF token and so a session. An oversized request should be turned away without creating server-side state.
- **Hidden form fields render without an `id`.** CSRF and version fields appear on several forms per page, and duplicate ids are invalid HTML that confuses assistive technology. Nothing in the app or its tests looks these fields up by id.
- **The role editor groups permissions for people, not for the database.** The groups are a fixed list in the access blueprint, and a code without a group is shown under "Other" rather than hidden. The posted value is the same list of codes, so the existing checks still apply: only permissions the editor holds, portal-only partner roles, version and protected roles.


## 21 December 2026 — Lot-ticket figures and hub dashboard figures

- **Each key figure is its own lot ticket.** The stat strip used to be one ticket split by perforations, styled in five layers added over several passes. All of those were removed and replaced by one block. Each figure now has a torn stub with its serial printed up the stub, a punched eyelet and notches at the tear line. The markup did not change: pages still write `<dl class="facts">`, so the 22 existing strips changed with no template edits.
- **Tone uses the status colours only.** `is-alert` is red, `is-warn` is amber (the hold colour) and `is-good` is green. A tone is set only when its count is above zero. Coral and mint stay decoration, as the colour tokens require. Delay risk now shows warning and caution in amber and on track in green.
- **A figure with a link makes the whole ticket the link.** The number's link is stretched over the ticket and a trail arrow shows where it goes. Each ticket holds at most one link, so this never hides a second target.
- **Hub figures are plain counts from one query per page.** `app/services/figures.py` checks `catalog.read` and filters every count by `organization_id`. It reuses the existing model maps (`services.master.MODELS`, `services.operations.DOCUMENTS`), so a new list or document kind is counted automatically. It reports only what is recorded: no estimates and no figures for lists that do not exist.
- **The quality page swaps its tab row for figures.** The four tickets link to the same four sections, so one row replaces two. "Lots on hold" counts distinct lots under an unreleased hold, and shows the hold count beside it when the two differ.
- **The operations "Journal check" is the existing reconciliation.** It shows the number of balance and journal mismatches that `reconciliation()` already computes. It is green only at zero.
- **Breadcrumb names moved from the base template to `app/presentation.py`.** Planner pages share one blueprint but have separate sidebar entries, so each is named by endpoint. An unnamed page still falls back to "Workspace".
- **The public preview registers the same breadcrumb helper.** The preview reuses the base template. The helper uses only the standard library, so registering it adds no services to the preview. The first full test run after the move caught the gap: 17 preview tests failed until it was registered.

## 21 December 2026 — Evidence & reports pages

- **Evidence files are drawn as hang-tags; reports and imports as tear-off stubs.** Each file hangs on a small kind tag (PDF, PNG or JPEG) with a punched eyelet and a mint thread. Each report or import run is a stub with a perforated "CSV" end. The file page shows the full evidence tag, and the SHA-256 fingerprint sits on the same tear-off stub used for one-time keys, with a copy button.
- **Scan results are said in words on the status colours.** `clean` reads "Scanned clean" (green), `pending` "Waiting for scan" and `unavailable` "Scanner unavailable" (amber, the hold colour, because the file is held), and `infected` "Infected" (red). Quarantine is stated as text beside the tag, never by colour alone. Imports read "Waiting to commit", "Committed" or "Cancelled".
- **Clearance and import progress reuse the dotted setup route.** A file waits at the "Scanned" stop until a scan reports it clean; an infected file never moves past it. An import sits at "Review preview" until it is committed or cancelled. The coral pin marks the current stop as decoration; the tag beside it carries the status.
- **The evidence figures are counts of recorded rows.** `figures.evidence()` checks `evidence.read` and filters by company. "Evidence files" counts exactly what the list shows (active and quarantined documents), and "Cleared to download" counts active, clean documents, the same test the download route applies. "Your reports ready", "Imports to commit" and the unread count cover only the signed-in member's own rows. An import's own CSV keeps the `source` state and is not counted as evidence.
- **The file page says where a file is used, and hides Delete when it is used.** `evidence.references()` counts the receipts, quality records, investigations, imports and exports that cite a document, all within the same company. `remove_document()` now uses the same helper, so the page and the refusal agree. The server still refuses deletion of linked evidence; hiding the button only stops offering an action that would fail.
- **Delete and cancel ask first.** Deleting an unused file and cancelling an import use the shared confirm dialog, naming the file and the consequence.
- **Notification preferences became one switch per event.** The old form (pick an event, tick a box, save) is replaced by a list of every event type with its state, Shown or Muted, and a Mute or Show button. Each button posts the same fields to the same route, so validation is unchanged; an event with no saved preference is shown, as `notify()` already assumes. Event types have readable names (`EVENT_LABELS`), and `EVENT_TYPES` is derived from them so the two cannot drift apart.
- **Notifications link only to what their payload names.** A message with a `case_id` links to the investigation and one with a `notice_id` to the recall notice; factory alerts link to the alerts list. The target page still checks access, so a link never grants anything.

## 23 December 2026 — Calmer screens, round 1

- **The 3D factory, drag and drop and animations are the main way in.** The owner asked for them to be kept and improved, never removed. The crowding came from what surrounded them.
- **Three lanes stand for five priorities.** Do first holds 1 and 2, Next holds 3, Later holds 4 and 5. Dropping a card on a lane sets 1, 3 or 4. The stored priorities are unchanged, and the five-lane board and order page still set any of them.
- **Money is always labelled an estimate.** Minutes and pieces come from recorded entries; rates are changeable assumptions. Late orders are never priced, because they have not cost anything yet. Floor, maintenance and quality jobs do not see money.
- **Map pins come only from open alerts,** so the picture never claims more than the alert list.
- **One audit exception, for CVE-2026-137940 only.** The flaw is in Pillow's `ImageMath`, which the application never uses, and Pillow 13.0.0 is the newest release, so there is no fixed version to move to. Burhan approved skipping this one advisory in CI (the dependency audit and the image scan, through `.trivyignore`) on 23 December 2026. Every other advisory still fails the build. Remove the exception when a fixed Pillow is released.

## 23 December 2026 — Calmer screens, second pass on round 1

- **Late orders have their own column, first.** It is a view, not a priority: an order leaves it by being moved to a lane or given lines. Orders already on the floor keep a fixed plan, so they are listed under the lanes instead of filling them.
- **"Fix late orders" suggests, it never saves.** `suggest_fix` plans a short list of moves in memory, least disruptive first, and stops at the first that puts the order on time without making another late.
- **The result of a move opens above the lanes, not over them,** with the finish date travelling from the old day to the new one. On a phone it is a sheet at the bottom.
- **The search box in the top bar searches orders on the Orders page.** Two search boxes on one screen asked people to choose. Ctrl K still reaches every page.
- **Labels on the 3D map stand on posts behind the roofs, and every number has a unit.** Pins sit on open ground, so no building is covered.
- **The demo factory has a full week of output on all 38 lines.** Five more orders are already running, planned some days earlier, so knitting, sewing and the plan have work today. All of it is fictional.

## 23 December 2026 — Calmer screens, round 2: the Floor and phone recording

- **Recording has one screen per question, in English with Urdu beside it.** The screens under `/factory/record` post to the same routes as the line page, so the rules, permissions and correction history are shared. The full forms stay on the line page for corrections and unusual cases.
- **The good-piece count is never filled in.** "Same as last hour" is a button a person has to press, because a suggested number that is saved by habit is a false record.
- **The line used last is remembered in the signed-in session,** so a supervisor who stays at one line goes straight to the question. "Change line" is always in reach.
- **Urdu lives in `app/urdu.py`** as one list of phrases. A phrase without a translation shows in English alone. The wording still needs a check by someone who reads Urdu on a factory floor.
- **The Floor leads with what needs a hand.** The headline counts lines behind plan by the same rule as the line page (more than five points under planned efficiency), and each line shows how long its waiting work will last. Lines running out of work come first; the order is kept while the page is open.
- **Dragging says where a bundle belongs, and does not forbid the rest.** Lines sewing the same style light up. The server still decides what is allowed.
- **The numbers table is folded, not removed.** "See every line in numbers, or another day" holds it.

## 23 December 2026 — Calmer screens, round 3: Machines, Trace and plain words

- **Today and Floor count lines behind plan with one rule.** `shopfloor.lines_behind` compares the whole day with the plan. The alert keeps looking at the last three hours, because it is an early warning, so the map no longer shows the alert's count.
- **Machines opens on what is stopped, longest first, with one button each.** The machine halls stay as a picture, but only machines that need someone are links. Planned service and reliability are folded under the list.
- **"Follow a lot" draws one yarn lot travelling to its cartons in 3D.** It reads rolls, dye batches, bundle tickets, garment lots and shipments, so it answers before an investigation is opened. It counts a packed lot whole if any part of it used the yarn, as the recall trace does. The list under the picture says the same in words. The recall trace remains the record that approvals depend on.
- **Plain words on screen, trade terms in brackets where engineers need them.** "Defects per 100 pieces" replaces DHU, "ship date" replaces ex-factory, "sewing time per piece" replaces SAM. Order imports still accept the old column names.
- **The demo factory's figures now fit together.** Cut, sewn, packed and shipped pieces are of the same order of size, four yarn lots feed eight running orders, and one lot reaches four of them. All of it is fictional.

## 23 December 2026 — English or Urdu, one at a time

- **A switch in the top bar picks one language.** This replaces the Urdu beside English of round 2, which made the line screens crowded. The choice is a cookie on the phone, not a setting on the account, because a line's phone is shared.
- **No screen mixes the two.** Only the workers' home tiles and the recording screens are translated so far, menu included. Every other page stays wholly in English and does not offer the switch.
- **Names a factory typed itself are shown as typed:** sites, orders and its own stop reasons. A reason takes its category's Urdu word only when no other reason would then read the same.
- **Number pads read left to right in both languages,** like a phone's own keypad.
- **The Urdu still needs a check** by someone who reads it on a factory floor.

## 23 December 2026 — A demo the audience takes part in

- **Today updates by itself.** While the owner's page is open it asks `pulse.json` every four seconds for what was last recorded. An hour recorded on a phone shows within seconds, with what it adds to the estimated loss. Asking keeps the page's figures honest: nothing is animated that was not recorded.
- **Signing in goes straight to the person's own company** when they have only one. The address asked for in the link is still never trusted.
- **Everyone's home shows the problems their own job can fix:** their line, machines, or quality. The full list stays one tap away.
- **The demo factory has five people with their own sign-ins.** The addresses end in `.test`, which can never receive mail. The presenter picks one password on "Run the demo"; none is stored in the code. None of the five can manage access.
- **Starting the demo over builds a new factory and swaps it in.** Records are append-only, so nothing is erased. The new factory is dated today and built in many short steps, because one request on the host may last 60 seconds. The old one is archived. All of this works only in the fictional company, for its administrators.

## 23 December 2026 — After the last review: four demo problems

- **An unlikely number is questioned once, never refused.** More than twice the hour's plan, or rejects above half of it, opens "Is this right?" before anything is saved. The person who counted has the last word, because a real count above the plan must still be recorded. Corrections and quality checks ask the same way.
- **A link is drawn only where its page will open.** Templates use `door`, which writes plain text for someone without the permission. The server still checks every request; this only spares people a dead end. A test follows the links of the demo's people and fails on any refused page.
- **Screens left open on a restarted demo move to the new one.** An archived demo factory answers its own people with the way to its replacement instead of "not found". Anyone else still gets "not found", and no other archived company does this.
- **Today asks less when nobody is there:** every four seconds while used, once a minute after half an hour, and not at all after two hours, when the page says that it is resting. This keeps a forgotten tab from using up the hosted Redis allowance.
