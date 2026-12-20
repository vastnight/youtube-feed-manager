.PHONY: install dev ollama backend frontend test lint typecheck gen-api build

install:
	cd backend && uv sync --frozen
	cd frontend && npm ci

# One command for local development: API on :8000, Vite on :5173.
# With a local model: make dev LOCAL=ollama (starts Ollama if needed and pulls the model;
# another model: make dev LOCAL=ollama OLLAMA_MODEL=gemma3:4b).
LOCAL ?=
OLLAMA_MODEL ?= qwen3:4b

dev:
ifeq ($(LOCAL),ollama)
	./scripts/ollama-up.sh $(OLLAMA_MODEL)
else ifneq ($(LOCAL),)
	$(error Unknown LOCAL=$(LOCAL); the only local runtime is ollama)
endif
	$(MAKE) -j2 backend frontend

ollama:
	./scripts/ollama-up.sh $(OLLAMA_MODEL)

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
