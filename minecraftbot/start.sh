#!/bin/bash
# Plays life after life until you press Ctrl-C.
set -euo pipefail
cd "$(dirname "$0")"
[ -d node_modules ] && [ -f data/server/server.jar ] || { echo "Run minecraftbot/setup.sh first." >&2; exit 1; }
grep -qs '^eula=true' data/server/eula.txt || { echo "Read https://aka.ms/MinecraftEULA, then run minecraftbot/setup.sh --accept-eula" >&2; exit 1; }

# Homebrew's Java isn't on the PATH, so look for it there too.
NEED=$(cat data/java-version)
for JAVA in "${GHOST_JAVA:-java}" /opt/homebrew/opt/openjdk/bin/java /usr/local/opt/openjdk/bin/java; do
  FOUND=$("$JAVA" -version 2>&1 | sed -n 's/.*version "\([0-9]*\).*/\1/p' | head -1) || true
  [ "${FOUND:-0}" -ge "$NEED" ] && break
  JAVA=""
done
[ -n "$JAVA" ] || { echo "This needs Java $NEED or newer. Run: brew install openjdk" >&2; exit 1; }
[ "${1:-}" = "--check" ] && exit 0
export GHOST_JAVA="$JAVA"

# caffeinate keeps the Mac awake while the bot runs
KEEP_AWAKE=$(command -v caffeinate || true)
exec ${KEEP_AWAKE:+"$KEEP_AWAKE" -is} node run.mjs
