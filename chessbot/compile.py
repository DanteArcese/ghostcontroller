"""Compiles think.c ahead of time, so the first game doesn't have to wait for it."""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chessbot.thinker import build

try:
    build()
except (OSError, subprocess.CalledProcessError) as problem:
    print("Could not compile think.c, so the bot will play the slower version 1. On a Mac, run: xcode-select --install", file=sys.stderr)
    print(getattr(problem, "stderr", None) or problem, file=sys.stderr)
