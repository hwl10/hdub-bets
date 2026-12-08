#!/bin/bash
# Build "HDub Bets.app", the one-click launcher, for wherever this folder lives.
# Run it once after downloading, and again if you move the folder: ./scripts/make-app.sh
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)"
rm -rf "$DIR/HDub Bets.app"
osacompile -o "$DIR/HDub Bets.app" \
  -e "do shell script quoted form of \"$DIR/scripts/start.sh\" & \" > /dev/null 2>&1\""
echo "Built: $DIR/HDub Bets.app"
