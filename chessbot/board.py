"""Copies moves out of a milestone's game.pgn, for a script line with the `moves` scene.

python -m chessbot.board inbox/ghost-chess/season-04/game.pgn 51w 52w
"""

import json
import sys

import chess
import chess.pgn


def cut(game: chess.pgn.Game, first: str, last: str, me: str = "GhostController") -> dict:
    """The moves from `first` to `last`. "51w" is white's 51st move, and "51b" is black's."""
    start, end = (int(x[:-1]) * 2 - (2 if x[-1] == "w" else 1) for x in (first, last))
    moves = list(game.mainline_moves())
    if not 0 <= start <= end < len(moves):
        raise ValueError(f"The game has no moves {first} to {last}")
    board = game.board()
    for move in moves[:start]:
        board.push(move)
    out = {"fen": board.fen(), "play": [m.uci() for m in moves[start : end + 1]]}
    for move in moves[start : end + 1]:
        board.push(move)
    if game.headers["Black"] == me:
        out["black"] = True
    if board.is_checkmate():
        out["mate"] = True
    return out


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        print(json.dumps(cut(chess.pgn.read_game(f), *sys.argv[2:4])))
