.PHONY: install dev backend frontend test lint typecheck gen-api build

install:
	cd backend && uv sync --frozen
	cd frontend && npm ci

# One command for local development: API on :8000, Vite on :5173.
dev:
	$(MAKE) -j2 backend frontend

backend:
	cd backend && uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

frontend:
	cd frontend && npm run dev

test:
	cd backend && uv run pytest
	cd frontend && npm test

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .

typecheck:
	cd backend && uv run mypy app
	cd frontend && npm run typecheck

gen-api:
	cd frontend && npm run gen:api

# Production-style: the API serves the built frontend on :8000.
build:
	cd frontend && npm run build
