# Developer shortcuts. Run from backend/ (e.g. `make test`).
PY ?= .venv/bin/python
SQLITE = DB_ENGINE=sqlite IN_MEMORY_CHANNELS=true

.PHONY: help setup env migrate seed run test lint format up down

help:  ## Show this help
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

setup:  ## Create the virtualenv and install dependencies
	python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt

env:  ## Create backend/.env and frontend/.env with random local secrets
	python3 scripts/init_env.py

migrate:  ## Apply migrations (SQLite, no Docker needed)
	$(SQLITE) python3 scripts/run_with_env.py $(PY) manage.py migrate

seed:  ## Create demo users, zones, readers and assets
	$(SQLITE) python3 scripts/run_with_env.py $(PY) manage.py seed_demo

run:  ## Start the API on http://127.0.0.1:8000 (SQLite)
	$(SQLITE) python3 scripts/run_with_env.py $(PY) manage.py runserver 127.0.0.1:8000

test:  ## Run the backend test suite
	DJANGO_SECRET_KEY=local-tests-only $(SQLITE) $(PY) manage.py test tracking

lint:  ## Static checks
	.venv/bin/ruff check .

format:  ## Auto-format
	.venv/bin/ruff format .

up:  ## Start the full dev stack in Docker
	docker compose -f compose.yaml up --build

down:  ## Stop the Docker stack
	docker compose -f compose.yaml down
