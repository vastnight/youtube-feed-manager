#!/usr/bin/env bash
# Makes sure Ollama is running and the local model is pulled (used by `make dev LOCAL=ollama`).
set -euo pipefail
MODEL="${1:-qwen3:4b}"
URL="${SUBFEED_OLLAMA_URL:-http://127.0.0.1:11434}"

if ! command -v ollama >/dev/null; then
  echo "Ollama is not installed. Install it with:" >&2
  echo "  curl -fsSL https://ollama.com/install.sh | sh" >&2
  exit 1
fi

if ! curl -fsS "$URL/api/tags" >/dev/null 2>&1; then
  echo "Starting ollama serve (log: /tmp/ollama.log)..."
  nohup ollama serve >/tmp/ollama.log 2>&1 &
  for _ in $(seq 1 30); do
    curl -fsS "$URL/api/tags" >/dev/null 2>&1 && break
    sleep 0.5
  done
  curl -fsS "$URL/api/tags" >/dev/null 2>&1 || { echo "Ollama did not start, see /tmp/ollama.log" >&2; exit 1; }
fi

ollama pull "$MODEL"
echo "Ollama ready with $MODEL. In Settings, pick 'Local model only' or turn on the local fallback."
