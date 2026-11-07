# Developer shortcuts. Podman users: make COMPOSE="podman compose" services
COMPOSE ?= docker compose
CONTAINER ?= $(shell command -v podman || command -v docker)
PY := backend/.venv/bin/python

.PHONY: run services services-down install migrate api worker web test e2e lint audit zap lock gen-api admin seed

run:                 ## Start API + worker + web app (python run.py)
	python3 run.py

services:            ## Start local PostgreSQL + Redis
	$(COMPOSE) -f compose.dev.yaml up -d

services-down:
	$(COMPOSE) -f compose.dev.yaml down

install:             ## Create the backend venv and install both apps
	python3 -m venv backend/.venv
	$(PY) -m pip install -e "backend[dev]"
	cd frontend && npm ci

migrate:             ## Apply database migrations
	cd backend && .venv/bin/alembic upgrade head

admin:               ## Create the first System Admin (prompts for a password)
	cd backend && .venv/bin/python -m app.cli create-admin --username admin

worker:              ## Run the scheduler (opens/closes elections on time)
	cd backend && .venv/bin/python -m app.worker

api:                 ## Run the API with auto-reload on :8000
	cd backend && .venv/bin/uvicorn app.asgi:app --reload --port 8000

web:                 ## Run the web app on :3000 (proxies /api to :8000)
	cd frontend && npm run dev

test:                ## Backend test suite (needs the mauvote_test database)
	cd backend && .venv/bin/pytest

e2e:                 ## Browser tests on the production build (own DB mauvote_e2e, ports 8100/3100)
	cd frontend && npm run test:e2e

lint:
	cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy app
	cd frontend && npm run lint && npm run typecheck

audit:               ## Known vulnerabilities in dependencies
	cd backend && .venv/bin/pip-audit --skip-editable
	cd frontend && npm audit --omit=dev --audit-level=high

zap:                 ## OWASP ZAP passive baseline scan of the running app (python3 run.py first)
	$(CONTAINER) run --rm --network=host -v $(CURDIR)/.zap:/zap/wrk:Z ghcr.io/zaproxy/zaproxy:stable \
		zap-baseline.py -t http://localhost:3000 -c rules.tsv

seed:                ## Demo election with 30 voters (codes in backend/demo-voting-codes.csv)
	cd backend && .venv/bin/python -m app.cli seed-demo --voters 30

lock:                ## Refresh frontend/package-lock.json after changing frontend dependencies
	@# Older local npm versions drop optional entries (@emnapi/*) that npm ci in Docker and CI
	@# requires, so the lock is regenerated with the npm in the node image.
	tmp=$$(mktemp -d) && cp frontend/package.json frontend/package-lock.json $$tmp/ && \
	$(CONTAINER) run --rm -v $$tmp:/work:Z -w /work docker.io/library/node:24-alpine \
		npm install --package-lock-only --ignore-scripts --no-audit --no-fund && \
	cp $$tmp/package-lock.json frontend/

gen-api:             ## Regenerate frontend API types from the backend schema
	cd frontend && npm run gen:api
