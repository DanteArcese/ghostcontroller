"""What the bot learns about chess from its real games.

This was the whole brain until version 3, which judges positions with a net it taught itself in practice
(practice.c). What is learned here still comes from real games alone. It is where practice starts from, and
reports use its piece values.

The brain is one number per piece type and one per piece type per square. All of them
start at zero: on day one a queen is worth exactly as much as a pawn, which is nothing.
The only thing built in is what the rules say: there are six kinds of piece, 64 squares,
and both sides play by the same rules seen from opposite ends of the board.

After each game the bot goes back over every game it has played and asks which pieces, on
which squares, tended to belong to the side that won. It learns from both sides of its own
games, so a loss teaches it what the winner had.
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path

import chess
import numpy as np

SIZE = 6 + 6 * 64  # piece values, then piece-on-square values
NAMES = ["pawn", "knight", "bishop", "rook", "queen", "king"]

REMEMBER = 1000  # learn from this many of the latest games
FADE = 0.98  # a position this many moves from the end counts for FADE**moves
STEPS = 150
RATE = 0.05
# How strongly numbers are held near zero until there is evidence, as a number of "imaginary" positions.
# A single square sees far fewer examples than a whole piece type, so it needs more evidence.
DOUBT = np.concatenate([np.full(6, 1.0), np.full(6 * 64, 30.0)]).astype(np.float32)


def feature_rows(board: chess.Board) -> np.ndarray:
    """The position as white's pieces minus black's. Black's squares are flipped top to bottom."""
    row = np.zeros(SIZE, dtype=np.int8)
    for square, piece in board.piece_map().items():
        kind = piece.piece_type - 1
        if piece.color:
            row[kind] += 1
            row[6 + kind * 64 + square] += 1
        else:
            row[kind] -= 1
            row[6 + kind * 64 + (square ^ 56)] -= 1
    return row


@dataclass
class Brain:
    weights: np.ndarray
    games: int = 0  # how many games it has learned from

    @classmethod
    def blank(cls) -> "Brain":
        return cls(np.zeros(SIZE, dtype=np.float32))

    @classmethod
    def load(cls, path: Path) -> "Brain":
        if not path.exists():
            return cls.blank()
        raw = json.loads(path.read_text())
        weights = np.array(raw["weights"], dtype=np.float32)
        if weights.shape != (SIZE,) or not np.isfinite(weights).all():
            raise ValueError(f"{path} is not a brain this version can read")
        return cls(weights, raw["games"])

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"games": self.games, "weights": [round(float(w), 5) for w in self.weights]}))
        os.replace(tmp, path)  # never leaves a half-written brain

    def table(self) -> list[list[list[float]]]:
        """table[color][piece_type][square]: what that piece adds to white's chances."""
        kinds, squares = self.weights[:6], self.weights[6:].reshape(6, 64)
        white = [[0.0] * 64] + [[float(kinds[k] + squares[k][s]) for s in range(64)] for k in range(6)]
        black = [[0.0] * 64] + [[-float(kinds[k] + squares[k][s ^ 56]) for s in range(64)] for k in range(6)]
        return [black, white]  # chess.BLACK is False, chess.WHITE is True

    def piece_values(self) -> dict[str, float]:
        """Average worth of each piece over the board. The king has none: neither side is ever without one."""
        squares = self.weights[6:].reshape(6, 64)
        return {NAMES[k]: round(float(self.weights[k] + squares[k].mean()), 3) for k in range(5)}


def positions(moves: list[str]) -> np.ndarray:
    """Every position of a game, as features, from after the first move to the last."""
    board = chess.Board()
    rows = []
    for uci in moves:
        board.push_uci(uci)
        rows.append(feature_rows(board))
    return np.array(rows, dtype=np.int8).reshape(-1, SIZE)


def learn(games: list[tuple[list[str], float]]) -> Brain:
    """A new brain from (moves, result) pairs, where result is 1 if white won, 0.5 for a draw and 0 for black.

    This is logistic regression: find the numbers that best predict who won from what was on the board.
    """
    brain = Brain.blank()
    brain.games = len(games)
    games = [g for g in games[-REMEMBER:] if g[0]]
    if not games:
        return brain
    parts = [positions(moves) for moves, _ in games]
    x = np.concatenate(parts).astype(np.float32)
    y = np.concatenate([np.full(len(p), result, dtype=np.float32) for p, (_, result) in zip(parts, games)])
    care = np.concatenate([FADE ** np.arange(len(p) - 1, -1, -1, dtype=np.float32) for p in parts])

    w = np.zeros(SIZE, dtype=np.float32)
    m, v = np.zeros_like(w), np.zeros_like(w)
    total = care.sum()
    for step in range(1, STEPS + 1):  # Adam
        guess = 1 / (1 + np.exp(-np.clip(x @ w, -30, 30)))
        grad = ((guess - y) * care) @ x / total + DOUBT * w / total
        m = 0.9 * m + 0.1 * grad
        v = 0.999 * v + 0.001 * grad * grad
        w -= RATE * (m / (1 - 0.9**step)) / (np.sqrt(v / (1 - 0.999**step)) + 1e-8)
    brain.weights = w.astype(np.float32)
    return brain
