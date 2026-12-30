"""How a milestone's Short ends: one true thing about that game, and a different kind of thing each time."""

from dataclasses import dataclass

import chess

from .brain import NAMES
from .diary import Record

HAUL = 3  # pieces one piece has to take to be worth mentioning
BEHIND = 2  # pieces and pawns fewer than the opponent
HELD = 6  # half-moves it has to stay that way, so that being in the middle of a trade doesn't count
GOAL = 2500


@dataclass
class Closing:
    kind: str  # what it is about, so the next videos can pick something else
    scene: str
    say: str
    mood: str


def _count(n: int, thing: str) -> str:
    return f"{n} {thing}{'' if n == 1 else 's'}"


def _from_the_moves(g: Record) -> list[Closing]:
    board, us = chess.Board(), chess.WHITE if g.white else chess.BLACK
    who = {s: s for s in board.piece_map()}  # where each piece is now -> where it started
    kind = {s: NAMES[p.piece_type - 1] for s, p in board.piece_map().items()}  # by where it started
    side = {s: p.color for s, p in board.piece_map().items()}
    haul = dict.fromkeys(kind, 0)
    queens = behind = worst = run = 0
    alone = False  # whether we had no queen while they still had one, for a while
    without = 0
    for uci in g.moves:
        move = chess.Move.from_uci(uci)
        piece = who.pop(move.from_square)
        if board.is_capture(move):
            haul[piece] += 1
        if board.is_castling(move):
            rank = chess.square_rank(move.from_square)
            old, new = (7, 5) if chess.square_file(move.to_square) > 4 else (0, 3)
            who[chess.square(new, rank)] = who.pop(chess.square(old, rank))
        who[move.to_square] = piece
        if move.promotion == chess.QUEEN and side[piece] == us:
            queens += 1
        board.push(move)

        gap = board.occupied_co[not us].bit_count() - board.occupied_co[us].bit_count()
        run, behind = (run + 1, min(behind, gap) if run else gap) if gap >= BEHIND else (0, 0)
        if run >= HELD:
            worst = max(worst, behind)
        without = without + 1 if board.pieces(chess.QUEEN, not us) and not board.pieces(chess.QUEEN, us) else 0
        alone = alone or without >= HELD

    out = []
    if g.result == 1 and worst:
        out.append(Closing("comeback", "tackle", f"And at one point, it had *{_count(worst, 'fewer piece')}* on the board.", "worried"))
    if g.result == 1 and alone:
        out.append(Closing("no_queen", "player", "And it won after *losing its queen* while the other side still had one.", "smug"))
    if g.result == 1 and queens:
        out.append(Closing("promotion", "promote", f"On the way, it turned {'a *pawn* into a *queen*' if queens == 1 else f'*{queens} pawns* into queens'}.", "happy"))
    if g.result == 1 and g.ending == "mate":
        last = chess.Move.from_uci(g.moves[-1])
        out.append(Closing("last_move", "player", f"The final blow came from a *{NAMES[board.piece_type_at(last.to_square) - 1]}*, on {chess.square_name(last.to_square)}.", "bold"))
    # Whoever won, the piece that did the most damage for them.
    winner = us if g.result else not us
    best = sorted((s for s in haul if side[s] == winner), key=haul.get, reverse=True)
    if haul[best[0]] >= HAUL and haul[best[0]] > haul[best[1]]:
        name, took = kind[best[0]], haul[best[0]]
        if g.result:
            out.append(Closing("star", "capture" if name == "knight" else "player", f"The star of the game was a *{name}*. It took {took} pieces.", "smug"))
        else:
            out.append(Closing("star", "rival", f"One enemy *{name}* took {took} of its pieces.", "shocked"))
    return out


def options(before: list[Record], g: Record, about_game: bool = True) -> list[Closing]:
    """Everything true that this milestone's Short could end on, best first.

    A rating mark or a number of games isn't about what happened in one game, so those leave the game out.
    """
    before = [b for b in before if b.rated and b.speed == g.speed]
    games = [*before, g]
    out = []

    if about_game and g.result == 1:
        lost = sum(b.result == 0 for b in before if b.opponent == g.opponent)
        if lost and g.opponent_bot and not any(b.result == 1 for b in before if b.opponent == g.opponent):
            out.append(Closing("revenge", "rival", f"It had lost to {g.opponent} *{'once' if lost == 1 else f'{lost} times'}* before.", "smug"))
        streak = next((i for i, b in enumerate(reversed(games)) if b.result != 1), len(games))
        if streak >= 3:
            out.append(Closing("streak", "herd", f"That makes *{streak} wins in a row*.", "bold"))

    if about_game:
        out += _from_the_moves(g)

    first, last = (sum(b.result == 1 for b in some) for some in (games[:10], games[-10:]))
    if len(games) >= 20 and last >= first + 3:
        out.append(Closing("form", "run", f"It won {first or 'none'} of its first 10 games. It has won *{last} of the last 10*.", "happy"))
    settled = [b.rating for b in before if b.rating and not b.provisional]
    if g.rating and not g.provisional:
        if settled and g.rating >= min(settled) + 50:
            out.append(Closing("climb", "celebrate", f"Its rating has been as low as {min(settled)}. Now it's *{g.rating}*.", "happy"))
        mark = (max([*settled, g.rating]) // 100 + 1) * 100  # not one it has already passed
        if mark < GOAL:
            out.append(Closing("next", "lineup", f"Next stop, *{mark}*. The goal is {GOAL}.", "bold"))
    if len(games) > 1:
        won, lost = (sum(b.result == r for b in games) for r in (1, 0))
        drew = f", {_count(len(games) - won - lost, 'draw')}" if len(games) > won + lost else ""
        out.append(Closing("record", "team", f"The record so far: *{_count(won, 'win') if won else 'no wins'}*{drew} and {_count(lost, 'loss') if lost == 1 else f'{lost} losses'}.", "smile"))
    else:
        out.append(Closing("first", "lineup", "All it knew going in was *the rules*.", "worried"))
    return out


def pick(before: list[Record], g: Record, used: list[str], about_game: bool = True) -> Closing | None:
    """The best one of a kind that no video has ended on, or else the kind that was used longest ago."""
    ago = {kind: i for i, kind in enumerate(used)}  # keeps the latest use of each
    return min(options(before, g, about_game), key=lambda c: ago.get(c.kind, -1), default=None)
