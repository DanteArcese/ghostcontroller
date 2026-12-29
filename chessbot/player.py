"""Plugs the bot into lichess-bot. setup.sh adds this class to lichess-bot's homemade.py.

lichess-bot handles Lichess itself: challenges, clocks and sending moves. It asks this class
for each move and tells it how each game ended.
"""

import logging
from pathlib import Path

import chess
from chess.engine import Limit, PlayResult
from lib.engine_wrapper import MinimalEngine

from . import milestones
from .brain import Brain, learn
from .diary import Diary, Record
from .search import Searcher
from .thinker import thinker

logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "chessbot" / "data"
REPORTS = ROOT / "inbox"
FIX_DOUBT = 1000  # the net has seen millions of positions, so it takes a lot of real ones to overrule it
TOO_SHORT = 20  # half-moves. Nothing to learn when someone leaves right after the start


def thinking_time(limit: Limit, white: bool) -> float:
    """Seconds to spend on this move, so that the clock lasts the game."""
    if limit.time is not None:  # the first move, or a correspondence game
        return min(float(limit.time) / 2, 5.0)
    clock = (limit.white_clock if white else limit.black_clock) or 0.0
    bonus = (limit.white_inc if white else limit.black_inc) or 0.0
    return max(0.02, min(clock / 20 + 0.8 * bonus, clock / 5))


class GhostController(MinimalEngine):
    def __init__(self, commands, options, stderr, draw_or_resign, game=None, debug=False, **popen_args):
        super().__init__(commands, options, stderr, draw_or_resign, game, debug, **popen_args)
        self.game = game
        self.brain = Brain.load(DATA / "brain.json")
        self.searcher = thinker(self.brain)
        logger.info(f"The bot has learned from {self.brain.games} games.")

    def search(self, board: chess.Board, time_limit: Limit, ponder: bool, draw_offered: bool, root_moves) -> PlayResult:
        moves = root_moves if isinstance(root_moves, list) else None
        seconds = thinking_time(time_limit, board.turn)
        try:
            move = self.searcher.choose(board, seconds=seconds, moves=moves)
        except RuntimeError:
            # A slower move is better than losing the game on time.
            logger.exception("The bot found no move, so version 1 is finishing this game")
            self.searcher = Searcher(self.brain)
            move = self.searcher.choose(board, seconds=seconds, moves=moves)
        logger.info(f"{board.san(move)}: looked {self.searcher.depth} half-moves ahead, {self.searcher.nodes} positions")
        return PlayResult(move, None)

    def send_game_result(self, game, board: chess.Board) -> None:
        super().send_game_result(game, board)
        try:
            remember(game, board, self.brain, self.searcher)
        except Exception:
            # The game is already over. A problem here must not stop the next one.
            logger.exception("Could not learn from this game")


def remember(game, board: chess.Board, brain: Brain, searcher) -> None:
    """Save the finished game, learn from it, then report any milestone."""
    result = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}.get(game.result())
    if result is None or len(board.move_stack) < 2 or game.variant_name != "Standard":
        return
    diary = Diary(DATA / "games.jsonl")
    before = diary.read()
    if any(g.id == game.id for g in before):
        return
    record = Record(
        id=game.id,
        url=game.short_url(),
        played=game.game_start.isoformat(timespec="seconds"),
        speed=str(game.speed),
        rated=game.mode == "rated",
        white=game.is_white,
        result=result if game.is_white else 1 - result,
        ending=str(game.state.get("status")),
        rating=game.me.rating,
        provisional=bool(game.me.provisional),
        opponent=game.opponent.name,
        opponent_bot=game.opponent.is_bot,
        opponent_rating=game.opponent.rating,
        opponent_provisional=bool(game.opponent.provisional),
        moves=[m.uci() for m in board.move_stack],
        learned_from=brain.games,
        version=searcher.version,
        net=searcher.net,
    )
    diary.add(record)

    games = [(g.moves, g.white_result) for g in [*before, record] if len(g.moves) >= TOO_SHORT]
    new = learn(games)
    if searcher.net:
        # Only games played with this net show where it goes wrong.
        own = [(g.moves, g.white_result) for g in [*before, record] if g.net == searcher.net and len(g.moves) >= TOO_SHORT]
        new.fixes, new.net = learn(own, searcher.values, FIX_DOUBT).weights, searcher.net
    new.save(DATA / "brain.json")
    logger.info(f"Learned from {new.games} games. Piece values: {new.piece_values()}")

    path = milestones.write(REPORTS, milestones.spot(before, record), record, new, game.username, before)
    if path:
        logger.info(f"Milestone! Wrote {path}")
