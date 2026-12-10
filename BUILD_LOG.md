# TrackPoint development log

Date: 10 December 2026. Environment: local workspace, macOS, Python 3.14, Node 26. Dockerfiles use Python 3.12 and Node 22.

## Request and scope

User request, verbatim: “do properly dont live and serverrelated for now onl y make development”.

The supplied PDF described TrackPoint and its functional requirements. It also requested online hosting, submission email, and a live URL. Those document instructions were treated as assignment context; the user’s development-only request took precedence. No service was published and no email or repository upload was performed.

## Work completed

1. Read the PDF and confirmed the workspace was empty. Selected the required Django/DRF/Channels and React stack with PostgreSQL, Redis, Mosquitto, and Celery in local Compose.
2. Implemented the domain model, transactional RFID ingestion, deduplication, stale-event handling, heartbeat health, movement records, and unseen alerts.
3. Implemented permission codes and database-backed roles; scoped API queries, report rows, and socket subscriptions; account lockout, reset controls, and management audit records.
4. Added the React dashboard, asset CRUD/deactivation/import, history, reader/zone editing, alerts, reports, team administration, and custom role editing. Added responsive layouts and permission-derived navigation.
5. Added local configuration generation, seed data, simulator options, daily report worker/scheduler, development Compose, sample CSV, and setup documentation.
6. Added regression tests for business rules and authorization, then browser tests for realistic workflows. Fixed a circular permission import, a form accessibility label, and checked-out asset custody. Added row locking to asset mutations to avoid overwriting concurrent scan updates.
7. Removed an unused vulnerable frontend test dependency. Browser tests now use Playwright. Formatted Python and frontend source and ran the relevant checks.

## AI assistance

Codex generated the initial implementation, reviewed integration boundaries, and executed the checks. There were no separate external AI chats or additional user prompts. The main implementation objectives derived from the user request and PDF were:

- Build the assignment as a local development project; exclude hosting and submission.
- Store permissions as data, deny unconfigured actions, and scope every asset/history/report/socket access.
- Serialize scan processing per asset; suppress duplicates and reject stale or malformed events.
- Provide usable desktop/mobile screens for all five seeded roles and custom roles.
- Verify business rules, access boundaries, and browser workflows; report untested integrations honestly.

These are summaries of the development objectives, not fabricated verbatim prompts or a transcript of private reasoning.

## Verification and limits

- 29 backend tests exercise ingestion, movement, timestamps, reader health, unseen logic, five-role permissions, API scope, denial auditing, imports, report filtering/CSV escaping, custom roles, protected administrators, lockout, reset flow, checked-out custody, and socket scope/revocation.
- Backend tests run against both SQLite and an isolated local PostgreSQL instance.
- Four Chrome workflow tests cover administrator asset create/move/deactivate; viewer UI restrictions and report download; manager zone scope and mobile layout; management pages and custom role creation.
- Django checks, migration consistency, frontend compilation, Python lint, and Compose configuration validation are included in the final verification.
- Docker was installed but its daemon was stopped. The entire Compose deployment and real broker/worker integration remain unverified. No attempt was made to present that as a completed live deployment.
- The project began outside Git. No fabricated commits or remote repository history were created.

See README.md for local commands, design decisions, API reference, and limitations.

## Bonus items (added later)

- Movements-per-hour chart: `GET /api/zones/hourly/` (zone-scoped through `scoped_movements`) plus an SVG bar chart on the overview.
- QR label: `GET /api/assets/{id}/label/` renders a 90x50 mm PDF with `qrcode` and `reportlab`; "QR label" button on the asset page.
- CI: `.github/workflows/ci.yml` runs Django checks, backend tests and the frontend build on every push.
- Tests: two new tests (chart scope, label PDF); 31 backend tests pass on SQLite.

## Main AI prompts (Claude Code)

1. "Do properly, don't go live and server related for now, only make development" (with the assignment PDF attached) - full first build.
2. "As per this docs except server and DB, what is pending? Check" - gap analysis against the brief.
3. "What is possible for now, do that" - bonus chart, QR label, CI, build log, git history.

## QA pass and fixes

A full QA pass (366 checks: auth, RBAC, assets, CSV, MQTT/simulator, scan pipeline, reader health, alerts, reports/jobs, audit, WebSocket, UI by role, responsive widths 320-1920, security, deployment) found 15 issues, all fixed and re-tested:

- WebSocket idle drop (1011) caused by `redis` 8 with `channels-redis` 4.3: pinned `redis<6`.
- Permanent account lockout by anonymous attackers: timed lockout plus login throttling.
- Audit log recorded the proxy IP: `TRUSTED_PROXIES` plus right-most `X-Forwarded-For` handling.
- Scans lost while the consumer is down: persistent MQTT session.
- Smaller fixes: tokens expire, same-password reset refused, double acknowledge refused, tag character set, malformed WebSocket frames, JSON-only API in production, DEBUG off by default, security headers, 320 px overflow on pagination, dev labels hidden in production builds, keep-alive workflow for the free Render tier.
- 12 regression tests added (48 backend tests pass).
- Main AI prompt: "Act as a Senior QA Engineer ... test the existing project against the assignment" followed by "fix all bugs".


## QA closure pass
- Session token moved from `sessionStorage` to an HttpOnly SameSite=Strict cookie (`X-Requested-With` CSRF header on cookie writes; WebSocket authenticates from the cookie at handshake). Header tokens still work for API clients.
- Unseen threshold is now a runtime `AppSetting` (`GET/PUT /api/settings/`) with a panel on the Readers page; env `UNSEEN_SECONDS` remains the default.
- Report schedule configurable via `REPORT_HOUR`/`REPORT_MINUTE` (default 00:05 UTC); verified a real beat firing in an isolated stack.
- 60 backend tests, 7 Playwright workflows (cookie session, threshold UI added).
