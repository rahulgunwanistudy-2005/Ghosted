# Ghosted developer commands. Every Python command runs through uv.
SHELL := /bin/bash
UV := env -u VIRTUAL_ENV uv run
API_PORT ?= 8010
LAB_PORT ?= 8100
PY_SRC := packages/engine/src services/api/src services/worker/src apps/lab/src evals/src

.PHONY: install lint fmt typecheck test test-all migrate check web-check dev evals evals-smoke

install:
	env -u VIRTUAL_ENV uv sync --all-packages --python 3.12
	$(UV) playwright install chromium
	@if [ -f apps/web/package.json ]; then cd apps/web && npm ci; fi

lint:
	$(UV) ruff check .
	$(UV) ruff format --check .

fmt:
	$(UV) ruff check --fix .
	$(UV) ruff format .

typecheck:
	$(UV) mypy $(PY_SRC)

# Unit and DB tests. Browser and live-model tests are opt-in: make test-all.
test:
	$(UV) pytest -q -m "not browser and not llm"

test-all:
	$(UV) pytest -q

migrate:
	$(UV) alembic upgrade head

web-check:
	@if [ -f apps/web/package.json ]; then cd apps/web && npm run check && npm run lint && npm run build; else echo "apps/web not present, skipping"; fi

check: lint typecheck test web-check

# API (with the embedded worker) on $(API_PORT), Northwind on $(LAB_PORT), web on 5173.
dev:
	@trap 'kill 0' EXIT; \
	GHOSTED_PUBLIC_BASE_URL=http://localhost:$(API_PORT) GHOSTED_PORT=$(API_PORT) $(UV) python -m ghosted_api & \
	GHOSTED_LAB_PORT=$(LAB_PORT) $(UV) python -m ghosted_lab & \
	if [ -f apps/web/package.json ]; then (cd apps/web && npm run dev) & fi; \
	wait

evals:
	$(UV) python -m ghosted_evals all

evals-smoke:
	$(UV) python -m ghosted_evals smoke
