#!/bin/bash
# Start HDub Bets (if it isn't already running) and open it in your browser.
# Usage: ./run.sh
set -euo pipefail
cd "$(dirname "$0")"

# Port: read HDUB_PORT from .env if present, else 8765.
PORT=8765
if [ -f .env ]; then
  ENV_PORT=$(grep -E '^HDUB_PORT=' .env | tail -1 | cut -d= -f2 | tr -d '[:space:]"' || true)
  [ -n "${ENV_PORT:-}" ] && PORT="$ENV_PORT"
fi
URL="http://127.0.0.1:${PORT}"

# Find uv (installed to ~/.local/bin by its installer).
UV="$(command -v uv || true)"
[ -z "$UV" ] && [ -x "$HOME/.local/bin/uv" ] && UV="$HOME/.local/bin/uv"
if [ -z "$UV" ]; then
  echo "uv is not installed. See README.md → Setup."
  exit 1
fi

# Already running? Just open the browser.
if curl -fs "${URL}/health" 2>/dev/null | grep -q hdub-bets; then
  echo "HDub Bets is already running → opening ${URL}"
  open "$URL"
  exit 0
fi

# Open the browser once the server answers (runs in the background).
(
  for _ in $(seq 1 60); do
    if curl -fs "${URL}/health" >/dev/null 2>&1; then open "$URL"; exit 0; fi
    sleep 0.5
  done
) &

echo "Starting HDub Bets at ${URL}  (press Ctrl+C or close this window to stop)"
# 127.0.0.1 = only this Mac can connect.
exec "$UV" run uvicorn app.main:app --host 127.0.0.1 --port "$PORT"
