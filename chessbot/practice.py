"""Teaches the bot by having it play itself. Run it to make a new practice.net:

    python chessbot/practice.py --rounds 5 --minutes 9

Each round plays thousands of quick games with the brain it has, then learns a new one from scratch by asking
what each position led to. The first round uses the brain from the bot's real games (data/brain.json), so
everything it knows goes back to the games it has played. No other engine and nobody else's games are involved.
"""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chessbot.brain import Brain
from chessbot.thinker import HERE, NATIVE, NET

NODES = 1500  # positions to look at for each practice move
EPOCHS = 25
SHARE = 0.4  # how much to learn from who won. The rest is from what the bot thought after looking ahead


def practice(brain: Brain, out: Path, rounds: int, seconds: float, threads: int, epochs: int = EPOCHS) -> None:
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        program = work / "practice"
        subprocess.run([os.environ.get("CC", "cc"), "-O3", *NATIVE, "-std=gnu11", str(HERE / "practice.c"), "-o", str(program), "-lm", "-lpthread"], check=True)
        brain.weights.astype("<f4").tofile(work / "brain")
        net, games = "-", []
        for number in range(1, rounds + 1):
            print(f"Round {number}", flush=True)
            games.insert(0, str(work / f"games-{number}"))
            subprocess.run([program, "play", work / "brain", net, games[0], str(seconds), str(threads), str(NODES), str(number)], check=True)
            net = str(work / f"net-{number}")
            subprocess.run([program, "learn", net, str(epochs), str(SHARE), str(threads), str(number), *games[:3]], check=True)
            for old in games[3:]:
                Path(old).unlink(missing_ok=True)
        out.write_bytes(Path(net).read_bytes())


if __name__ == "__main__":
    ask = argparse.ArgumentParser(description="Teach the bot by having it play itself.")
    ask.add_argument("--rounds", type=int, default=5)
    ask.add_argument("--minutes", type=float, default=9, help="of play in each round")
    ask.add_argument("--threads", type=int, default=os.cpu_count())
    ask.add_argument("--out", type=Path, default=NET)
    args = ask.parse_args()
    practice(Brain.load(HERE / "data" / "brain.json"), args.out, args.rounds, args.minutes * 60, args.threads)
