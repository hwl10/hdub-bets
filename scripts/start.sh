#!/bin/bash
# Start HDub Bets in the background (no Terminal window) if it isn't running,
# then open it in Safari. Closing every dashboard tab stops it. Log: data/server.log
cd "$(dirname "$0")/.."

PORT=8765
if [ -f .env ]; then
  ENV_PORT=$(grep -E '^HDUB_PORT=' .env | tail -1 | cut -d= -f2 | tr -d '[:space:]"' || true)
  [ -n "${ENV_PORT:-}" ] && PORT="$ENV_PORT"
fi
URL="http://127.0.0.1:${PORT}"

UV="$(command -v uv || true)"
[ -z "$UV" ] && [ -x "$HOME/.local/bin/uv" ] && UV="$HOME/.local/bin/uv"
[ -z "$UV" ] && { echo "uv is not installed. See README.md → Setup."; exit 1; }

if ! curl -fs "${URL}/health" 2>/dev/null | grep -q hdub-bets; then
  mkdir -p data
  # 127.0.0.1 = only this Mac can connect.
  # Auto-stop: the server quits on its own once the last dashboard tab is closed.
  HDUB_AUTO_STOP=true nohup "$UV" run uvicorn app.main:app --host 127.0.0.1 --port "$PORT" \
    > data/server.log 2>&1 < /dev/null &
  echo $! > data/server.pid
  for _ in $(seq 1 60); do
    curl -fs "${URL}/health" >/dev/null 2>&1 && break
    sleep 0.5
  done
fi
open -a Safari "$URL"
