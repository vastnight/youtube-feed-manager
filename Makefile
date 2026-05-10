.PHONY: install dev backend frontend test lint typecheck gen-api build

install:
	cd backend && uv sync --frozen
	cd frontend && pnpm install --frozen-lockfile

# One command for local development: API on :8000, Vite on :5173.
dev:
	$(MAKE) -j2 backend frontend

backend:
	cd backend && uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

frontend:
	cd frontend && pnpm dev

test:
	cd backend && uv run pytest
	cd frontend && pnpm test

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .

typecheck:
	cd backend && uv run mypy app
	cd frontend && pnpm typecheck

gen-api:
	cd frontend && pnpm gen:api

# Production-style: the API serves the built frontend on :8000.
build:
	cd frontend && pnpm build
