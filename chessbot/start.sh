#!/bin/bash
# Plays on Lichess until you press Ctrl-C. Options are passed on to lichess-bot.
set -euo pipefail
cd "$(dirname "$0")"
[ -x .venv/bin/python ] && [ -d lichess-bot ] || { echo "Run chessbot/setup.sh first." >&2; exit 1; }

if [ -z "${LICHESS_BOT_TOKEN:-}" ] && command -v security >/dev/null; then
  LICHESS_BOT_TOKEN=$(security find-generic-password -s ghost-lichess -w 2>/dev/null || true)
fi
[ -n "${LICHESS_BOT_TOKEN:-}" ] || { echo "No Lichess token found. See step 2 in chessbot/README.md." >&2; exit 1; }
export LICHESS_BOT_TOKEN
.venv/bin/python compile.py # only does anything when think.c has changed

cd lichess-bot
# caffeinate keeps the Mac awake while the bot runs
KEEP_AWAKE=$(command -v caffeinate || true)
exec ${KEEP_AWAKE:+"$KEEP_AWAKE" -is} ../.venv/bin/python lichess-bot.py --config ../config.yml "$@"
