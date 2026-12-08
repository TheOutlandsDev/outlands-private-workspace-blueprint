#!/bin/sh
set -eu
: "${OLLAMA_BIN:=/Applications/Ollama.app/Contents/Resources/ollama}"
: "${OLLAMA_MODELS:=$HOME/.ollama/models}"
if curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
  printf '%s\n' 'Ollama is already running. Verify its bind address and cloud settings separately.'
  exit 0
fi
if [ ! -x "$OLLAMA_BIN" ]; then
  echo 'Set OLLAMA_BIN to the native Ollama executable.' >&2
  exit 1
fi
mkdir -p "$OLLAMA_MODELS"
export OLLAMA_MODELS OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1
exec "$OLLAMA_BIN" serve
