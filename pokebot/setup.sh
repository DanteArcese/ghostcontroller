#!/bin/bash
# Installs what the player needs. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")"
PYTHON=${PYTHON:-python3}
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
  echo "This needs Python 3.11 or newer. Run: brew install python" >&2
  exit 1
}
[ -d .venv ] || "$PYTHON" -m venv .venv
.venv/bin/pip install --quiet "mcp==2.4.1" "pillow>=11"
command -v claude >/dev/null || echo "Claude Code is missing. Install it from https://claude.com/claude-code and sign in." >&2
echo "Ready. Next: pokebot/README.md, step 2."
