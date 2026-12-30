"""Spots the moments worth a Short and writes them as reports for the video pipeline.

Everything in a report comes from the games themselves. Only rated games count.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import chess
import chess.pgn

from . import closings
from .brain import Brain
from .diary import Record

SERIES = "ghost-chess"
UPSET = 200  # rating points
QUICK = 25  # moves
FASTER = 5  # how many moves a new fastest checkmate has to save to be worth another Short
CLEAR = 0.1  # how much more one piece must be worth than another to say it ranks higher
ROUND_NUMBERS = {100, 250, 500, 1000, 2500, 5000, 10000}
ENDINGS = {"mate": "checkmate", "resign": "resignation", "outoftime": "time running out", "timeout": "a player leaving"}


@dataclass
class Moment:
    type: str
    headline: str
    why: str
    text: str  # the milestone in a few words, for titles
    big: str  # for the thumbnail
    importance: int
    mood: str


def _against(g: Record) -> str:
    """Bots are named. People playing on Lichess didn't sign up to be in a video, so they aren't."""
    who = g.opponent if g.opponent_bot else "a human player"
    return f"{who}, rated {g.opponent_rating}" if g.opponent_rating else who


def _how(g: Record) -> str:
    return f"by {ENDINGS[g.ending]}" if g.ending in ENDINGS else ""


def _gap(g: Record) -> int:
    if g.result != 1 or g.provisional or g.opponent_provisional or not g.rating or not g.opponent_rating:
        return 0
    return g.opponent_rating - g.rating


def spot(before: list[Record], g: Record) -> list[Moment]:
    """What the game `g` is the first of, given the games before it."""
    if not g.rated:
        return []
    before = [b for b in before if b.rated and b.speed == g.speed]
    number = len(before) + 1
    wins = [b for b in before if b.result == 1]
    out = []

    def add(*args):
        out.append(Moment(*args))

    if not before:
        end = {1: "It won", 0.5: "It drew", 0: "It lost"}[g.result]
        add("first_game", "Play the first rated game", f"The opponent was {_against(g)}. {end} in {g.length} moves.", "first rated game", "GAME 1", 8, "bold")

    settled = [b.rating for b in before if b.rating and not b.provisional]
    if g.rating and not g.provisional:
        if not settled:
            start = next((b.rating for b in before if b.rating), None)
            began = f" It started at {start}." if start else ""
            add("rating", f"The first settled rating is {g.rating}", f"After {number - 1} rated games, Lichess is sure enough to drop the question mark.{began}", f"settled at a {g.rating} rating", str(g.rating), 7, "worried")
        elif g.rating // 100 > max(settled) // 100:
            mark = g.rating // 100 * 100
            add("rating", f"Pass {mark} for the first time", f"The rating reached {g.rating} after {number - 1} rated games.", f"passed a {mark} rating", str(mark), 8, "happy")

    if g.result == 1:
        how = " ".join(x for x in (_how(g), f"in {g.length} moves") if x)
        if not wins:
            lost = sum(b.result == 0 for b in before)
            waited = f" It had lost {lost} rated game{'s' if lost != 1 else ''} before this." if lost else ""
            add("win", "Win a rated game for the first time", f"It beat {_against(g)}, {how}.{waited}", "first win", "FIRST WIN", 10, "happy")
        elif g.ending == "mate":
            mates = [b.length for b in wins if b.ending == "mate"]
            if not mates:
                add("win", "Deliver checkmate for the first time", f"It beat {_against(g)}, {how}.", "first checkmate", "CHECKMATE", 9, "happy")
            elif g.length <= QUICK and g.length <= min(mates) - FASTER:
                add("win", f"Checkmate in {g.length} moves, the fastest yet", f"The opponent was {_against(g)}. The old best was {min(mates)} moves.", f"checkmate in {g.length} moves", f"{g.length} MOVES", 7, "smug")
        best = max((_gap(b) for b in wins), default=0)
        if _gap(g) >= max(UPSET, best + 50):
            add("upset", f"Beat an opponent rated {_gap(g)} points higher", f"The bot was rated {g.rating}. It beat {_against(g)}, {how}.", f"beat a player rated {_gap(g)} points higher", "UPSET", 9, "shocked")
    elif g.result == 0.5 and not wins and not any(b.result == 0.5 for b in before):
        add("draw", "Avoid losing for the first time", f"It drew with {_against(g)}, in {g.length} moves.", "first draw", "DRAW", 6, "smile")

    if number in ROUND_NUMBERS:
        won, drew = len(wins) + (g.result == 1), sum(b.result == 0.5 for b in before) + (g.result == 0.5)
        add("count", f"Finish rated game number {number}", f"The record is {won} wins, {number - won - drew} losses and {drew} draws.", f"{number} rated games", f"{number} GAMES", 6, "bold")
    return out


def lesson(brain: Brain, known: list[str] | None = None) -> dict | None:
    """What the bot currently thinks the pieces are worth. Nothing if that is the order in `known`, the last one told."""
    values = brain.piece_values()
    if not brain.games or not any(values.values()):
        return None
    ranked = sorted(values, key=values.get, reverse=True)
    order = f"{', '.join(ranked[:-1])}, then {ranked[-1]}"
    learned = f"After learning from {brain.games} game{'s' if brain.games != 1 else ''}, its"
    if not known:
        headline = f"Its favorite piece is the {ranked[0]}"
        why = f"Nobody told it what the pieces are worth. {learned} order is {order}."
    else:
        # Two pieces worth about the same trade places all the time. That isn't a change of mind.
        if not any(values[a] - values[b] >= CLEAR for i, a in enumerate(ranked) for b in ranked[i + 1 :] if known.index(a) > known.index(b)):
            return None
        moved = max(ranked, key=lambda p: abs(ranked.index(p) - known.index(p)))
        headline = f"It changed its mind about the {moved}"
        why = f"{learned} new order is {order}."
    return {
        "type": "lesson",
        "headline": headline,
        "why": why,
        "importance": 5,
        "data": {"piece_values": values, "games_learned_from": brain.games},
    }


def _told(root: Path, number: int) -> tuple[list[str] | None, list[str]]:
    """The last piece order the reports before this one gave, and the kinds of ending they used, oldest first."""
    order, used = None, []
    for i in range(1, number):
        try:
            report = json.loads((root / f"season-{i:02d}" / "season.json").read_text())
            for e in report["events"]:
                if e["type"] == "lesson":
                    values = e["data"]["piece_values"]
                    order = sorted(values, key=values.get, reverse=True)
            if ending := report["result"].get("ending"):
                used.append(ending["kind"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue  # missing or edited by hand; the new report can do without it
    return order, used


def _pgn(g: Record, me: str) -> str:
    game = chess.pgn.Game()
    node = game
    board = chess.Board()
    for uci in g.moves:
        move = board.push_uci(uci)
        node = node.add_variation(move)
    them = g.opponent if g.opponent_bot else "Human player"
    game.headers.update(
        Event=f"Rated {g.speed} game",
        Site=g.url,
        Date=g.played[:10].replace("-", "."),
        White=me if g.white else them,
        Black=them if g.white else me,
        Result={1: "1-0", 0.5: "1/2-1/2", 0: "0-1"}[g.white_result],
    )
    return str(game) + "\n"


def write(folder: Path, moments: list[Moment], g: Record, brain: Brain, me: str = "GhostController", before: Sequence[Record] = ()) -> Path | None:
    """One report for everything that happened in this game. season.json goes last so it's never half there."""
    if not moments:
        return None
    root = folder / SERIES
    taken = [int(m[1]) for p in root.glob("season-*") if (m := re.fullmatch(r"season-(\d+)", p.name)) and (p / "season.json").exists()]
    number = max(taken, default=0) + 1
    out = root / f"season-{number:02d}"
    out.mkdir(parents=True, exist_ok=True)

    main = max(moments, key=lambda m: m.importance)
    facts = {"url": g.url, "ending": g.ending, "moves": g.length, "rating": g.rating, "opponent_rating": g.opponent_rating, "opponent_is_bot": g.opponent_bot}
    events = [{"type": m.type, "headline": m.headline, "why": m.why, "importance": m.importance, "mood": m.mood, "data": facts} for m in moments]
    order, used = _told(root, number)
    if learned := lesson(brain, order):
        events.append(learned)
    result = {"text": main.text, "big": main.big}
    if closing := closings.pick(list(before), g, used, main.type not in ("rating", "count")):
        result["ending"] = asdict(closing)
    report = {
        "format": 1,
        "game": "chess",
        "series": {"id": SERIES, "title": "AI Learns Chess", "final": False},
        "season": {"number": number, "label": g.played[:10]},
        "team": me,
        "result": result,
        "events": events,
    }
    (out / "game.pgn").write_text(_pgn(g, me))
    tmp = out / "season.tmp"
    tmp.write_text(json.dumps(report, indent=1) + "\n")
    tmp.replace(out / "season.json")
    return out / "season.json"
