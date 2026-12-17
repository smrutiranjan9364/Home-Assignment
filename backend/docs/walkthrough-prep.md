# TrackPoint: Walkthrough Prep

## What the project is for

**TrackPoint** is an RFID asset tracker for a factory. It answers: *where is each piece of equipment right now, where has it been, and what has gone missing?*

The problem: tools, machines and parts move between areas (Stores, Shop Floor, Dispatch). Without tracking, people lose time searching for them, and nobody knows when something has gone missing or who is allowed to see what.

How it solves it:

1. Each asset carries an RFID tag. Readers placed in each zone scan tags as they pass. (Here, a Python **simulator** plays the role of three readers and publishes over MQTT.)
2. The backend receives each scan, removes duplicate reads, and records a **Movement** when an asset changes zone.
3. A live **dashboard** (React, updated over WebSockets) shows zones, assets, reader health, and **unseen alerts** for assets not scanned within a set time (default 10 minutes).
4. **Role-based access** controls what each person sees and does. A Zone Manager sees only their zone; a Viewer can look but not change anything. Permissions are stored as data, not hard-coded to role names.
5. Management features: CSV import of assets, manual check-in/out, QR labels (PDF), movement-per-hour chart, a daily CSV report (Celery job at 00:05 UTC), and an audit log of management changes.

Important limit to state honestly: RFID shows where a tag was *seen*, not *who* moved it.

## Architecture in one line

Simulator → MQTT (Mosquitto) → consumer command → transactional ingestion → PostgreSQL → Redis channel layer → Channels WebSocket → React dashboard. Celery worker and beat generate daily reports.

| Part | Technology |
| --- | --- |
| Backend API | Django, Django REST Framework |
| Realtime | Django Channels, Redis |
| Background jobs | Celery worker and beat |
| Messaging | MQTT (Mosquitto) |
| Database | PostgreSQL (SQLite for light local dev) |
| Frontend | React, Vite |
| Deploy | Docker Compose locally, Render (single container) live |

Live: https://trackpoint-df2v.onrender.com/
Repo: https://github.com/smrutiranjan9364/Home-Assignment

## Roles in the demo

| User | Role | Scope |
| --- | --- | --- |
| superadmin | Super Admin | All zones |
| plantadmin | Plant Admin | All zones |
| manager | Zone Manager | Stores |
| operator | Operator | Shop Floor |
| viewer | Viewer | All zones, read-only |

## Before the call

- [ ] Open the live URL and log in as `superadmin`; confirm the dashboard is moving (free tier sleeps and pauses the simulator).
- [ ] Local setup works: `docker compose -f backend/compose.yaml up --build` (or the SQLite fallback in the README).
- [ ] Tabs open: Render dashboard (Deploys, Logs, Env), GitHub repo and Actions, build-log.md.
- [ ] Editor and terminal open in the repo.
- [ ] Remove the stale README line saying the screen recording and submission email are still to be done.

## Code tour (about 30 min), follow the data

1. `backend/simulator/reader_simulator.py`: publishes scans and 30 s heartbeats.
2. `backend/tracking/management/commands/mqtt_consumer.py`: persistent MQTT session so no scans are lost on restart.
3. `backend/tracking/services.py`: **core logic**.
   - `ingest_scan` locks the asset row.
   - Dedup window of 10 s (line 65).
   - Rejects stale, very old, and future timestamps.
   - One `Movement` per zone change, in the same transaction.
   - `notify()` fires on commit.
4. `backend/tracking/consumers.py`: WebSocket auth by first message, scoped groups, sends only "refresh" signals.
5. `backend/tracking/permissions.py` and `views.py`: permission codes from the database; missing declaration means deny; out of scope returns 404, denied returns 403 (audited), no auth returns 401.
6. `backend/tracking/tasks.py`: daily CSV report.
7. `frontend/src/main.jsx`: menu and actions come from `/api/me/`.

Design choices to be ready to explain:
- Row locking prevents two scans racing on the same asset.
- A scoped user sees a movement only if both endpoints are in their zones (conservative, also applies to CSV).
- Token is an HttpOnly SameSite=Strict cookie, with an `X-Requested-With` header as CSRF defence.
- `redis<6` is pinned because `channels-redis` 4.3 drops idle sockets with newer redis.
- `TRUSTED_PROXIES=4` counts the proxy hops so the real client IP is used for audit and throttling.

## Deployment tour (about 15 min)

- `render.yaml`: Blueprint with one web service, free Postgres, free Key Value.
- `backend/Dockerfile.render` and `backend/infra/render/supervisord.conf`: Nginx, Daphne, Mosquitto, consumer, simulator, Celery worker and beat in one container. Say plainly this is a free-tier trade-off; `backend/compose.prod.yaml` is the multi-container layout.
- `backend/infra/render/start.sh`: migrate and seed on boot.
- `.github/workflows/ci.yml`: checks, tests and frontend build on every push. `keepalive.yml` pings the app every 10 min.
- Show the Render build log and runtime logs, and where a failure would appear.

## Build log (about 10 min)

`backend/docs/build-log.md` records the scope, the AI assistance (Codex built the first version, Claude Code did QA and fixes), the prompts used, and the QA findings. Be upfront about AI use and be able to explain every part in your own words.

## The live change

Flow: edit, run tests, see it locally, commit, push, watch CI and the Render deploy (takes several minutes; show it locally while it builds), then show it on the live URL.

Test command:

```sh
DJANGO_SECRET_KEY=local-tests-only DB_ENGINE=sqlite IN_MEMORY_CHANNELS=true .venv/bin/python backend/manage.py test tracking
```

Likely requests and where to make them:

| Ask | Where |
| --- | --- |
| Change dedup window (10 s) | `backend/tracking/services.py:65` |
| Change unseen default (600 s) | `UNSEEN_SECONDS` in `render.yaml` or `backend/.env` |
| Heartbeat timeout (90 s) | reader health logic in the backend |
| Add or change a field or filter in the assets API | `serializers.py`, `views.py` |
| Change a role's permissions | `seed_demo.py` |
| Change UI text, colour or column | `frontend/src/main.jsx`, `styles.css` |
| Page size or throttle | `pagination.py`, env `THROTTLE_*` |

## Questions to expect, with answers

**1. What happens with a duplicate scan, or one with an older timestamp?**
Handled in `ingest_scan` (`backend/tracking/services.py`), in this order:
- **Invalid input** (bad payload, topic/reader mismatch, bad RSSI, timestamp without timezone, more than 30 s in the future, older than 24 h) raises an error. The consumer logs it and carries on.
- **Stale:** if `ts <= asset.last_seen`, it returns `"stale"` and changes nothing. An asset can never move backward in time, even if MQTT delivers messages out of order.
- **Duplicate:** if the same asset and same reader produced an event less than 10 s earlier, it returns `"duplicate"`. No new `ScanEvent` or `Movement` is created. It only refreshes `last_seen` and clears any alert acknowledgement, so the asset still counts as present.
- **Accepted:** otherwise it creates a `ScanEvent`. If the reader's zone differs from the asset's current zone, it creates exactly one `Movement`. It then updates the asset and sends a WebSocket notification.

**2. How do you stop two scans for the same asset racing?**
`ingest_scan` is wrapped in `@transaction.atomic` and loads the asset with `select_for_update()`. That takes a row lock in PostgreSQL, so two scans for the same asset run one after the other, even from separate consumer processes. The second one re-reads the updated `last_seen`, so it is correctly seen as stale or duplicate and can't create a second movement. Asset edits and manual moves lock the same row, so they can't overwrite a scan either. The notification is sent with `transaction.on_commit`, so clients never hear about data that isn't committed yet. Limit: SQLite ignores row locks, which is why the README says to use PostgreSQL for the full guarantees.

**3. How is zone scoping enforced across API, WebSocket and CSV?**
Scope is decided on the backend, never by the UI. `zone_ids(user)` in `backend/tracking/permissions.py` returns `None` for all-zone roles, or the user's assigned zone IDs.
- **API:** every query goes through `scoped_assets` or `scoped_movements`. An out-of-scope record returns 404, and a denied action returns 403 and is written to the audit log. A checked-out asset keeps its previous zone as custody, so the right operator can still check it back in.
- **Movements:** a scoped user sees a movement only if both ends (from and to zone) are in their zones. This is conservative and means no information leaks about other zones.
- **CSV:** the report download uses the same `scoped_movements` filter (`views.py`, around line 747). It regenerates the file from the user's current permissions instead of serving the stored all-zone file, so a role change can't expose old data. Cells that start with formula characters are escaped.
- **WebSocket:** the token is sent in the first message, not the URL. The user joins only their permitted zone groups. The server sends only a "refresh" signal with no data, and the client refetches through the scoped API. Permission and token validity are rechecked before each notification and on client keepalives.

**4. How would this scale past one container?**
The live Render setup runs everything in one container to fit the free tier. `backend/compose.prod.yaml` already splits it into separate services. To scale further:
- Run the web tier (Daphne) as several replicas behind a load balancer. Redis already carries channel-layer messages between them. WebSockets need the proxy to handle upgrades.
- Run the MQTT consumer, Celery worker and beat as separate services. Beat must stay at exactly one instance. Row locks keep multiple consumers safe. For several consumers, use shared subscriptions or a broker that supports them.
- Move throttle counters to a shared cache (Redis), because they are in process memory now.
- Use managed Postgres and Redis, and store reports in object storage instead of a single volume.
- Give the broker credentials and TLS, and put a CDN or proxy in front of the static frontend.

**5. What is insecure or limited?**
- The MQTT broker allows anonymous clients. It is reachable only inside the Compose network or container, but a public broker would need credentials and TLS.
- Throttle counters are in process memory, so limits are per process.
- The simulator is the only data source. No real reader hardware or vendor protocol is integrated.
- CSV is the only report format, stored on one volume with no retention policy.
- Alerts are computed at read time with no push notification (email or SMS).
- Demo accounts share one password (`DEMO_PASSWORD`).
- Single node: one Daphne process and one Celery worker.
- No refresh-token flow. Tokens expire after 12 hours.
- RFID shows where a tag was seen, not who moved it.
