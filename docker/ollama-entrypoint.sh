#!/bin/sh
# Start Ollama, wait until CLI responds, pull default model, keep serving.
set -e
ollama serve &
pid=$!
i=0
while [ "$i" -lt 90 ]; do
  if ollama list >/dev/null 2>&1; then
    break
  fi
  i=$((i + 1))
  sleep 1
done
if ! ollama list >/dev/null 2>&1; then
  echo "Ollama did not become ready in time." >&2
  exit 1
fi
echo "Pulling gemma2:2b (first run may download model weights)..."
ollama pull gemma2:2b
echo "Model cached. Serving..."
wait "$pid"
