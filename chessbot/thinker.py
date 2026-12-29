"""Versions 2 and 3 of how the bot thinks. The work happens in think.c; this compiles it and passes positions over.
Version 3 judges positions with a net, practice.net, and version 2 with the brain from real games.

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
CELLS = 128  # the same as in think.c
NET_BYTES = (768 + 3) * CELLS * 2 + 4


def build(source: Path = HERE / "think.c", folder: Path = HERE / "build") -> Path:
    """Compiles think.c if it has changed since last time."""
    out = folder / f"think-{sys.platform}-{os.uname().machine}.so"
    if not out.exists() or out.stat().st_mtime < source.stat().st_mtime:
        folder.mkdir(exist_ok=True)
        tmp = out.with_suffix(f".{os.getpid()}")
        subprocess.run([os.environ.get("CC", "cc"), "-O3", "-std=gnu11", *NATIVE, "-shared", "-fPIC", str(source), "-o", str(tmp), "-lm"], check=True, capture_output=True, text=True)
        os.replace(tmp, out)
    return out


def _load(path: Path) -> ctypes.CDLL:
    lib = ctypes.CDLL(str(path))
    text, number, engine = ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p
    lib.engine_new.argtypes, lib.engine_new.restype = [number], engine
    lib.engine_free.argtypes, lib.engine_free.restype = [engine], None
    lib.engine_learn.argtypes, lib.engine_learn.restype = [engine, ctypes.POINTER(ctypes.c_float)], None
    lib.engine_net.argtypes, lib.engine_net.restype = [engine, ctypes.POINTER(ctypes.c_int16), number], number
    lib.engine_correct.argtypes, lib.engine_correct.restype = [engine, ctypes.POINTER(ctypes.c_float)], None
    lib.engine_value.argtypes, lib.engine_value.restype = [engine, text, text], number
    lib.engine_values.argtypes, lib.engine_values.restype = [engine, text, ctypes.POINTER(number), number], number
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
    version = 2  # kept with each game, to see what an upgrade changed. 3 with a net
    net = ""  # which net it uses

    def __init__(self, brain: Brain, rng: random.Random | None = None, megabytes: int = MEMORY, net: Path | None = None):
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
        self.lib.engine_learn(self.engine, weights.ctypes.data_as(ctypes.POINTER(ctypes.c_float)))
        if net:
            raw = net.read_bytes()
            if len(raw) != NET_BYTES:
                raise ValueError(f"{net} is not a net this version can read")
            numbers, base = np.frombuffer(raw[:-4], dtype="<i2"), int(np.frombuffer(raw[-4:], dtype="<i4")[0])
            self.version, self.net = 3, hashlib.sha256(raw).hexdigest()[:12]
            fixes = np.ascontiguousarray(brain.fixes if brain.net == self.net else np.zeros(SIZE), dtype=np.float32)  # fixes for another net don't fit
            if not self.lib.engine_net(self.engine, numbers.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)), base):
                raise MemoryError("no room for the net")
            self.lib.engine_correct(self.engine, fixes.ctypes.data_as(ctypes.POINTER(ctypes.c_float)))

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

    def values(self, moves: list[str]) -> np.ndarray:
        """What the net alone makes of each position in a game, for white. `moves` start from the usual position."""
        out = (ctypes.c_int * max(1, len(moves)))()
        if self.lib.engine_values(self.engine, " ".join(moves).encode(), out, len(moves)) != len(moves):
            raise ValueError("not a legal game")
        return np.array(out[: len(moves)], dtype=np.float32) / UNIT

    def count(self, board: chess.Board, depth: int) -> int:
        return self.lib.engine_count(self.engine, board.fen(en_passant="fen").encode(), depth)


def thinker(brain: Brain) -> "Thinker | Searcher":
    try:
        return Thinker(brain, net=NET if NET.exists() else None)
    except (OSError, subprocess.CalledProcessError) as problem:
        logger.warning(f"Could not compile think.c, so the bot is thinking slowly. {getattr(problem, 'stderr', '') or problem}")
        return Searcher(brain)
