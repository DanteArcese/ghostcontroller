"""The chess bot: it plays legal chess, starts knowing nothing, learns, and reports what happened."""

import io
import json
import random
import shutil
import time
from dataclasses import asdict, replace

import numpy as np
import pytest

chess = pytest.importorskip("chess.pgn") and pytest.importorskip("chess")

from chessbot import board, closings, milestones, thinker
from chessbot.brain import SIZE, Brain, learn
from chessbot.diary import Diary, Record
from chessbot.search import WON, Searcher
from ghostcontroller import games, report
from ghostcontroller.script import MOODS, fits

FOOLS_MATE = ["f2f3", "e7e5", "g2g4", "d8h4"]


def game(id="a", **changes) -> Record:
    base = Record(
        id=id, url=f"https://lichess.org/{id}", played="2027-01-02T10:00:00+00:00", speed="blitz", rated=True, white=False, result=0.0,
        ending="mate", rating=1200, provisional=False, opponent="SomeBot", opponent_bot=True, opponent_rating=1250, opponent_provisional=False, moves=FOOLS_MATE,
    )
    return replace(base, **changes)


def noisy() -> Brain:
    return Brain(np.random.default_rng(3).normal(size=SIZE).astype(np.float32))


def test_it_starts_knowing_nothing():
    brain = Brain.blank()
    assert not brain.weights.any()
    first = {Searcher(brain, random.Random(i)).choose(chess.Board(), max_depth=1) for i in range(200)}
    assert len(first) == 20  # every legal first move looks the same to it


def test_the_running_score_matches_a_fresh_look():
    rng, s = random.Random(1), Searcher(noisy())
    for _ in range(40):
        board = chess.Board()
        value = s._evaluate(board)
        while not board.is_game_over():
            move = rng.choice(list(board.legal_moves))
            value += s._change(board, move)
            board.push(move)
            assert value == pytest.approx(s._evaluate(board), abs=1e-3)


@pytest.mark.parametrize("fen, uci", [
    ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6"),  # en passant
    ("4k3/8/8/8/3pP3/8/8/4K3 b - e3 0 1", "d4e3"),
    ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "e1g1"),  # castling
    ("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1", "e8c8"),
    ("1n2k3/P7/8/8/8/8/8/4K3 w - - 0 1", "a7b8q"),  # capture and promote
])
def test_the_running_score_handles_special_moves(fen, uci):
    s, board = Searcher(noisy()), chess.Board(fen)
    move = chess.Move.from_uci(uci)
    assert move in board.legal_moves
    value = s._evaluate(board) + s._change(board, move)
    board.push(move)
    assert value == pytest.approx(s._evaluate(board), abs=1e-3)


@pytest.mark.parametrize("fen, moves", [
    ("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", 1),
    ("r5k1/8/8/8/8/8/5PPP/6K1 b - - 0 1", 1),
    ("7k/8/8/8/8/8/R7/1R4K1 w - - 0 1", 2),
])
def test_it_finds_checkmate_even_with_a_blank_brain(fen, moves):
    board = chess.Board(fen)
    s = Searcher(Brain.blank())
    side = board.turn
    for _ in range(moves):
        board.push(s.choose(board, max_depth=4))
        assert s.score > WON
        if not board.is_checkmate():
            board.push(next(iter(board.legal_moves)))
    assert board.is_checkmate() and board.turn != side


def test_same_position_with_colors_swapped_scores_the_same():
    s = Searcher(noisy())
    board = chess.Board("r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4")
    assert s._evaluate(board) == pytest.approx(-s._evaluate(board.mirror()), abs=1e-3)


def test_it_answers_in_time_and_leaves_the_board_alone():
    board = chess.Board("r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4")
    before = board.fen()
    for seconds in (0.0, 0.2):
        start = time.monotonic()
        assert Searcher(noisy()).choose(board, seconds=seconds) in board.legal_moves
        assert time.monotonic() - start < seconds + 0.3
    assert board.fen() == before


def test_it_only_plays_the_moves_it_is_offered():
    only = [chess.Move.from_uci("a2a3"), chess.Move.from_uci("h2h3")]
    assert Searcher(noisy()).choose(chess.Board(), max_depth=2, moves=only) in only


def test_it_learns_that_the_winners_pieces_matter():
    # White takes a rook and later wins; black never takes anything.
    moves = ["g1f3", "h7h5", "f3e5", "h8h6", "d2d4", "h6e6", "c1g5", "e6e5", "d4e5"]
    brain = learn([(moves, 1.0)] * 5)
    assert brain.games == 5
    assert brain.piece_values()["rook"] > 0.1
    assert not learn([]).weights.any()


def test_a_brain_survives_being_saved(tmp_path):
    brain = noisy()
    brain.games = 7
    brain.save(tmp_path / "data" / "brain.json")
    again = Brain.load(tmp_path / "data" / "brain.json")
    assert again.games == 7 and np.allclose(again.weights, brain.weights, atol=1e-4)
    assert not Brain.load(tmp_path / "none.json").weights.any()


def test_the_diary_skips_a_line_cut_short(tmp_path):
    diary = Diary(tmp_path / "games.jsonl")
    diary.add(game("a"))
    with diary.path.open("a") as f:
        f.write('{"id": "b", "ur')
    diary.add(game("c"))
    assert [g.id for g in diary.read()] == ["a", "c"]


def kinds(before, g):
    return [m.type for m in milestones.spot(before, g)]


def test_milestones():
    lost = game("a", rating=3000, provisional=True)
    assert kinds([], lost) == ["first_game"]
    assert kinds([], replace(lost, rated=False)) == []
    assert kinds([lost], game("b")) == ["rating"]  # the first settled rating
    settled = [lost, game("b")]
    assert kinds(settled, game("c", rating=1290)) == []
    assert kinds(settled, game("c", rating=1301)) == ["rating"]
    assert kinds([*settled, game("c", rating=1301)], game("d", rating=1305)) == []
    assert kinds(settled, game("c", result=0.5, ending="draw")) == ["draw"]
    win = game("c", result=1.0)
    assert kinds(settled, win) == ["win"]
    assert kinds([*settled, win], game("d", result=1.0, moves=FOOLS_MATE * 3)) == []
    assert kinds([*settled, win], game("d", result=1.0, opponent_rating=1450, ending="resign")) == ["upset"]
    assert kinds([*settled, win], game("d", result=1.0, opponent_rating=1450, opponent_provisional=True, ending="resign")) == []


def test_a_rating_never_passes_a_mark_on_the_way_down():
    falling = [game("a", rating=3000, provisional=True), game("b", rating=2500, provisional=True)]
    assert "2500" not in json.dumps([m.headline for m in milestones.spot(falling[:1], falling[1])])


def test_shorts_end_on_something_true_and_different_each_time(tmp_path):
    lost = [game(str(i)) for i in range(9)]
    mate = game("m", result=1.0, moves=FOOLS_MATE)  # black mates with the queen on h4
    said = {c.kind: c.say for c in closings.options(lost, mate)}
    assert said["last_move"] == "The final blow came from a *queen*, on h4."
    assert said["record"] == "The record so far: *1 win* and 9 losses."
    assert "last_move" not in {c.kind for c in closings.options(lost, mate, about_game=False)}

    wins = [replace(mate, id=str(i), opponent=f"bot{i}") for i in range(4)]
    for i, g in enumerate(wins):
        moments = [milestones.Moment("win", "Win", "", "win", "WIN", 9, "happy")]
        milestones.write(tmp_path, moments, g, Brain.blank(), before=[*lost, *wins[:i]])
    seasons = [report.load(p) for p in sorted(tmp_path.rglob("season.json"))]
    module = games.get("chess")
    assert all(module.problems(s) == [] for s in seasons)
    endings = [module.ending(s) for s in seasons]
    assert len({e.say for e in endings}) == len(wins) and all(e.label == "WIN" for e in endings)
    assert module.problems(replace(seasons[0], result={"text": "win", "ending": {"scene": "goal", "say": "Hi"}}))


def test_moves_are_cut_out_of_a_game_for_the_board():
    pgn = chess.pgn.read_game(io.StringIO(milestones._pgn(game(result=1.0), "GhostController")))
    end = board.cut(pgn, "2w", "2b")
    assert end["play"] == ["g2g4", "d8h4"] and end["black"] and end["mate"]
    assert end["fen"].split()[:2] == ["rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR", "w"]
    first = board.cut(pgn, "1w", "1b")
    assert first["fen"] == chess.STARTING_FEN and "mate" not in first
    with pytest.raises(ValueError):
        board.cut(pgn, "3w", "3w")


def test_every_kind_of_ending_has_a_scene_that_fits_chess():
    # Taking with the same knight three times, which makes it the star.
    moves = "b1c3 h7h6 c3d5 h6h5 d5e7 h5h4 e7c8 h4h3 c8a7 h3g2".split()
    for result in (1.0, 0.0):
        for c in closings.options([game("a")], game("b", white=True, result=result, moves=moves, ending="resign")):
            assert fits(c.scene, "chess") and c.mood in MOODS
    star = {c.kind: c for c in closings.options([], game("b", white=True, result=1.0, moves=moves, ending="resign"))}["star"]
    assert star.say == "The star of the game was a *knight*. It took 3 pieces." and star.scene == "capture"


def test_the_piece_order_is_only_told_when_it_changes():
    class Told:
        games = 5

        def __init__(self, **values):
            self.piece_values = lambda: {"pawn": 1.0, "knight": 2.0, "bishop": 3.0, "rook": 4.0, "queen": 5.0, **values}

    order = ["queen", "rook", "bishop", "knight", "pawn"]
    assert "favorite" in milestones.lesson(Told())["headline"]
    assert milestones.lesson(Told(), order) is None
    assert milestones.lesson(Told(knight=3.05), order) is None  # too close to call
    changed = milestones.lesson(Told(pawn=4.5), order)
    assert changed["headline"] == "It changed its mind about the pawn"
    assert "queen, pawn, rook, bishop, then knight" in changed["why"]


def test_a_report_can_be_read_by_the_video_pipeline(tmp_path):
    g = game(result=1.0, opponent="RealPerson", opponent_bot=False)
    brain = learn([(FOOLS_MATE, 0.0)])
    for number in (1, 2):
        path = milestones.write(tmp_path, milestones.spot([], g), g, brain)
        season = report.load(path)
        module = games.get("chess")
        assert season.number == number
        assert module.problems(season) == [] and module.scene_problems(season) == []
        assert module.short_title(season) == f"AI Learns Chess, Part {number}: First win"
        assert module.big_text(season) == "FIRST WIN"
        assert "RealPerson" not in path.read_text() + (path.parent / "game.pgn").read_text()
    assert milestones.write(tmp_path, [], g, brain) is None


# ---- Version 2: think.c

KIWIPETE = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"
needs_c = pytest.mark.skipif(not shutil.which("cc"), reason="needs a C compiler")


def fast(brain: Brain, seed: int = 1) -> thinker.Thinker:
    return thinker.Thinker(brain, random.Random(seed), megabytes=8)


@needs_c
@pytest.mark.parametrize("fen, depth, lines", [  # published counts, which catch any mistake in the rules
    (chess.STARTING_FEN, 4, 197281),
    (KIWIPETE, 3, 97862),
    ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 5, 674624),
    ("r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1", 4, 422333),
    ("rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8", 3, 62379),
])
def test_v2_knows_the_rules(fen, depth, lines):
    assert fast(Brain.blank()).count(chess.Board(fen), depth) == lines


@needs_c
def test_v2_judges_positions_like_version_1():
    rng, brain = random.Random(5), noisy()
    old, new = Searcher(brain), fast(brain)
    for _ in range(10):
        board = chess.Board()
        while not board.is_game_over():
            board.push(rng.choice(list(board.legal_moves)))
            assert new.value(board) == pytest.approx(old._evaluate(board), abs=0.05)


@needs_c
def test_v2_starts_knowing_nothing():
    first = {fast(Brain.blank(), i).choose(chess.Board(), max_depth=1) for i in range(200)}
    assert len(first) == 20


@needs_c
@pytest.mark.parametrize("fen, moves", [
    ("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", 1),
    ("r5k1/8/8/8/8/8/5PPP/6K1 b - - 0 1", 1),
    ("7k/8/8/8/8/8/R7/1R4K1 w - - 0 1", 2),
])
def test_v2_finds_checkmate_even_with_a_blank_brain(fen, moves):
    board, bot = chess.Board(fen), fast(Brain.blank())
    side = board.turn
    for _ in range(moves):
        board.push(bot.choose(board, max_depth=6))
        assert bot.score * thinker.UNIT > thinker.WON
        if not board.is_checkmate():
            board.push(next(iter(board.legal_moves)))
    assert board.is_checkmate() and board.turn != side


@needs_c
def test_v2_follows_a_trade_to_the_end():
    brain = Brain.blank()
    brain.weights[:5] = [1, 3, 3, 5, 9]
    board = chess.Board("4k3/2p5/3p4/8/8/8/3R4/3RK3 w - - 0 1")  # the pawn is guarded, so Rxd6 loses a rook for two pawns
    assert fast(brain).choose(board, max_depth=1) != chess.Move.from_uci("d2d6")


@needs_c
def test_v2_sees_a_draw_by_repetition():
    brain = Brain.blank()
    brain.weights[:5] = [1, 3, 3, 5, 9]
    board = chess.Board("7k/8/8/8/8/8/q7/3Q3K b - - 0 1")
    for uci in ("a2a3", "d1d2", "a3a2", "d2d1"):
        board.push_uci(uci)
    bot = fast(brain)
    bot.choose(board, max_depth=1, moves=[chess.Move.from_uci("a2a3")])  # both sides have been here before
    assert bot.score == 0


@needs_c
def test_v2_answers_in_time_and_only_with_offered_moves():
    board, bot = chess.Board(KIWIPETE), fast(noisy())
    for seconds in (0.0, 0.2):
        start = time.monotonic()
        assert bot.choose(board, seconds=seconds) in board.legal_moves
        assert time.monotonic() - start < seconds + 0.3
    only = [chess.Move.from_uci("a2a3"), chess.Move.from_uci("e1g1")]
    assert bot.choose(board, seconds=0.05, moves=only) in only


@needs_c
def test_v2_plays_whole_games():
    bot = fast(noisy())
    for _ in range(5):
        board = chess.Board()
        while not board.is_game_over(claim_draw=True):
            board.push(bot.choose(board, max_depth=3))  # raises if the move isn't legal


def test_without_a_compiler_it_falls_back_to_version_1(monkeypatch):
    def fail():
        raise FileNotFoundError("cc")

    monkeypatch.setattr(thinker, "build", fail)
    assert isinstance(thinker.thinker(Brain.blank()), Searcher)


def test_games_from_before_versions_are_version_1(tmp_path):
    old = {k: v for k, v in asdict(game()).items() if k != "version"}
    (tmp_path / "games.jsonl").write_text(json.dumps(old) + "\n")
    assert Diary(tmp_path / "games.jsonl").read()[0].version == 1


# ---- Version 3: a net that learned from practice


@pytest.fixture
def net(tmp_path):
    """A net with random numbers, about as big as real ones."""
    rng = np.random.default_rng(4)
    numbers = rng.integers(-60, 60, size=(thinker.NET_BYTES - 4) // 2).astype("<i2")
    path = tmp_path / "test.net"
    path.write_bytes(numbers.tobytes() + np.array([500], dtype="<i4").tobytes())
    return path


@needs_c
def test_v3_keeps_its_score_right_move_by_move(net):
    rng = random.Random(6)
    bot = thinker.Thinker(noisy(), megabytes=8, net=net)
    for _ in range(10):
        board = chess.Board()
        while not board.is_game_over():
            board.push(rng.choice(list(board.legal_moves)))
            fresh = chess.Board(board.fen())
            assert bot.value(board) == pytest.approx(bot.value(fresh), abs=1e-6)
            assert bot.value(board) == pytest.approx(-bot.value(fresh.mirror()), abs=0.01)
        moves = [m.uci() for m in board.move_stack]
        assert len(bot.values(moves)) == len(moves)
        assert bot.values(moves)[-1] == pytest.approx(bot.value(board), abs=1e-6)


@needs_c
def test_v3_adds_what_real_games_taught_it(net):
    board, brain = chess.Board("4k3/8/8/8/8/8/8/Q3K3 w - - 0 1"), Brain.blank()
    plain = thinker.Thinker(brain, megabytes=8, net=net)
    assert plain.version == 3
    brain.fixes[4] = 1.5  # queens are worth more than the net thought
    brain.net = "another"
    assert thinker.Thinker(brain, megabytes=8, net=net).value(board) == plain.value(board)
    brain.net = plain.net
    assert thinker.Thinker(brain, megabytes=8, net=net).value(board) == pytest.approx(plain.value(board) + 1.5, abs=0.01)


def test_fixes_only_say_what_the_net_got_wrong(tmp_path):
    moves = ["g1f3", "h7h5", "f3e5", "h8h6", "d2d4", "h6e6", "c1g5", "e6e5", "d4e5"]
    alone = learn([(moves, 1.0)] * 5)
    already_knows = learn([(moves, 1.0)] * 5, lambda m: np.full(len(m), 8.0))
    assert np.abs(already_knows.weights).max() < np.abs(alone.weights).max() / 5
    doubtful = learn([(moves, 1.0)] * 5, lambda m: np.zeros(len(m)), doubt=100)
    assert np.abs(doubtful.weights).max() < np.abs(alone.weights).max() / 5
    alone.fixes, alone.net = doubtful.weights, "abc"
    alone.save(tmp_path / "brain.json")
    again = Brain.load(tmp_path / "brain.json")
    assert again.net == "abc" and np.allclose(again.fixes, alone.fixes, atol=1e-4)


def test_a_brain_from_version_2_still_loads(tmp_path):
    (tmp_path / "brain.json").write_text(json.dumps({"games": 3, "weights": [0.5] * SIZE}))
    brain = Brain.load(tmp_path / "brain.json")
    assert brain.games == 3 and not brain.fixes.any()


@needs_c
def test_the_real_net_can_be_read_and_likes_having_more_pieces():
    bot = thinker.thinker(Brain.blank())
    assert bot.version == 3
    assert bot.value(chess.Board("rnb1kbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")) > 1


@needs_c
def test_practice_makes_a_net(tmp_path):
    from chessbot.practice import practice

    brain = Brain.blank()
    brain.weights[:5] = [0.5, 1, 1.5, 2, 3.5]
    practice(brain, tmp_path / "new.net", rounds=2, seconds=2, threads=2, epochs=1)
    assert thinker.Thinker(brain, megabytes=8, net=tmp_path / "new.net").choose(chess.Board(), max_depth=3)
