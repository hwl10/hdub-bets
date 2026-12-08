#!/bin/bash
# Stop the background HDub Bets server. Run ./scripts/stop.sh (closing the last tab also stops it).
cd "$(dirname "$0")/.."
if [ -f data/server.pid ]; then
  kill "$(cat data/server.pid)" 2>/dev/null
  rm -f data/server.pid
fi
# Catch a server started another way (e.g. run.sh).
pkill -f "uvicorn app.main:app --host 127.0.0.1" 2>/dev/null
exit 0
