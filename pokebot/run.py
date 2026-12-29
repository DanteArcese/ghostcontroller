"""Plays the game, one stretch after another, until the run ends or you press Ctrl-C."""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from .gba import GBA, BridgeError
from .game import Game

HERE = Path(__file__).resolve().parent
HOME = Path.home() / "GhostController"  # outside the repository, which is public
TOOLS = ["look", "press", "walk", "walk_to", "note", "tell"]


def command(home: Path, inbox: Path, model: str, effort: str, sample: bool) -> list[str]:
    env = {"POKEBOT_HOME": str(home), "POKEBOT_INBOX": str(inbox), "POKEBOT_SAMPLE": "1" if sample else "0", "PYTHONPATH": str(HERE.parent)}
    server = {"mcpServers": {"leafgreen": {"command": sys.executable, "args": ["-m", "pokebot.player"], "env": env}}}
    return [
        "claude", "-p", "--model", model, "--effort", effort, "--output-format", "json", "--no-session-persistence",
        "--system-prompt", (HERE / "prompt.md").read_text("utf-8"),
        # Only the controller: no files, no web, and none of this computer's own settings or memory.
        "--tools", "", "--setting-sources", "", "--strict-mcp-config", "--mcp-config", json.dumps(server),
        "--allowedTools", ",".join(f"mcp__leafgreen__{t}" for t in TOOLS),
    ]  # fmt: skip


def opening(home: Path) -> str:
    notes = home / "notes.md"
    text = notes.read_text("utf-8").strip() if notes.exists() else ""
    if not text:
        return "This is the very beginning, and your notes are empty. Look at the screen and start playing."
    return f"You're back from a break. These are your notes:\n\n{text}\n\nLook at the screen and carry on."


def progress(home: Path) -> dict:
    path = home / "run.json"
    return json.loads(path.read_text("utf-8")) if path.exists() else {"actions": 0, "over": ""}


def main() -> None:
    p = argparse.ArgumentParser(prog="pokebot")
    p.add_argument("--check", action="store_true", help="check that mGBA and the game can be read, then stop")
    p.add_argument("--test", action="store_true", help="a practice run: kept apart from the real one, and its reports can never be uploaded")
    p.add_argument("--stretches", type=int, default=0, help="stop after this many stretches (default: keep going)")
    p.add_argument("--model", default="opus")
    p.add_argument("--effort", default="medium")
    args = p.parse_args()

    home = HOME / ("leafgreen-test" if args.test else "leafgreen")
    inbox = home / "reports" if args.test else HERE.parent / "inbox"
    home.mkdir(parents=True, exist_ok=True)
    try:
        gba = GBA()
        game = Game(gba)
        view = game.view()
    except BridgeError as e:
        raise SystemExit(str(e)) from None
    print(f"mGBA is ready. In the game: {', '.join(f'{m.nickname} level {m.level}' for m in view.party) or 'no Pokémon yet'}.")
    if args.check:
        return
    if view.party and not (home / "run.json").exists():
        raise SystemExit("This save already has Pokémon in it. A run has to start from a new game, so the referee sees everything.")
    gba.sock.close()

    # An API key in the environment would be billed for every move. Without one, Claude Code uses your plan.
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    count, idle = 0, 0
    while not progress(home)["over"] and (not args.stretches or count < args.stretches):
        before = progress(home)["actions"]
        done = subprocess.run(command(home, inbox, args.model, args.effort, args.test), input=opening(home), capture_output=True, text=True, env=env, cwd=home)
        now = progress(home)["actions"]
        with (home / "stretches.log").open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M')} actions {before}-{now}\n{done.stdout.strip()}\n{done.stderr.strip()}\n")
        count += 1
        if now > before:
            idle = 0
            print(f"{time.strftime('%H:%M')} Stretch {count} done, {now} actions so far.")
            continue
        # Nothing happened: usually the plan's usage limit, or mGBA was closed.
        idle += 1
        wait = min(60, 5 * 2**idle)
        print(f"{time.strftime('%H:%M')} No progress. Trying again in {wait} minutes. The reason is at the end of {home / 'stretches.log'}")
        if not args.stretches:
            time.sleep(wait * 60)
    if over := progress(home)["over"]:
        print("The run is over: " + ("it beat the champion!" if over == "champion" else "the whole team fainted."))


if __name__ == "__main__":
    main()
