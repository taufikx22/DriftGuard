# DriftGuard Makefile (works with GNU make; on Windows PowerShell run the underlying commands directly)
.PHONY: install test lint typecheck eval-smoke eval-compare seed api frontend-build docker-up docker-down clean

install:
	uv sync --extra dev

test:
	uv run pytest --cov=driftguard --cov-report=term-missing

lint:
	uv run ruff check src tests scripts
	uv run ruff format --check src tests scripts

typecheck:
	uv run mypy src/driftguard

eval-smoke:
	uv run python -m driftguard run --dataset evals/datasets/smoke.jsonl --system baseline_v17

eval-compare:
	uv run python -m driftguard compare --dataset evals/datasets/smoke.jsonl --baseline baseline_v17 --candidate healthy_v18 --policy configs/policies/release_policy.yaml

seed:
	uv run python scripts/seed_db.py

api:
	uv run uvicorn driftguard.api.app:create_app --factory --host 0.0.0.0 --port 8000 --reload

frontend-build:
	cd frontend && npm ci && npm run build

docker-up:
	docker compose up --build -d

docker-down:
	docker compose down

clean:
	rm -rf .driftguard .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage
