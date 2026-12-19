.PHONY: backend-install backend-test backend-lint backend-audit frontend-install frontend-test frontend-build dev

backend-install:
	uv sync --project backend --group dev

backend-test:
	uv run --project backend --no-sync pytest backend/tests -q

backend-lint:
	uv run --project backend --no-sync ruff check backend/src backend/tests

backend-audit:
	uv run --project backend --no-sync pip-audit

frontend-install:
	npm --prefix frontend ci

frontend-test:
	npm --prefix frontend run test

frontend-build:
	npm --prefix frontend run typecheck
	npm --prefix frontend run build

dev:
	uv run --project backend --no-sync alembic -c backend/alembic.ini upgrade head
	uv run --project backend --no-sync uvicorn chatbot.main:app --reload --reload-dir backend/src --reload-include "*.yml" --port 8000 --no-access-log
