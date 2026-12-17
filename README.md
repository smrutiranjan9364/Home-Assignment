# TrackPoint

A local-development RFID asset tracker built with Django, Django REST Framework, Django Channels, React, PostgreSQL, Redis, Celery, and MQTT.

This implementation follows the attached assignment’s product requirements. A production-style stack (Nginx in front of Daphne) is provided in `backend/compose.prod.yaml`; see [Production deployment](#production-deployment) and the [Live demo](#live-demo) section.

## Start locally

Prerequisites: Docker Desktop with its engine running, Docker Compose, and Python 3 to generate the local configuration.

```sh
python3 backend/scripts/init_env.py
docker compose -f backend/compose.yaml up --build
```

Open **http://localhost:5173**. The initialization service applies migrations and seeds the demo before starting the application. First startup downloads dependencies and container images.

The generated `backend/.env` contains random local secrets and `DEMO_PASSWORD`. It is ignored by Git; `init_env.py` also creates `frontend/.env` (dev-server proxy and test password) and never overwrites existing files. You can also copy `backend/.env.example` and `frontend/.env.example` and fill in the values yourself. The example placeholders are not intended as credentials.

| Username | Role | Scope |
| --- | --- | --- |
| `superadmin` | Super Admin | All zones |
| `plantadmin` | Plant Admin | All zones |
| `manager` | Zone Manager | Stores |
| `operator` | Operator | Assembly |
| `viewer` | Viewer | All zones |

All five seeded accounts initially use the `DEMO_PASSWORD` value in your local `backend/.env`. Seeding is idempotent: rerunning it preserves existing passwords, role changes, assets, and users. New accounts created through the dashboard must change their temporary password on first login.

```sh
# Stop local services; keep the database.
docker compose -f backend/compose.yaml down

# Follow RFID processing.
docker compose -f backend/compose.yaml logs -f consumer simulator

# Run the backend tests against the Compose PostgreSQL service.
docker compose -f backend/compose.yaml exec backend python manage.py test tracking

# Generate a report immediately; downloads are available on Reports.
docker compose -f backend/compose.yaml exec backend python manage.py shell -c 'from tracking.tasks import daily_report; daily_report.delay()'
```

Ports: frontend 5173, backend 8000, PostgreSQL 5432, Redis 6379, MQTT 1883. All published ports bind to `127.0.0.1`. If a port is occupied, change its host-side mapping in `compose.yaml`. The development MQTT broker permits anonymous connections inside this local stack.

## Repository layout

```
backend/
  config/            Django project: settings, root URLs, ASGI, Celery
  tracking/          the app
    api/             REST layer: views/, serializers, permissions, authentication, pagination, urls
    realtime/        WebSocket consumers
    services/        business logic: ingestion, notifications, labels, runtime_settings
    management/      mqtt_consumer and seed_demo commands
    migrations/  models.py  tasks.py (Celery)
    tests/           test_api, test_security, test_realtime, test_domain, ...
  simulator/         virtual readers (reader_simulator.py) and a scan CLI (simulator_cli.py)
  scripts/           init_env.py (create .env files), run_with_env.py
  infra/             Mosquitto configs and the Render single-container setup
  sample_data/  docs/  Dockerfile  compose.yaml  compose.prod.yaml  Dockerfile.render
  .env.example  requirements.txt  requirements-dev.txt  pyproject.toml  Makefile  .editorconfig
frontend/
  src/
    app/             App.jsx (shell and routing), navigation.js; main.jsx is the entry point
    features/        one folder per feature: assets, auth, dashboard, floor, readers, roles, users, audit, reports, alerts
    components/      shared UI (Modal, EmptyState, StatCard, Pagination, ...)
    api/  context/  hooks/  lib/  styles/
  e2e/               Playwright browser tests
  public/  .env.example  Dockerfile  Dockerfile.prod  nginx.conf  vite.config.js  package.json
README.md  render.yaml  .github/   (must stay at the root for GitHub and Render)
```

Full review and rationale: `backend/docs/architecture-review.md`; requirement-by-requirement audit with evidence: `backend/docs/audit-report.md`. `cd backend && make help` lists the common commands (setup, run, test, lint, ...).

## Develop without app containers

Python 3.12 matches the Docker images and CI. On Python 3.14 the pinned Celery 5.6 cannot use its default prefork pool, so the worker command below uses `--pool=solo` (fine for one worker process); Celery 5.7 supports 3.14 but needs `redis>=6`, which breaks idle WebSocket connections with `channels-redis` 4.3.

Use Python 3.12+ and Node 22.12+ (the assignment permits Python 3.11+, but this setup is tested on a newer interpreter). Start only the dependencies through Compose:

```sh
python3 backend/scripts/init_env.py
docker compose -f backend/compose.yaml up -d db redis mqtt
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
npm ci --prefix frontend
python3 backend/scripts/run_with_env.py .venv/bin/python manage.py migrate
python3 backend/scripts/run_with_env.py .venv/bin/python manage.py seed_demo
```

Run each process in its own terminal from the repository root:

```sh
python3 backend/scripts/run_with_env.py .venv/bin/python manage.py runserver 127.0.0.1:8000
npm run dev --prefix frontend -- --host 127.0.0.1
python3 backend/scripts/run_with_env.py .venv/bin/python manage.py mqtt_consumer
python3 backend/scripts/run_with_env.py .venv/bin/python simulator/reader_simulator.py
python3 backend/scripts/run_with_env.py .venv/bin/celery -A config worker --loglevel=info --concurrency=1 --pool=solo
python3 backend/scripts/run_with_env.py .venv/bin/celery -A config beat --loglevel=info --schedule=/tmp/trackpoint-celerybeat
```

`run_with_env.py` reads `backend/.env` and preserves explicitly supplied environment overrides. It does not execute its contents as shell code. Use unquoted `KEY=value` entries.

### Lightweight UI development

When Docker is unavailable, SQLite and an in-process channel layer can run the UI and API locally:

```sh
DB_ENGINE=sqlite IN_MEMORY_CHANNELS=true python3 backend/scripts/run_with_env.py .venv/bin/python manage.py migrate
DB_ENGINE=sqlite IN_MEMORY_CHANNELS=true python3 backend/scripts/run_with_env.py .venv/bin/python manage.py seed_demo
DB_ENGINE=sqlite IN_MEMORY_CHANNELS=true python3 backend/scripts/run_with_env.py .venv/bin/python manage.py runserver 127.0.0.1:8000
npm run dev --prefix frontend -- --host 127.0.0.1
```

This is an optional development fallback, **not the full RFID stack**. It has no MQTT broker or Celery worker, and its channel layer cannot deliver updates between separate processes. Manual actions in the backend still update the open dashboard through WebSockets. Use PostgreSQL and Redis for the complete multi-process workflow and row-locking guarantees.

To use a different backend port, start Django on that port and supply matching `API_PROXY` and `WS_PROXY` values to Vite:

```sh
API_PROXY=http://127.0.0.1:18000 WS_PROXY=ws://127.0.0.1:18000 npm run dev --prefix frontend -- --host 127.0.0.1
```

## Demo controls: live floor, simulator, rejected scans

- **Live floor** (sidebar): the three zones side by side with every tag. Tags that moved in the last 20 s pulse green; click a tag to follow it. A feed lists recent movements (`GET /api/zones/recent/`, zone-scoped).
- **Reader simulator** (Live floor, admins, when `SIMULATOR_CONTROLS=true`): choose a tag, a reader (= location) and a signal strength, then *Send scan*, or *Walk through zones* (Stores → Assembly → Dispatch). It publishes to the real MQTT broker (`POST /api/simulator/scan/`), so the normal consumer, deduplication and WebSocket path handle it. *Send invalid scan* sends a deliberately broken message instead. The flag is on in `backend/compose.yaml` and `render.yaml` and **off by default** elsewhere.
- **Rejected scans** (Live floor and Readers & zones, `infrastructure.manage`): every message the consumer refuses (bad RSSI, unknown tag or reader, topic mismatch, future/old/timezone-less timestamp, malformed JSON) is stored with its reason (last 500 kept) and listed with its raw payload. Rejected messages are never applied to assets.
- **Alert bell**: the header's top-right corner shows the unseen-asset count and links to Alerts; a toast announces new alerts.

The same controls exist on the command line (broker on localhost):

```sh
python3 backend/simulator/simulator_cli.py move TAG-0007 RDR-DISPATCH   # one tag, one reader
python3 backend/simulator/simulator_cli.py walk TAG-0007                # Stores -> Assembly -> Dispatch
python3 backend/simulator/simulator_cli.py invalid all --tag TAG-0007   # every kind of bad message
python3 backend/simulator/simulator_cli.py burst 200                    # load
```

## Architecture

```mermaid
flowchart LR
  SIM[Python reader simulator] -->|scans + 30s heartbeats| MQTT[Mosquitto]
  MQTT --> CON[MQTT management command]
  CON --> SVC[Transactional ingestion]
  SVC --> PG[(PostgreSQL)]
  SVC -->|on commit| REDIS[(Redis channel layer)]
  REDIS --> WS[Channels: authenticated scope groups]
  WS -->|refresh signal| UI[React dashboard]
  UI -->|token + scoped requests| API[Django REST API]
  API --> PG
  API --> REDIS
  BEAT[Celery Beat: 00:05 UTC] --> QUEUE[Redis task broker]
  QUEUE --> WORKER[Celery report worker]
  WORKER --> PG
  WORKER --> CSV[Local daily CSV artifact]
  API -->|scope-filtered CSV download| UI
```

Directory guide:

- `backend/tracking/models.py`: assets, scans, movements, permissions, roles, profiles, audit records, and reports.
- `backend/tracking/services/`: `ingestion.py` (transactional deduplication, movement detection, heartbeats, rejected scans) and `notifications.py` (live refresh signals).
- `backend/tracking/api/permissions.py`: action permissions, scope helpers, and denied-request audit handling.
- `backend/tracking/api/views/` and `api/serializers.py`: REST actions and input validation.
- `backend/tracking/realtime/consumers.py`: token authentication and scoped WebSocket subscriptions.
- `backend/tracking/tasks.py`: CSV generation and the daily Celery task.
- `frontend/src/app/`: shell, navigation and routing; `features/*`: one folder per screen; `api/client.js`: authenticated requests; `styles/main.css`: responsive layout.
- `backend/simulator/reader_simulator.py`: three moving virtual readers with duplicate scans and configurable failure.
- `backend/tracking/tests/`: domain, API, authorization, and WebSocket regression tests.
- `frontend/e2e/workflows.spec.js`: browser workflow tests.

## Behavior and decisions

### RFID and health

The simulator sends `{reader_id, tag_id, rssi, ts}` to `factory/{reader_id}/scans` and heartbeats to `factory/{reader_id}/status` every 30 seconds. Payload timestamps use ISO 8601 with a timezone. Reader IDs must match their MQTT topic. Unknown tags/readers and invalid payloads are rejected without stopping the consumer.

An asset row is locked during ingestion. Repeated tag/reader observations within 10 seconds of the last stored event do not create another `ScanEvent` or movement. A newer duplicate can update presence time. Older/equal timestamps cannot move an asset backward. A change of zone creates exactly one `Movement` in the same transaction. Very old events (over 24 hours) and timestamps more than 30 seconds in the future are rejected.

The simulator uses 47 of the 50 seeded tags; the last three deliberately remain unseen so alerts can be demonstrated. Reader health is computed at read time from the last received heartbeat, with a 90-second timeout. Unseen asset timing defaults to `UNSEEN_SECONDS` (600) and can be changed at runtime from the Readers & zones page (`PUT /api/settings/`, `infrastructure.manage`, 30 s – 7 days, audited). Acknowledged alerts remain visible with an acknowledged status; a fresh RFID scan clears the acknowledgement. All timeline and report timestamps are stored in UTC; the UI displays timeline timestamps in the browser’s local timezone.

RFID establishes where an asset was seen, not which person physically carried it. Manual movements record the authenticated user. `assigned_to` is a descriptive assignee, not an inferred mover.

### Access control

Each action maps to an explicit permission code. The database stores each role’s permissions and whether its scope is all zones or assigned zones. The seeded role matrix lives in `seed_demo.py`; runtime authorization checks permission data rather than role names. Missing endpoint permission declarations deny access.

Assets, alerts, readers, summaries, movements, and report rows are scoped in the backend. A checked-out asset retains its previous zone as custody, allowing a scoped operator to check it back into their zone. Unassigned assets without custody are available only to users with all-zone scope. Creating an asset in an assigned zone does not fabricate an RFID scan; presence is unknown until it is seen or manually moved.

A scoped user sees a movement only if **both non-null endpoints** are within their assigned zones. This conservative policy also applies to CSV reports: it omits cross-boundary movement rows rather than exposing another zone’s information. Access to an out-of-scope record returns 404; a denied action returns 403 and is audited. Missing/invalid authentication returns 401.

The dashboard obtains its menu and actions from `/api/me/`. WebSockets authenticate using the first message (the token is not included in the URL), join permitted zone groups, and send only invalidation signals. Permission and token validity are rechecked before each notification and on client keepalives. The UI fetches scoped data again and reconnects automatically; 15-second refreshes handle time-based health changes and temporary socket failures.

Super Admin is a protected recovery role; custom roles and other seeded roles can be edited. Users without `role.manage` cannot manage accounts with that privilege or assign privileged roles. Administrators cannot deactivate or change their own account through the team editor. Five failed logins lock an account until an authorized administrator unlocks it. Role/account changes invalidate that user’s token; forced password reset blocks business APIs until the password is changed. Login rotates the token, allowing one current token per user. Tokens are kept in browser session storage for this local demo.

Audit entries capture actor, action, target, time, client IP, and before/after values for management changes. Passwords and tokens are never copied into audit records. Automated scan history is retained in `ScanEvent` and `Movement`; it does not create a separate administrative audit entry for every read.

### Imports, reports, and local configuration

CSV imports are atomic and limited to 1,000 rows / 2 MB. Required headers: `name,tag_id,category`. Optional headers: `assigned_to,current_zone`. Zone values are numeric IDs shown under Readers & zones. See `backend/sample_data/assets.csv` for an example; the IDs assume a fresh seed. Duplicate tags or invalid rows reject the whole import and return a row number.

Celery Beat queues yesterday’s report at 00:05 UTC. The worker creates a CSV artifact under `backend/reports/` and records its availability. Downloads regenerate the requested date from currently authorized rows instead of serving the all-zone file, so role changes cannot expose another zone’s historical data. Reports are not immutable snapshots: later asset edits/deletions affect generated downloads. CSV cells beginning with spreadsheet formula characters are escaped.

The development stack uses Django’s Channels-aware dev server and Vite proxying; production uses `backend/compose.prod.yaml` (below).

## Live demo

- **Live URL:** https://trackpoint-df2v.onrender.com/
- **Repository:** https://github.com/smrutiranjan9364/Home-Assignment

| Username | Role | Scope | Password |
| --- | --- | --- | --- |
| `superadmin` | Super Admin | All zones | *(sent in the submission email)* |
| `plantadmin` | Plant Admin | All zones | same |
| `manager` | Zone Manager | Stores | same |
| `operator` | Operator | Assembly | same |
| `viewer` | Viewer | All zones | same |

The simulator runs continuously on the hosted stack, so the dashboard updates live.

**Rotating the demo password:** the seed only sets passwords when it creates a user. To rotate on Render, set `DEMO_PASSWORD` to the new value and add `RESET_DEMO_PASSWORDS=true`, let the service redeploy, then delete `RESET_DEMO_PASSWORDS` (it also clears lockouts).

## Production deployment

`backend/compose.prod.yaml` runs the same services as production would: **Nginx → Daphne (ASGI)**, Celery worker/beat, MQTT consumer, simulator, PostgreSQL, Redis, Mosquitto. The React app is built once and served by Nginx, which proxies `/api/` and `/ws/` (WebSocket upgrade) to Daphne. It is isolated from the dev stack and from any other Docker project: its own project name (`trackpoint-prod`), network and volumes, **one** published port (`WEB_PORT`, default 8080), no published database/Redis/MQTT ports, and no source bind mounts.

```sh
python3 backend/scripts/init_env.py           # once; then edit backend/.env for production (see below)
docker compose -f backend/compose.prod.yaml up --build -d
# open http://localhost:8080
docker compose -f backend/compose.prod.yaml down        # keep data
docker compose -f backend/compose.prod.yaml down -v     # also delete this stack's volumes
```

Set in `backend/.env` for a public deployment: `DJANGO_DEBUG=false`, `ALLOWED_HOSTS=<your-domain>,backend`, `CSRF_TRUSTED_ORIGINS=https://<your-domain>`, `CORS_ALLOWED_ORIGINS=https://<your-domain>`, strong `DJANGO_SECRET_KEY`/`POSTGRES_PASSWORD`/`DEMO_PASSWORD`. HTTPS is terminated by the platform or a VPS front layer (Caddy/certbot, Render, Railway, Fly); Nginx forwards `X-Forwarded-Proto` and Django trusts it, so cookies and CSRF behave correctly. WebSockets verify the `Origin` against `ALLOWED_HOSTS`.

Verified locally: Nginx serves the SPA, the API returns 401 without a token and 200 with one, a real browser session receives WebSocket `refresh` frames through Nginx, and all three readers report online from simulator heartbeats.

## Deploy on Render (free tier)

`render.yaml` is a Render Blueprint and `backend/Dockerfile.render` builds one container that runs **Nginx, Daphne, Mosquitto (loopback only), the MQTT consumer, the simulator, Celery worker and beat** under supervisord. Postgres and Redis (Key Value) are Render's free managed services. Render terminates HTTPS, so the live URL is `https://trackpoint-xxxx.onrender.com`.

1. Push this repository to GitHub.
2. Render dashboard → **New → Blueprint** → select the repo → Render reads `render.yaml`.
3. When prompted, enter **`DEMO_PASSWORD`** (the password for the five demo logins). `DJANGO_SECRET_KEY` is generated.
4. Apply. The first build takes several minutes; on start the container runs migrations and `seed_demo`.
5. Open the service URL and sign in as `superadmin`. Put the URL and password into the [Live demo](#live-demo) table.

Notes: the free web service sleeps after ~15 minutes without traffic, which also pauses the simulator. Before a review, open the URL (or point a free uptime monitor such as UptimeRobot at it every 5 minutes) so the dashboard is moving. The free Postgres instance expires after Render's free-tier period, so create the database close to the review date. Everything shares one container, which keeps it within the free tier but is not how you would scale it; `backend/compose.prod.yaml` is the multi-container layout.

Verified locally by building `backend/Dockerfile.render` and running it against throwaway Postgres and Redis containers: login, WebSocket refresh frames through Nginx, readers online and scans stored.

## Security hardening

| Area | Behaviour |
| --- | --- |
| Account lockout | 5 failed logins lock an account for `LOCKOUT_SECONDS` (default 900), after which it unlocks itself; an administrator can also unlock it. Bad attempts while locked do not extend the lock, so a stranger cannot keep someone locked out. |
| Throttling | Login: `THROTTLE_LOGIN` (default 10/min per client IP). Other requests: `THROTTLE_ANON` 60/min, `THROTTLE_USER` 600/min. Over the limit returns 429. |
| Client IP | `TRUSTED_PROXIES` is the number of reverse proxies in front of the app (Nginx = 1, Render + in-container Nginx = 2). Only that many right-most `X-Forwarded-For` hops are trusted, so a client cannot spoof its address in the audit log or evade throttling. `0` (default) uses the socket address. |
| Sessions | Tokens expire after `TOKEN_TTL_HOURS` (default 12); WebSockets apply the same rule. A forced password reset must use a different password. |
| Browser headers | Nginx sends CSP, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, and HSTS (when the request arrived over HTTPS). |
| API surface | JSON only when `DJANGO_DEBUG` is off (the HTML browsable API is development only). `DJANGO_DEBUG` defaults to off; `scripts/init_env.py` switches it on in your local `backend/.env`. |
| Data rules | `tag_id` accepts letters, numbers and `. : _ -` only (no spaces), up to 80 characters. |
| MQTT consumer | Uses a persistent session (`clean_session=False`, fixed client id) so scans published while it restarts are delivered afterwards. |
| WebSocket | Malformed or oversized frames close the socket with 4400; `redis` is pinned below 6 because `channels-redis` 4.3 dropped idle sockets with `redis` 8. |

## Known limitations

- TLS certificates come from the host platform or a front proxy (Caddy/certbot); `backend/compose.prod.yaml` itself serves plain HTTP.
- The production broker (`backend/compose.prod.yaml`) requires a username and password (`MQTT_USERNAME` / `MQTT_PASSWORD` in `backend/.env`, created by `init_env.py`) and publishes no host port. The development broker and the single-container Render broker are anonymous because they are reachable only from localhost / inside the container. Neither uses TLS; a broker exposed to the internet would need it.
- `backend/compose.prod.yaml` seeds demo accounts that share `DEMO_PASSWORD`; change them before exposing real data.
- Reports are generated as CSV only (no Excel) and stored on a single Docker volume; there is no object storage or retention policy.
- Reader health and unseen alerts are computed at read time; there is no push notification (email/SMS) for alerts.
- The simulator is the only data source; no real reader hardware or vendor protocol is integrated.
- Single-node design: one Daphne process and one Celery worker; scaling out would need sticky routing review and Redis sizing. API throttle counters live in process memory (use a shared cache to scale out).
- Session tokens expire after `TOKEN_TTL_HOURS` (default 12) and are delivered in an `HttpOnly`, `SameSite=Strict` cookie (`trackpoint_session`), so page scripts never see them; the SPA stores nothing in `localStorage`/`sessionStorage`. State-changing cookie requests must carry `X-Requested-With: TrackPoint` (CSRF defence). There is no refresh-token flow.
- The free Render web service sleeps after ~15 minutes idle (pausing the simulator); `.github/workflows/keepalive.yml` pings it every 10 minutes, which needs GitHub Actions enabled on the repository.
- RFID shows where a tag was seen, not who physically moved it; `assigned_to` is descriptive.

## API reference

All paths have a trailing slash. After logging in the browser session cookie is used; API clients may instead send `Authorization: Token <token>` (returned by login). JSON is the default request format; CSV imports use multipart form data. Lists of assets, movements, users, audit entries, and reports are paginated (default 10 per page; `page_size` up to 100). Responses include `count`, `page`, `page_size`, `total_pages`, `next`, `previous` and `results`; a page past the end returns the last page. `GET /api/assets/` also accepts `ordering` (`name`, `tag`, `category`, `zone`, `assigned_to`, `last_seen`, with an optional `-` prefix). Readers, zones, and roles return arrays.

| Method | Path | Permission / purpose |
| --- | --- | --- |
| POST | `/api/login/` | Public; username and password → token |
| GET | `/api/me/` | Current user, permissions, scope, zones |
| POST | `/api/me/` | Change password: `current_password`, `password` |
| POST | `/api/logout/` | Revoke token |
| GET | `/api/assets/` | `asset.view`; `search`, `zone`, `category`, `active`, `unseen`, `page` |
| POST | `/api/assets/` | `asset.create` |
| GET / PATCH / PUT | `/api/assets/{id}/` | `asset.view` / `asset.edit` |
| DELETE | `/api/assets/{id}/` | `asset.deactivate`; permanent removal including scan/movement history |
| POST | `/api/assets/{id}/deactivate/` | `asset.deactivate`; preserve history (used by UI) |
| POST | `/api/assets/{id}/move/` | `asset.move`; `{ "zone": id }` or `{ "zone": null }` |
| POST | `/api/assets/{id}/acknowledge/` | `alert.acknowledge` |
| GET | `/api/assets/{id}/movements/` | `asset.view`; scoped history |
| POST | `/api/assets/import/` | `asset.import`; file field `file` |
| GET | `/api/assets/{id}/label/` | `asset.view`; QR label PDF |
| GET | `/api/zones/hourly/` | `dashboard.view`; scoped movements per hour per zone, last 24 h |
| GET | `/api/zones/`, `/api/zones/summary/` | `dashboard.view`; scoped zones and live board |
| POST / PATCH / DELETE | `/api/zones/`, `/api/zones/{id}/` | `infrastructure.manage` |
| GET / PUT | `/api/settings/` | GET `dashboard.view`; PUT `infrastructure.manage` (`unseen_seconds`) |
| GET | `/api/readers/` | `dashboard.view`; computed online status |
| POST / PATCH / DELETE | `/api/readers/`, `/api/readers/{id}/` | `infrastructure.manage` |
| GET / POST / PATCH | `/api/users/`, `/api/users/{id}/` | `user.manage` |
| POST | `/api/users/{id}/controls/` | `user.manage`; action `unlock` or `force_reset` |
| GET | `/api/roles/` | `user.manage` or `role.manage` |
| POST / PATCH / DELETE | `/api/roles/`, `/api/roles/{id}/` | `role.manage` |
| GET | `/api/roles/catalog/` | `role.manage`; available permission codes |
| GET | `/api/audit/` | `audit.view`; filter `actor`, `action`, `target` |
| GET | `/api/reports/` | `report.download`; generated report dates |
| GET | `/api/reports/download/?day=YYYY-MM-DD` | `report.download`; scoped CSV, defaults to today UTC |
| WS | `/ws/dashboard/` | `dashboard.view`; first message `{ "token": "..." }` |

Use `active=all` when retrieving inactive assets or their history. Updating an asset’s metadata cannot bypass the dedicated movement action.

## Demo walkthrough

1. Sign in as `superadmin`. The overview shows three zones, 50 assets, reader health, and unseen alerts.
2. Let the simulator run. Open an asset to inspect RFID movements; use manual check-in to demonstrate the actor audit trail.
3. Import `backend/sample_data/assets.csv`. Edit an asset and deactivate it; its history remains available with the inactive filter.
4. Sign in as `manager` and `operator` in separate browser sessions. They see Stores and Assembly respectively. Try an administrator URL as `viewer` to see access denied.
5. Create a custom role, tick permissions, assign it to a new user, and complete that user’s required first-login password change.
6. Stop a single reader while the others keep sending:

   ```sh
   docker compose -f backend/compose.yaml stop simulator
   docker compose -f backend/compose.yaml run --rm simulator python -u reader_simulator.py --disable RDR-DISPATCH --disable-after 35
   ```

   Dispatch stops at 35 seconds and becomes offline 90 seconds after its last heartbeat. Other readers stay active. Stop this temporary simulator with Ctrl+C, then restore normal simulation with `docker compose -f backend/compose.yaml start simulator`.

7. Download today’s movement report. Generate a daily background report with the command above and check Scheduled reports.

## Verification

Fast backend tests without external services:

```sh
DJANGO_SECRET_KEY=local-tests-only DB_ENGINE=sqlite IN_MEMORY_CHANNELS=true backend/.venv/bin/python backend/manage.py test tracking
npm run build --prefix frontend
```

Browser workflow tests need the local frontend/API running and the seeded accounts. They create test assets and custom roles; use a development database. Chrome is the default browser. Alternatively install Playwright Chromium and set `PLAYWRIGHT_CHROMIUM_CHANNEL=chromium`.

```sh
npm test --prefix frontend
```

The implementation was verified with 94 backend tests (SQLite; one more runs against a real MQTT broker when `MQTT_TEST_HOST` is set, as in CI) and ten Chrome browser workflows (cookie session, threshold, a 390-pixel mobile viewport and a WebSocket push to the open Live floor), Django system/migration checks, and a Vite build. Frontend dependency audit reported zero vulnerabilities at verification time.

The full Docker Compose stack (dev `backend/compose.yaml` and `backend/compose.prod.yaml`) was run with real Postgres, Redis, Mosquitto, Celery and the simulator, in isolated Compose projects that did not touch other containers. The app is deployed on Render (see Live demo) and was checked there with all five roles, WebSocket updates and live simulator data. QR labels (`GET /api/assets/{id}/label/`), the hourly movement chart (`GET /api/zones/hourly/`) and a GitHub Actions CI workflow (`.github/workflows/ci.yml`, backend tests on SQLite plus frontend build) are included. The screen recording and submission email are still to be done by the author.
