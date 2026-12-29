#!/bin/bash
# Plays until you press Ctrl-C. Options: --check, --test, --stretches 1, --model, --effort
set -euo pipefail
cd "$(dirname "$0")/.."
[ -x pokebot/.venv/bin/python ] || { echo "Run pokebot/setup.sh first." >&2; exit 1; }
# caffeinate keeps the Mac awake while it plays
KEEP_AWAKE=$(command -v caffeinate || true)
exec ${KEEP_AWAKE:+"$KEEP_AWAKE" -is} pokebot/.venv/bin/python -m pokebot.run "$@"
