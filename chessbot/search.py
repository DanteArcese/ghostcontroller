"""Version 1 of how the bot thinks, used for its first 40 games. Version 2 is think.c; this one is
kept to check it against, and to play with if think.c can't be compiled.

Try moves, try the replies, and keep the line that ends best.

Nothing here knows chess strategy. Winning is checkmate, a draw is a draw, and any other
position is worth whatever the brain says. With a blank brain every position is worth zero,
so the bot plays at random unless it can see a forced mate.

Left out of this version on purpose: following captures to the end before
judging a position, an opening book, endgame tables, and any hand-written chess advice.
"""

import random
import time

import chess

from .brain import Brain

MATE = 10_000.0
WON = MATE - 1000  # scores past this are a forced mate
EXACT, AT_LEAST, AT_MOST = 0, 1, 2


class OutOfTime(Exception):
    pass


class Searcher:
    net = ""
    version = 1  # kept with each game, to see what an upgrade changed

    def __init__(self, brain: Brain, rng: random.Random | None = None):
        self.table = brain.table()
        self.worth = [0.0] + [abs(float(w)) for w in brain.weights[:6]]
        self.rng = rng or random.Random()
        self.nodes = 0
        self.depth = 0
        self.score = 0.0  # of the chosen move, for the side to move

    def choose(self, board: chess.Board, seconds: float = 1e9, max_depth: int = 64, moves: list[chess.Move] | None = None) -> chess.Move:
        """The best move found in the time. It always returns a legal move, however little time there is."""
        self.end = time.monotonic() + seconds
        self.nodes = self.depth = 0
        self.score = 0.0
        self.memory: dict = {}
        board = board.copy()
        moves = list(moves or board.legal_moves)
        self.rng.shuffle(moves)  # equal moves are a coin toss, so games don't repeat
        moves.sort(key=lambda m: self._promise(board, m), reverse=True)
        best = moves[0]
        if len(moves) == 1:
            return best
        start = self._evaluate(board)
        for depth in range(1, max_depth + 1):
            try:
                best, self.score = self._root(board, moves, depth, start)
            except OutOfTime:
                break
            self.depth = depth
            moves.remove(best)
            moves.insert(0, best)
            if abs(self.score) > WON:
                break
        return best

    def _root(self, board, moves, depth, value):
        original = len(board.move_stack)
        alpha, best = -MATE * 2, moves[0]
        try:
            for move in moves:
                after = value + self._change(board, move)
                board.push(move)
                score = -self._search(board, depth - 1, -MATE * 2, -alpha, after, 1)
                board.pop()
                if score > alpha:
                    alpha, best = score, move
        finally:
            while len(board.move_stack) > original:
                board.pop()
        return best, alpha

    def _search(self, board: chess.Board, depth: int, alpha: float, beta: float, value: float, ply: int) -> float:
        """Negamax with alpha-beta. `value` is the brain's score for white, kept up to date move by move."""
        self.nodes += 1
        if self.nodes & 255 == 0 and time.monotonic() > self.end:
            raise OutOfTime
        if board.halfmove_clock >= 4 and (board.halfmove_clock >= 100 or board.is_repetition(2)):
            if board.halfmove_clock >= 100 and board.is_checkmate():
                return ply - MATE
            return 0.0
        if board.is_insufficient_material():
            return 0.0
        if depth <= 0:
            # Mate and stalemate are part of the rules, so they are seen even at the edge of the search.
            if not any(board.generate_legal_moves()):
                return ply - MATE if board.is_check() else 0.0
            return value if board.turn else -value

        key = board._transposition_key()
        known = self.memory.get(key)
        first = None
        if known:
            known_depth, kind, score, first = known
            if known_depth >= depth and abs(score) < WON:
                if kind == EXACT or (kind == AT_LEAST and score >= beta) or (kind == AT_MOST and score <= alpha):
                    return score

        moves = list(board.legal_moves)
        if not moves:
            return ply - MATE if board.is_check() else 0.0
        moves.sort(key=lambda m: 1e9 if m == first else self._promise(board, m), reverse=True)
        best, best_move, low = -MATE * 2, moves[0], alpha
        for move in moves:
            after = value + self._change(board, move)
            board.push(move)
            score = -self._search(board, depth - 1, -beta, -alpha, after, ply + 1)
            board.pop()
            if score > best:
                best, best_move = score, move
                if score > alpha:
                    alpha = score
                    if alpha >= beta:
                        break
        kind = AT_LEAST if best >= beta else EXACT if best > low else AT_MOST
        self.memory[key] = (depth, kind, best, best_move)
        return best

    def _promise(self, board: chess.Board, move: chess.Move) -> float:
        """Look first at the moves the brain likes most. This only saves time; it doesn't change the choice."""
        gain = self._change(board, move)
        if not board.turn:
            gain = -gain
        if board.is_capture(move):  # with equal prizes, risk the least valuable piece
            gain += 1 - 0.01 * self.worth[board.piece_type_at(move.from_square)]
        return gain

    def _evaluate(self, board: chess.Board) -> float:
        return sum(self.table[p.color][p.piece_type][s] for s, p in board.piece_map().items())

    def _change(self, board: chess.Board, move: chess.Move) -> float:
        """How a move changes the brain's score for white, without replaying the whole board."""
        us = board.turn
        mine, theirs = self.table[us], self.table[not us]
        start, end = move.from_square, move.to_square
        kind = board.piece_type_at(start)
        change = mine[move.promotion or kind][end] - mine[kind][start]
        taken = board.piece_type_at(end)
        if taken:
            change -= theirs[taken][end]
        elif kind == chess.PAWN and (start ^ end) & 7:  # moved sideways onto an empty square: en passant
            change -= theirs[chess.PAWN][end - 8 if us else end + 8]
        elif kind == chess.KING and abs(start - end) == 2:  # castling moves the rook too
            rook_from, rook_to = (end + 1, end - 1) if end > start else (end - 2, end + 1)
            change += mine[chess.ROOK][rook_to] - mine[chess.ROOK][rook_from]
        return change
