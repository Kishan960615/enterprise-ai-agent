.PHONY: dev down format format-check lint typecheck test test-integration test-e2e migration-check openapi-check security-check build migrate seed

dev:
	docker compose up --build

down:
	docker compose down

format:
	cd backend && uv run ruff format .
	cd frontend && npm run format

format-check:
	cd backend && uv run ruff format --check .
	cd frontend && npm run format:check

lint:
	cd backend && uv run ruff check .
	cd frontend && npm run lint

typecheck:
	cd backend && uv run mypy src
	cd frontend && npm run typecheck

test:
	cd backend && uv run pytest tests/unit
	cd frontend && npm run test

test-integration:
	cd backend && uv run pytest tests/integration

test-e2e:
	cd frontend && npm run test:e2e

migration-check:
	cd backend && uv run alembic upgrade head

openapi-check:
	cd backend && uv run python scripts/export_openapi.py --check

security-check:
	cd backend && uv run pip-audit

build:
	docker compose build

migrate:
	docker compose run --rm api alembic upgrade head

seed:
	docker compose exec api python -m enterprise_agent.seed
