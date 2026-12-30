"""Every game the bot has played, one JSON object per line. This is all it ever learns from."""

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Record:
    id: str
    url: str
    played: str  # ISO time the game started
    speed: str  # blitz, rapid ...
    rated: bool
    white: bool  # whether the bot had white
    result: float  # for the bot: 1 win, 0.5 draw, 0 loss
    ending: str  # Lichess's status: mate, resign, outoftime, draw, stalemate ...
    rating: int | None  # the bot's, before the game
    provisional: bool  # Lichess is still working out the bot's rating
    opponent: str
    opponent_bot: bool
    opponent_rating: int | None
    opponent_provisional: bool
    moves: list[str] = field(default_factory=list)  # UCI
    learned_from: int = 0  # how many games the bot had learned from when it played this one
    version: int = 1  # of how the bot thinks: 1 is search.py, 2 is think.c, 3 adds practice.net, 4 a bigger one and helpers
    net: str = ""  # which net it used

    @property
    def white_result(self) -> float:
        return self.result if self.white else 1 - self.result

    @property
    def length(self) -> int:
        """In full moves, the way people count them."""
        return (len(self.moves) + 1) // 2


class Diary:
    def __init__(self, path: Path):
        self.path = path

    def read(self) -> list[Record]:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text().splitlines():
            try:
                out.append(Record(**json.loads(line)))
            except (ValueError, TypeError):
                continue  # a line cut short by a crash or power loss
        return out

    def add(self, record: Record) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a+b") as f:
            if f.tell():
                f.seek(-1, os.SEEK_END)
                if f.read(1) != b"\n":  # don't join onto a line that was cut short
                    f.write(b"\n")
            f.write(json.dumps(asdict(record)).encode() + b"\n")
            f.flush()
            os.fsync(f.fileno())
