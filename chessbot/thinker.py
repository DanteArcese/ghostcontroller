"""Versions 2 to 4 of how the bot thinks. The work happens in think.c; this compiles it and passes positions over.
Version 4 judges positions with a net, practice.net, and thinks on several processor cores at once. Version 2
judges with the brain from real games. Version 3 was the first with a net, a smaller one.

If think.c can't be compiled, `thinker` falls back to version 1 (search.py), which plays the same
way but looks at far fewer positions.
"""

import ctypes
import hashlib
import logging
import os
import random
import subprocess
import sys
from pathlib import Path

import chess
import numpy as np

from .brain import SIZE, Brain
from .search import Searcher

logger = logging.getLogger(__name__)
HERE = Path(__file__).resolve().parent
UNIT = 1000  # think.c counts in thousandths
MATE = 1_000_000
WON = MATE - 1000  # scores past this are a forced mate
NATIVE = ["-march=native"] if os.uname().machine == "x86_64" else []
MEMORY = 128  # megabytes
NET = HERE / "practice.net"  # made by practice.py
CELLS, STAGES = 256, 8  # the same as in think.c
WHOLE = (768 + 1 + 2 * STAGES) * CELLS * 2  # bytes of 16-bit numbers in a net. A 32-bit one for each stage follows
NET_BYTES = WHOLE + 4 * STAGES
THREADS = min(6, max(1, (os.cpu_count() or 1) // 2))  # leaves half the computer free


def build(source: Path = HERE / "think.c", folder: Path = HERE / "build") -> Path:
    """Compiles think.c if it has changed since last time."""
    out = folder / f"think-{sys.platform}-{os.uname().machine}.so"
    if not out.exists() or out.stat().st_mtime < source.stat().st_mtime:
        folder.mkdir(exist_ok=True)
        tmp = out.with_suffix(f".{os.getpid()}")
        subprocess.run([os.environ.get("CC", "cc"), "-O3", "-std=gnu11", *NATIVE, "-shared", "-fPIC", str(source), "-o", str(tmp), "-lm", "-lpthread"], check=True, capture_output=True, text=True)
        os.replace(tmp, out)
    return out


def _load(path: Path) -> ctypes.CDLL:
    lib = ctypes.CDLL(str(path))
    text, number, engine = ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p
    lib.engine_new.argtypes, lib.engine_new.restype = [number], engine
    lib.engine_free.argtypes, lib.engine_free.restype = [engine], None
    lib.engine_learn.argtypes, lib.engine_learn.restype = [engine, ctypes.POINTER(ctypes.c_float)], None
    lib.engine_net.argtypes, lib.engine_net.restype = [engine, ctypes.POINTER(ctypes.c_int16), ctypes.POINTER(ctypes.c_int32)], number
    lib.engine_threads.argtypes, lib.engine_threads.restype = [engine, number], number
    lib.engine_value.argtypes, lib.engine_value.restype = [engine, text, text], number
    lib.engine_count.argtypes, lib.engine_count.restype = [engine, text, number], ctypes.c_longlong
    lib.engine_choose.argtypes = [
        engine, text, text, text, ctypes.c_double, number, ctypes.c_uint,
        text, ctypes.POINTER(number), ctypes.POINTER(number), ctypes.POINTER(ctypes.c_longlong),
    ]
    lib.engine_choose.restype = number
    return lib


def _game(board: chess.Board) -> tuple[bytes, bytes]:
    return board.root().fen(en_passant="fen").encode(), " ".join(m.uci() for m in board.move_stack).encode()


class Thinker:
    """Works like search.Searcher."""

    engine = None
    version = 2  # kept with each game, to see what an upgrade changed. 4 with a net
    net = ""  # which net it uses

    def __init__(self, brain: Brain, rng: random.Random | None = None, megabytes: int = MEMORY, net: Path | None = None, threads: int = 1):
        self.lib = _load(build())
        self.rng = rng or random.Random()
        self.nodes = self.depth = 0
        self.score = 0.0  # of the chosen move, for the side to move
        self.engine = self.lib.engine_new(megabytes)
        if not self.engine:
            raise MemoryError("no room for the bot's memory")
        weights = np.ascontiguousarray(brain.weights, dtype=np.float32)
        if weights.shape != (SIZE,):
            raise ValueError("not a brain this version can read")
        if not self.lib.engine_threads(self.engine, threads):
            raise MemoryError("no room for the bot's helpers")
        self.lib.engine_learn(self.engine, weights.ctypes.data_as(ctypes.POINTER(ctypes.c_float)))
        if net:
            raw = net.read_bytes()
            if len(raw) != NET_BYTES:
                raise ValueError(f"{net} is not a net this version can read")
            numbers, base = np.frombuffer(raw[:WHOLE], dtype="<i2"), np.frombuffer(raw[WHOLE:], dtype="<i4")
            self.version, self.net = 4, hashlib.sha256(raw).hexdigest()[:12]
            if not self.lib.engine_net(self.engine, numbers.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)), base.ctypes.data_as(ctypes.POINTER(ctypes.c_int32))):
                raise MemoryError("no room for the net")

    def __del__(self):
        if self.engine:
            self.lib.engine_free(self.engine)
            self.engine = None

    def choose(self, board: chess.Board, seconds: float = 1e9, max_depth: int = 100, moves: list[chess.Move] | None = None) -> chess.Move:
        fen, played = _game(board)
        only = " ".join(m.uci() for m in moves or []).encode()
        best = ctypes.create_string_buffer(8)
        score, depth, nodes = ctypes.c_int(), ctypes.c_int(), ctypes.c_longlong()
        found = self.lib.engine_choose(
            self.engine, fen, played, only, seconds, max_depth, self.rng.getrandbits(32),
            best, ctypes.byref(score), ctypes.byref(depth), ctypes.byref(nodes),
        )
        move = chess.Move.from_uci(best.value.decode()) if found else None
        if move is None or move not in board.legal_moves:
            raise RuntimeError(f"no move found for {board.fen()}")
        self.score, self.depth, self.nodes = score.value / UNIT, depth.value, nodes.value
        return move

    def value(self, board: chess.Board) -> float:
        """What the brain makes of a position, for white, without looking ahead."""
        return self.lib.engine_value(self.engine, *_game(board)) / UNIT

    def count(self, board: chess.Board, depth: int) -> int:
        return self.lib.engine_count(self.engine, board.fen(en_passant="fen").encode(), depth)


def thinker(brain: Brain) -> "Thinker | Searcher":
    try:
        return Thinker(brain, net=NET if NET.exists() else None, threads=THREADS)
    except (OSError, subprocess.CalledProcessError) as problem:
        logger.warning(f"Could not compile think.c, so the bot is thinking slowly. {getattr(problem, 'stderr', '') or problem}")
        return Searcher(brain)
