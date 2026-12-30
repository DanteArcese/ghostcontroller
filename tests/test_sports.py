"""Basketball GM, ZenGM Baseball and ZenGM Hockey, and running several series side by side."""

import gzip
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from ghostcontroller import cartoon, cli, games, pipeline, report
from ghostcontroller.config import GhostError, load
from ghostcontroller.script import ITEMS, MONSTERS, SCENES, SPORTS, Line, fits
from ghostcontroller.store import Store, Video
from ghostcontroller.voice import Narrator

ROOT = Path(__file__).parents[1]
NEW = {"basketball_gm": "basketball", "zengm_baseball": "baseball", "zengm_hockey": "hockey"}


@pytest.fixture
def write(tmp_path):
    def write(game, number=1, result=None, script=None, final=False, events=None, series="run"):
        folder = tmp_path / "inbox" / series / f"season-{number:02d}"
        folder.mkdir(parents=True, exist_ok=True)
        raw = {
            "format": 1,
            "game": game,
            "series": {"id": series, "final": final},
            "season": {"number": number, "label": str(1961 + number)},
            "team": "Chicago Packers",
            "result": result or {"wins": 50, "losses": 32, "playoffs": "round_2"},
            "events": events or [{"type": "trade", "headline": "Trade for a center", "why": "He rebounds."}],
        }
        if script:
            raw["script"] = script
        (folder / "season.json").write_text(json.dumps(raw))
        return report.load(folder / "season.json")

    return write


def test_every_game_is_found_with_its_sport():
    found = {g.key: g.sport for g in games.all_games()}
    assert found == {"football_gm": "football", "chess": "chess", "minecraft": "minecraft", **NEW}


@pytest.mark.parametrize("key", NEW)
def test_a_good_report_has_no_problems(key, write):
    s = write(key)
    g = games.get(key)
    assert g.problems(s) == [] and g.scene_problems(s) == []
    assert g.short_title(s) == f"AI Went 50-32, Then Lost in Round 2 | {g.name} Season 1"
    assert g.spoken_outcome(s) == "50 and 32, lost in round 2"


@pytest.mark.parametrize("key", NEW)
def test_bad_results_are_listed(key, write):
    s = write(key, result={"wins": "lots", "losses": -1, "playoffs": "won"})
    wrong = " ".join(games.get(key).problems(s))
    assert "result.wins" in wrong and "result.losses" in wrong and "result.playoffs" in wrong


def test_hockey_records_ties_overtime_losses_and_points(write):
    hockey = games.get("zengm_hockey")
    s = write("zengm_hockey", result={"wins": 42, "losses": 26, "ties": 12, "otl": 1, "points": 97, "playoffs": "champion"})
    assert hockey.problems(s) == []
    assert hockey.record(s) == "42-26-12-1"
    assert hockey.spoken_outcome(s) == "42 and 26, with 12 ties and 1 overtime loss, won the championship"
    assert hockey.short_title(s) == "AI Went 42-26-12-1 and Won the Championship | ZenGM Hockey Season 1"
    assert hockey.big_text(s) == "CHAMPIONS"
    assert ("Points", "97") in hockey.result_beat(s).card[1]
    # Zeros are left out.
    s = write("zengm_hockey", result={"wins": 40, "losses": 30, "ties": 0, "otl": 12, "playoffs": "missed"})
    assert hockey.record(s) == "40-30-12"
    assert "points" in hockey.problems(write("zengm_hockey", result={"wins": 1, "losses": 1, "points": "x", "playoffs": "missed"}))[0]


def test_long_titles_name_the_sport(write):
    seasons = [write("basketball_gm", n, result={"wins": 60, "losses": 22, "playoffs": p}) for n, p in ((1, "champion"), (2, "final"))]
    assert games.get("basketball_gm").long_title(seasons) == "AI Ran a Basketball Team for 2 Seasons and Won 1 Championship | Basketball GM"
    seasons = [write("zengm_baseball", 1, result={"wins": 40, "losses": 120, "playoffs": "missed"})]
    assert games.get("zengm_baseball").long_title(seasons) == "AI Ran a Baseball Team for 1 Season (Best Year: 40-120) | ZenGM Baseball"


def test_scenes_from_another_sport_are_refused(write, write_season):
    bball = write("basketball_gm", script=[{"scene": "kick", "say": "A field goal?"}, {"scene": "dunk", "say": "Slam."}])
    assert games.get("basketball_gm").scene_problems(bball) == ["script line 1: scene kick is for football, not basketball"]
    football = report.load(write_season(script=[{"scene": "goal", "say": "Wrong sport."}]))
    assert games.get("football_gm").scene_problems(football) == ["script line 1: scene goal is for hockey, not football"]
    problems, good = pipeline.check([bball])
    assert not good and "scene kick" in problems[0]


def test_sport_scenes_are_marked_and_defaults_fit():
    for name, s in SCENES.items():
        assert set(s.sports) <= set(SPORTS), name
    assert {n for n, s in SCENES.items() if s.sports} == {"catch", "drop", "kick", "dunk", "shot", "block", "homer", "strikeout", "goal", "save", "capture", "checkmate", "promote", "clock", "handshake", "moves", "mine", "craft", "hideout", "portal", "dragon", "respawn"}
    for key, sport in NEW.items():
        g = games.get(key)
        for scene in [*g.scenes.values(), g.win_scene, g.loss_scene]:
            assert scene in SCENES and fits(scene, sport), (key, scene)


@pytest.mark.parametrize("key", NEW)
def test_games_without_a_script_get_their_own_sport(key, write, cfg):
    win = {"type": "game", "headline": "Beat Boston", "data": {"score": [["Chicago", 5], ["Boston", 3]]}, "importance": 9}
    loss = {"type": "game", "headline": "Lost to Boston", "data": {"score": [["Chicago", 2], ["Boston", 3]]}, "importance": 8}
    s = write(key, events=[win, loss, {"type": "award", "headline": "Rookie of the Year"}])
    g = games.get(key)
    story, speech = pipeline.short_story(Narrator(cfg), g, s, 55)
    assert story.sport == NEW[key] and len(speech) == len(story.lines)
    assert all(fits(x.scene, NEW[key]) for x in story.lines)
    assert g.scene(s.events[0]) == g.win_scene and g.scene(s.events[1]) == g.loss_scene
    assert g.mood(s.events[1]) == "sad"
    assert any(x.scene == "scoreboard" and x.score == [("Chicago", 5), ("Boston", 3)] for x in story.lines)


def test_chess_acts_out_how_the_game_was_won(write, cfg):
    def win(ending):
        return {"type": "win", "headline": "Win a rated game", "data": {"ending": ending}}

    draw = {"type": "draw", "headline": "Avoid losing"}
    s = write("chess", result={"text": "first win"}, events=[win("mate"), win("outoftime"), win("resign"), {"type": "win", "headline": "Win"}, draw])
    chess = games.get("chess")
    assert [chess.scene(e) for e in s.events] == ["checkmate", "clock", "celebrate", "celebrate", "handshake"]
    story, _ = pipeline.short_story(Narrator(cfg), chess, s, 55)
    assert story.sport == "chess" and all(fits(x.scene, "chess") for x in story.lines)
    assert all(fits(x, "chess") for x in chess.scenes.values())


MATE = {"fen": "rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2", "play": ["d8h4"], "black": True, "mate": True}


def test_chess_shorts_can_play_real_moves(write, cfg):
    s = write("chess", result={"text": "win"}, script=[{"scene": "moves", "say": "Mate.", "moves": MATE}])
    moves = s.script[0].moves
    story, speech = pipeline.short_story(Narrator(cfg), games.get("chess"), s, 55)
    assert cartoon.line_seconds(story.lines[0], speech[0]) >= moves.seconds
    drawn = cartoon.plan(story, speech)[0]["lines"][0]["moves"]
    assert drawn["fen"] == MATE["fen"] and drawn["mate"] and len(drawn["at"]) == 1
    for bad in ({"scene": "moves", "say": "Mate."}, {"scene": "moves", "say": "Mate.", "moves": {**MATE, "play": ["Qh4"]}}, {"scene": "talk", "say": "Mate.", "moves": MATE}):
        with pytest.raises(GhostError, match="moves"):
            write("chess", result={"text": "win"}, script=[bad])


def test_chess_waits_for_a_script(write, cfg, monkeypatch, capsys):
    made = []
    monkeypatch.setattr(pipeline, "_short", lambda cfg, store, voice, s: made.append(s.number))
    store = Store(cfg.library)

    def video(n, status):
        store.put(Video(f"chess/run/season-{n:02d}/short", "short", "T", "D", [], "a", "b", "old", status=status))

    for n, status in ((1, "uploaded"), (2, "ready"), (3, "ready"), (9, "ready")):
        video(n, status)
    plain = write("chess", 2, result={"text": "first win"})
    told = write("chess", 3, result={"text": "upset"}, script=[{"scene": "talk", "say": "Hi."}])
    assert pipeline.make(cfg, store, [plain, told]) == []
    assert made == [3]
    assert "season-02 waits for a script" in capsys.readouterr().out
    # Neither the plain Short nor one whose report is gone may be uploaded; what is on YouTube is kept.
    assert {k.split("/")[2] for k in store.videos} == {"season-01", "season-03"}


def test_minecraft_acts_out_its_milestones(write, cfg):
    moments = ["death", "night", "stone", "iron", "diamonds", "nether", "ender_eye", "stronghold", "the_end", "dragon", "record", "count", "lesson"]
    s = write("minecraft", result={"text": "found diamonds", "big": "DIAMONDS!"}, events=[{"type": t, "headline": f"The {t}"} for t in moments])
    minecraft = games.get("minecraft")
    assert minecraft.problems(s) == [] and minecraft.problems(write("minecraft", result={"wins": 1}))
    assert all(t in minecraft.scenes and fits(minecraft.scenes[t], "minecraft") for t in moments)
    assert minecraft.short_title(s) == "AI Learns Minecraft, Part 1: Found diamonds"
    assert minecraft.big_text(s) == "DIAMONDS!"
    story, _ = pipeline.short_story(Narrator(cfg), minecraft, s, 55)
    assert story.sport == "minecraft" and all(fits(x.scene, "minecraft") for x in story.lines)


def test_the_cartoon_is_told_the_sport_and_indoor_light(cfg):
    lines = [Line("talk", "Hi"), Line("dunk", "Slam")]
    speech = [Narrator(cfg).say(x.spoken) for x in lines]
    for sport, sky in (("basketball", "arena"), ("hockey", "arena"), ("chess", "arena"), ("baseball", "day"), ("football", "day"), ("minecraft", "day")):
        spec, _ = cartoon.plan(cartoon.Story("A", lines, thumb=lines[-1], sport=sport), speech)
        assert (spec["sport"], spec["sky"]) == (sport, sky)


def test_each_series_has_its_own_library_folder(cfg, write, write_season, monkeypatch):
    made = []
    monkeypatch.setattr(pipeline, "_short", lambda cfg, store, voice, s: made.append(s.key))
    seasons = [report.load(write_season(1)), write("basketball_gm", 1, series="wizards"), write("zengm_hockey", 1, series="stars", final=True)]
    assert pipeline.make(cfg, Store(cfg.library), seasons) == []
    assert made == ["football_gm/run/season-01", "basketball_gm/wizards/season-01", "zengm_hockey/stars/season-01"]


def video(key):
    return Video(key, "long" if key.endswith("long") else "short", key, "d", [], "x.mp4", "x.jpg", "f")


def test_posting_order_follows_the_series_order(cfg):
    cfg.series_order = ["football_gm/chargers-insane", "basketball_gm/wizards", "zengm_baseball/mets", "zengm_hockey/stars"]
    made = [
        "zengm_hockey/stars/season-01/short",
        "chess/match/season-01/short",
        "basketball_gm/wizards/season-01/short",
        "football_gm/chargers-insane/season-41/short",
        "basketball_gm/wizards/season-02/short",
        "zengm_baseball/mets/season-01/short",
        "football_gm/chargers-insane/long",
    ]
    assert [v.key for v in cli.queue(cfg, [video(k) for k in made])] == [
        "football_gm/chargers-insane/season-41/short",
        "football_gm/chargers-insane/long",
        "basketball_gm/wizards/season-01/short",
        "basketball_gm/wizards/season-02/short",
        "zengm_baseball/mets/season-01/short",
        "zengm_hockey/stars/season-01/short",
        "chess/match/season-01/short",
    ]
    cfg.series_order = []
    assert [v.key for v in cli.queue(cfg, [video(k) for k in made])] == made


def test_a_series_posts_by_season_number_even_if_one_was_made_first(cfg):
    cfg.series_order = ["minecraft/ghost-minecraft"]
    video = lambda n: Video(key=f"minecraft/ghost-minecraft/season-{n}/short", kind="short", title="", description="", tags=[], file="", thumbnail="", fingerprint="")
    assert [v.key.split("-")[-1] for v in cli.queue(cfg, [video(n) for n in ("09", "100", "01", "12", "11")])] == [
        "01/short", "09/short", "11/short", "12/short", "100/short",
    ]


def test_dry_run_lists_series_in_order(cfg, capsys):
    cfg.series_order = ["football_gm/chargers-insane", "basketball_gm/wizards"]
    store = Store(cfg.library)
    for k in ("basketball_gm/wizards/season-01/short", "football_gm/chargers-insane/season-41/short"):
        store.put(video(k))
    cli.do_upload(cfg, store, private=True, limit=1, dry_run=True)
    assert capsys.readouterr().out.startswith("football_gm/chargers-insane/season-41/short")


def test_series_order_setting(cfg, tmp_path):
    text = (tmp_path / "ghost.toml").read_text()
    (tmp_path / "ghost.toml").write_text(text + '\n[series]\norder = ["football_gm/run", "basketball_gm/wizards"]\n')
    assert load(tmp_path / "ghost.toml").series_order == ["football_gm/run", "basketball_gm/wizards"]
    (tmp_path / "ghost.toml").write_text(text + '\n[series]\norder = ["wizards"]\n')
    with pytest.raises(GhostError, match="football_gm/chargers-insane"):
        load(tmp_path / "ghost.toml")


def test_the_repo_settings_post_the_chargers_first():
    assert load(ROOT / "ghost.toml").series_order == [
        "football_gm/chargers-insane",
        "basketball_gm/wizards",
        "zengm_baseball/mets",
        "zengm_hockey/stars",
        "chess/ghost-chess",
        "minecraft/ghost-minecraft",
    ]


def test_check_command(cfg, write, capsys, monkeypatch):
    write("basketball_gm", script=[{"scene": "goal", "say": "Wrong sport."}])
    monkeypatch.chdir(cfg.root)
    assert cli.main(["check"]) == 1
    assert "scene goal is for hockey" in capsys.readouterr().err


def test_reports_in_the_repo_pass_their_checks():
    seasons, errors = report.find([ROOT / "inbox"])
    assert seasons and not errors
    assert pipeline.check(seasons)[0] == []


def test_guide_covers_every_game():
    guide = (ROOT / "docs" / "REPORT_FORMAT.md").read_text()
    for g in games.all_games():
        assert f"`{g.key}`" in guide and f"## {g.name}" in guide
    pages = ROOT / "docs" / "series"
    for name, key in (("wizards", "basketball_gm"), ("mets", "zengm_baseball"), ("stars", "zengm_hockey")):
        assert f"`{key}`" in (pages / f"{name}.md").read_text()


@pytest.mark.parametrize(
    "name, start, team",
    [("MLB-1962-real-history.json.gz", 1962, ("New York", "Mets")), ("NHL-1967-68-real-history.json.gz", 1968, ("Minnesota", "North Stars"))],
)
def test_league_files(name, start, team):
    league = json.loads(gzip.decompress((ROOT / "leagues" / name).read_bytes()))
    assert league["startingSeason"] == start
    assert team in {(t["region"], t["name"]) for t in league["teams"]}
    credits = (ROOT / "leagues" / "README.md").read_text()
    assert "CC BY-SA 3.0" in credits and "Hockey Databank" in credits


def test_every_scene_runs_in_every_sport_without_chrome(cfg, tmp_path):
    """The Chrome tests in test_cartoon.py draw the real pictures; this runs the same code where there is no Chrome."""
    node = shutil.which("node")
    if not node:
        pytest.skip("no Node here")
    assets = cartoon.ASSETS / "cartoon"
    shutil.copy(assets / "stage.js", tmp_path / "stage.js")
    (tmp_path / "three.min.js").write_text(
        f'export * from "{(assets / "three.min.js").as_uri()}";\n'
        f'import * as T from "{(assets / "three.min.js").as_uri()}";\n'
        "export class WebGLRenderer { constructor() { this.domElement = globalThis.fakeCanvas(); this.shadowMap = {}; }"
        " setPixelRatio() {} setSize() {} setClearColor() {} render(s, c) { globalThis.onRender(s, c, T); } }\n"
    )
    specs, said = [], Narrator(cfg).say("Some words")
    for sport in SPORTS:
        for version in range(4):
            lines = [
                Line(s, "Some *words*", label="L", options=[("A", True)], score=[("A", 1), ("B", 2)], mood="sad" if version % 2 else "")
                for s in SCENES
                if fits(s, sport)
            ]
            spec, _ = cartoon.plan(cartoon.Story("A", lines, thumb=lines[-1], sport=sport), [said] * len(lines))
            for x in spec["lines"]:
                x["version"] = version
                if sport == "minecraft" and version:
                    x["monster"] = MONSTERS[(version * 3 + spec["lines"].index(x)) % len(MONSTERS)]
                    x["items"] = list(ITEMS[(version * 6 + spec["lines"].index(x)) % len(ITEMS) :][:6])
            specs.append(spec)
    (tmp_path / "specs.json").write_text(json.dumps(specs))
    subprocess.run([node, str(ROOT / "tests" / "stage_check.mjs"), str(tmp_path / "stage.js"), str(tmp_path / "specs.json"), str(tmp_path / "out.json")], check=True, timeout=300)
    frames = json.loads((tmp_path / "out.json").read_text())
    assert {(f["sport"], f["scene"]) for f in frames} == {(sp, s) for sp in SPORTS for s in SCENES if fits(s, sp)}
    assert not [f for f in frames if f["broken"]]
    # The new scenes keep someone in the picture the whole time.
    for f in frames:
        if SCENES[f["scene"]].sports and f["scene"] not in ("catch", "drop", "kick"):
            assert any(abs(x) <= 1 and abs(y) <= 1 for x, y in f["seen"]), f


def test_a_minecraft_report_waits_for_its_script(cfg, write, monkeypatch, capsys):
    made = []
    monkeypatch.setattr(pipeline, "_short", lambda cfg, store, voice, s: made.append(s.number))
    store = Store(cfg.library)
    for n, status in ((1, "ready"), (2, "uploaded")):
        store.put(Video(f"minecraft/run/season-{n:02d}/short", "short", "Old", "d", ["t"], "1.mp4", "1.jpg", "f", status=status))
    result, script = {"text": "found iron"}, [{"scene": "talk", "say": "I found iron."}]
    seasons = [write("minecraft", 1, result), write("minecraft", 2, result), write("minecraft", 3, result, script)]
    pipeline.make(cfg, store, seasons, force=True)
    assert made == [3]
    assert list(store.videos) == ["minecraft/run/season-02/short"]  # a finished template Short leaves the queue
    assert "season-01 waits for a script" in capsys.readouterr().out


def test_minecraft_lines_name_monsters_and_items(write):
    line = {"scene": "tackle", "say": "I hit it with a hoe.", "monster": "drowned", "items": ["hoe"]}
    said = write("minecraft", 1, {"text": "died"}, [line]).script[0]
    assert (said.monster, said.items) == ("drowned", ["hoe"])
    with pytest.raises(GhostError, match=r"(?s)monster should be.*items should be"):
        write("minecraft", 2, {"text": "died"}, [{**line, "monster": "ghost", "items": ["sword"]}])


@pytest.mark.parametrize("game", ["chess", "minecraft"])
def test_making_one_short_keeps_the_others(game, write, cfg, monkeypatch):
    monkeypatch.setattr(pipeline, "_short", lambda *a: None)
    script = [{"scene": "talk", "say": "Hi."}]
    seasons = [write(game, n, {"text": "first win"}, script) for n in (1, 2, 3)]
    store = Store(cfg.library)
    for n in (1, 2, 3, 9):
        store.put(Video(f"{game}/run/season-{n:02d}/short", "short", "T", "D", [], "a", "b", "old"))
    seasons[2].path.write_text("{ half written")  # can't be read right now, but it isn't gone
    pipeline.make(cfg, store, [seasons[0]])
    # Season 9 has no report any more, so its Short may not be uploaded.
    assert {k.split("/")[2] for k in store.videos} == {"season-01", "season-02", "season-03"}
