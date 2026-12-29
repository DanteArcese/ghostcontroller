#!/bin/bash
# Installs the bot's packages and Minecraft's own server. Safe to run again.
# Add --accept-eula to agree to Minecraft's terms: https://aka.ms/MinecraftEULA
set -euo pipefail
cd "$(dirname "$0")"

command -v node >/dev/null && node -e 'process.exit(process.versions.node.split(".")[0] < 22 ? 1 : 0)' || {
  echo "This needs Node 22 or newer. Run: brew install node" >&2
  exit 1
}
npm ci --no-audit --no-fund --silent
node setup.mjs "$@"
./start.sh --check
echo "Ready. Start it with ./minecraftbot/start.sh"
