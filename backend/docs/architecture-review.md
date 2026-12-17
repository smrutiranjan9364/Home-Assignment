# Architecture review and restructure

Scope: the whole repository (Django/DRF/Channels/Celery backend, React/Vite frontend, Docker/Render deployment).
Method: every change was verified by the 74 backend tests, 9 Chrome browser tests, `ruff`, a Vite build and `docker compose config`. No behavior was changed.

## 1. Stack and architecture (as found)

| Layer | Technology |
|---|---|
| API | Django 5.2, Django REST Framework, cookie/token session auth |
| Realtime | Django Channels (WebSocket), Redis channel layer |
| Ingestion | MQTT (Mosquitto) -> `mqtt_consumer` management command -> transactional ingest service |
| Background | Celery worker + beat (daily CSV report) |
| Data | PostgreSQL (SQLite for tests/light dev) |
| UI | React 19, React Router, Vite, plain CSS, Playwright |
| Deploy | Compose (dev, prod-style), single-container Render blueprint |

## 2. Problems found

### Structure
1. Repo root mixed application code, deployment files, scripts, a Python config and two docs; one shared `.env` served both apps.
2. Backend app was a flat folder: HTTP, WebSocket, business logic, utilities and a 892-line test file side by side.
3. `views.py` was 891 lines holding ten unrelated resources.
4. `services.py` mixed ingestion rules with channel-layer notification code.
5. API routes were declared in the project `config/urls.py` instead of next to the views that own them.
6. Frontend was split by file *type* (`pages/`, `components/`) so one feature was spread over several folders; `App.jsx` also held the navigation table.
7. `hooks.js` mixed a data-fetching hook with a localStorage-backed store.

### Naming
8. `tracking/config.py` next to the Django project package `config/` (two different "config" meanings).
9. Generic or unclear names: `local.py`, `control.py`, `simulator.py` (two different scripts), `Empty`, `Stat`, `Guard`, `SortTh`, `ErrorBox`, `Floor`, `Team`, `Overview`, `context.js`, `sample-assets.csv`, `BUILD_LOG.md`.
10. Upper-case, underscore doc names (`WALKTHROUGH_PREP.md`).

### Duplicates / hygiene
11. `infra/nginx.conf` was byte-identical to `frontend/nginx.conf` (and unused).
12. Root `.venv` and `.ruff_cache` lived in the repo root; `.gitignore` did not cover `.env.*` or frontend env files.
13. No dev dependency file, no task runner, no editorconfig, CI did not lint.

### Security / performance observations (no action needed, noted for the reviewer)
- Good: secret key is mandatory, DEBUG defaults to off, secure cookies when not debugging, proxy-aware client IP, HttpOnly session cookie, scoped permissions, audited writes, rate-limited login/lockout.
- Watch: `main.css` is one 2.9k-line file (works, but hard to maintain); the single `settings.py` is env-driven (acceptable under 12-factor, but a `base/dev/prod` split would be the next step if environments diverge).

## 3. Structure: before -> after

### Before
```
.env  .env.example  pyproject.toml  compose*.yaml  Dockerfile.render  sample-assets.csv
BUILD_LOG.md  WALKTHROUGH_PREP.md  README.md  render.yaml
scripts/  simulator/  infra/
backend/{config, tracking/{models, views.py, serializers, services, permissions, consumers, tests.py, ...}}
frontend/{src/{App.jsx, api.js, hooks.js, utils.js, context.js, components/, pages/}, tests/}
```

### After
```
backend/
  config/                project: settings, root urls, asgi, celery
  tracking/
    api/                 views/ (auth, assets, zones, users_roles, audit_reports, simulator, base),
                         serializers, permissions, authentication, pagination, urls
    realtime/            consumers
    services/            ingestion, notifications, labels, runtime_settings
    management/commands/ mqtt_consumer, seed_demo
    migrations/ models.py tasks.py
    tests/               base, test_api, test_security, test_realtime, test_domain,
                         test_runtime_settings, test_rejected_scans, test_simulator
  simulator/             reader_simulator.py, simulator_cli.py, Dockerfile
  scripts/               init_env.py, run_with_env.py
  infra/                 mosquitto*.conf, render/ (single-container deploy)
  sample_data/  docs/    Dockerfile  compose.yaml  compose.prod.yaml  Dockerfile.render
  .env(.example)  requirements.txt  requirements-dev.txt  pyproject.toml  Makefile  .editorconfig
frontend/
  src/
    app/                 App.jsx (shell, routing), navigation.js
    features/            assets, auth, dashboard, floor, readers, roles, users, audit, reports, alerts
    components/          shared UI only
    api/  context/  hooks/  lib/  styles/
  e2e/                   Playwright specs
  .env(.example)  Dockerfile  Dockerfile.prod  nginx.conf  vite.config.js  .editorconfig
README.md  render.yaml  .github/       (must stay at root for GitHub / Render)
```

## 4. File-by-file movements

### Backend
| From | To |
|---|---|
| `.env`, `.env.example` | `backend/.env`, `backend/.env.example` (+ new `frontend/.env*`) |
| `scripts/*`, `simulator/*`, `pyproject.toml`, `compose*.yaml`, `Dockerfile.render` | `backend/...` |
| `infra/mosquitto*.conf`, `infra/render/` | `backend/infra/...` |
| `tracking/authentication.py`, `permissions.py`, `pagination.py`, `serializers.py` | `tracking/api/` |
| `tracking/views.py` | `tracking/api/views/{auth,base,assets,zones,users_roles,audit_reports,simulator}.py` |
| router in `config/urls.py` | `tracking/api/urls.py` |
| `tracking/consumers.py` | `tracking/realtime/consumers.py` |
| `tracking/services.py` | `tracking/services/{ingestion,notifications}.py` |
| `tracking/labels.py`, `tracking/config.py` | `tracking/services/labels.py`, `tracking/services/runtime_settings.py` |
| `tracking/tests.py` | `tracking/tests/` (7 modules + shared `base.py`) |

### Frontend
| From | To |
|---|---|
| `pages/Assets, AssetDetail` + `components/AssetForm, ImportForm` | `features/assets/` |
| `pages/Login, PasswordReset` | `features/auth/` |
| `pages/Dashboard` + `components/HourlyChart` | `features/dashboard/` |
| `pages/LiveFloor` + `components/SimulatorPanel` | `features/floor/` |
| `pages/Readers` + `components/UnseenSetting` | `features/readers/` |
| `pages/Roles`, `TeamMembers`, `Audit`, `Reports`, `Alerts` | `features/{roles,users,audit,reports,alerts}/` |
| `api.js`, `context.js`, `hooks.js`, `utils.js`, `styles.css` | `api/client.js`, `context/AppContext.js`, `hooks/`, `lib/utils.js`, `styles/main.css` |
| `App.jsx` | `app/App.jsx` (+ `app/navigation.js` extracted) |
| `tests/` | `e2e/` |

## 5. Renames

| Old | New | Reason |
|---|---|---|
| `tracking/config.py` | `services/runtime_settings.py` | clashed with project `config/` |
| `views/access.py`, `views/monitoring.py` | `users_roles.py`, `audit_reports.py` | say what they contain |
| `scripts/local.py` | `run_with_env.py` | describes behavior |
| `simulator/simulator.py`, `control.py` | `reader_simulator.py`, `simulator_cli.py` | long-running process vs CLI |
| `sample-assets.csv` | `sample_data/assets.csv` | data lives in a data folder |
| `BUILD_LOG.md`, `WALKTHROUGH_PREP.md` | `docs/build-log.md`, `docs/walkthrough-prep.md` | consistent doc naming |
| `Empty`, `ErrorBox`, `Stat`, `SortTh`, `Guard` | `EmptyState`, `ErrorMessage`, `StatCard`, `SortableHeader`, `RouteGuard` | intention-revealing |
| `Floor`, `Overview`, `Team`, ... pages | `LiveFloorPage`, `DashboardPage`, `TeamMembersPage`, ... | page vs component clarity |
| `context.js` | `AppContext.js` | what it exports |
| `hooks.js` | `hooks/{useData,usePageSize}.js` + barrel | one hook per file |

REST endpoint names (`/api/assets/`, `/api/rejected-scans/`, `/api/me/`) and model names already follow standard plural-resource and PascalCase conventions and were left unchanged to avoid breaking clients.

## 6. Merged / removed
- Removed `infra/nginx.conf` (identical duplicate of `frontend/nginx.conf`).
- Removed the root `.venv` and `.ruff_cache`; the environment now lives in `backend/.venv`.
- Split (not merged): `views.py`, `services.py`, `tests.py`, `hooks.js`, `App.jsx` navigation.

## 7. Purpose of each important folder

| Folder | Purpose |
|---|---|
| `backend/config` | Django project wiring only: settings, ASGI/WSGI, Celery app, mount of `/api/`. |
| `backend/tracking/api` | HTTP boundary: parsing, permissions, serialization. No business rules. |
| `backend/tracking/services` | Business logic that does not depend on HTTP (ingestion, notifications, labels, runtime settings). |
| `backend/tracking/realtime` | WebSocket transport. |
| `backend/tracking/management` | CLI entry points (MQTT consumer, demo seed). |
| `backend/simulator` | Demo tooling that publishes MQTT scans; separate image. |
| `backend/infra` | Broker and single-container deployment configuration. |
| `backend/scripts` | Developer helpers (env creation, running a command with the env). |
| `frontend/src/app` | Application shell and routing. |
| `frontend/src/features` | Vertical slices: each screen with its own components. |
| `frontend/src/components` | UI shared across features only. |
| `frontend/src/api, context, hooks, lib, styles` | Cross-cutting client code. |
| `frontend/e2e` | Browser-level workflow tests. |

## 8. Remaining recommendations (deliberately not done)
1. Split `styles/main.css` per feature (CSS Modules or `features/*/*.css`). Skipped: the cascade is order-dependent and a mechanical split risks visual regressions without screenshot tests.
2. Split `config/settings.py` into `base/dev/prod` if environments diverge further.
3. Add TypeScript (or JSDoc types) and ESLint to the frontend.
4. Move the Render single-container files out of `backend/` if a third service ever appears.
5. Add a pre-commit hook for `ruff` and `prettier`.
