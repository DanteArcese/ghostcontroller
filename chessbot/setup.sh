#!/bin/bash
# Installs lichess-bot next to the bot. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")"
VERSION=7992cf74482974c86be6873cb18326286cc77cea # lichess-bot 2026.12.27.2, the version this was tested with

PYTHON=${PYTHON:-python3}
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
  echo "This needs Python 3.11 or newer. Run: brew install python" >&2
  exit 1
}
if [ ! -d lichess-bot/.git ]; then
  git clone --quiet https://github.com/lichess-bot-devs/lichess-bot.git lichess-bot
fi
git -C lichess-bot cat-file -e "$VERSION^{commit}" 2>/dev/null || git -C lichess-bot fetch --quiet origin
git -C lichess-bot checkout --quiet --force "$VERSION"
cat >>lichess-bot/homemade.py <<'PY'


# Added by chessbot/setup.sh
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.append(str(Path(__file__).resolve().parents[2]))
from chessbot.player import GhostController  # noqa: E402, F401
PY

[ -d .venv ] || "$PYTHON" -m venv .venv
.venv/bin/pip install --quiet --disable-pip-version-check -r lichess-bot/requirements.txt "numpy>=2"
.venv/bin/python compile.py
echo "Ready. Next, save the Lichess token (see chessbot/README.md)."
