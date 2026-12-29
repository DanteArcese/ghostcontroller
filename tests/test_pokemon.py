"""Pokémon LeafGreen: checks, words and pictures."""

import json
from pathlib import Path

import pytest

from ghostcontroller import cartoon, games, pipeline, report
from ghostcontroller.config import GhostError
from ghostcontroller.script import SCENES, TYPES, fits
from ghostcontroller.voice import Narrator

ROOT = Path(__file__).parents[1]
GAME = games.get("pokemon_leafgreen")
SCORE = [["Ghost", 3], ["Brock", 0]]
GYM = {"type": "gym_win", "headline": "Beat Brock", "data": {"leader": "Brock", "pokemon": {"name": "Squirtle", "type": "water"}, "score": SCORE}}
LOSS = {"type": "loss", "headline": "Lose Gust", "data": {"pokemon": {"name": "Pidgey", "type": "flying"}}}


@pytest.fixture
def write(tmp_path):
    def write(milestone, events, number=1, script=None, **result):
        raw = {
            "format": 1,
            "game": "pokemon_leafgreen",
            "series": {"id": "nuzlocke"},
            "season": {"number": number},
            "team": "Ghost",
            "result": {"milestone": milestone, "text": "beat Brock", "badges": 1, "alive": 3, "lost": 1, **result},
            "events": events,
            "script": script,
        }
        path = tmp_path / f"{number}.json"
        path.write_text(json.dumps(raw))
        return report.load(path)

    return write


def test_words(write):
    s = write("gym", [GYM])
    assert GAME.problems(s) == []
    assert GAME.short_title(s) == "Beat Brock | AI Plays a Pokémon Nuzlocke, Part 1"
    assert GAME.big_text(s) == "Badge 1"
    assert GAME.big_text(write("loss", [LOSS])) == "R.I.P."
    assert GAME.big_text(write("other", [GYM], number=4)) == "Part 4"
    assert GAME.big_text(write("other", [GYM], big="FIRST CATCH")) == "FIRST CATCH"


def test_problems_are_listed(write):
    wrong = GAME.problems(write("loss", [GYM], badges=9, alive=-1, text=""))
    for part in ("result.text", "result.badges", "result.alive", "no loss event"):
        assert any(part in p for p in wrong), part
    assert "data.leader" in GAME.problems(write("gym", [{"type": "gym_win", "headline": "x"}]))[0]
    assert "data.pokemon.name" in GAME.problems(write("loss", [{"type": "loss", "headline": "x", "data": {"pokemon": "Gust"}}]))[0]
    assert "result.milestone" in GAME.problems(write(["gym"], [GYM]))[0]
    assert "alive should be 0" in GAME.problems(write("wiped_out", [{"type": "wiped_out", "headline": "x"}]))[0]
    odd = {"type": "battle", "headline": "x", "data": {"foe": {"name": "x", "type": "fairy"}, "score": [1, 2]}}
    assert len(GAME.problems(write("other", [odd]))) == 2


def test_plain_telling_shows_the_right_type(write, cfg):
    story, _ = pipeline.short_story(Narrator(cfg), GAME, write("loss", [GYM, LOSS]), 55)
    scenes = [(x.scene, x.type) for x in story.lines]
    assert scenes == [("team", ""), ("badge", "water"), ("scoreboard", ""), ("faint", "flying"), ("faint", "flying")]
    assert story.lines[0].spoken.endswith("part 1.") and story.lines[-1].mood == "sad"
    assert story.lines[-1].spoken == "1 badge, 3 alive, 1 gone for good."


def test_battles_show_who_won(write):
    def battle(ours, theirs):
        return {"type": "battle", "headline": "Fight", "data": {"score": [["Ghost", ours], ["Rival", theirs]]}}

    events = write("other", [battle(2, 0), battle(0, 2), battle(1, 1)]).events
    assert [(GAME.scene(e), GAME.mood(e)) for e in events] == [("attack", "happy"), ("attack", "sad"), ("battle", "shocked")]
    assert all(fits(s, "pokemon") and s in SCENES for s in GAME.scenes.values())


def test_types_in_a_script(write):
    s = write("gym", [GYM], script=[{"scene": "attack", "say": "Splash.", "type": "water", "foe": "rock"}])
    assert (s.script[0].type, s.script[0].foe) == ("water", "rock")
    with pytest.raises(GhostError, match="line 1: foe should be one of"):
        write("gym", [GYM], script=[{"scene": "attack", "say": "Splash.", "foe": "fairy"}])


def test_the_stage_draws_every_type():
    stage = (cartoon.ASSETS / "cartoon" / "stage.js").read_text()
    colors = stage.split("const TYPES = {")[1].split("}")[0]
    assert all(f"{t}: 0x" in colors for t in TYPES)
    looks = stage.split("const PERKS = ")[1].split("let mirror")[0]
    assert all(f"    {t}(g)" in looks or f"    {t}: (g)" in looks for t in TYPES)


def test_samples_can_never_be_uploaded():
    seasons, errors = report.find([ROOT / "examples" / "pokemon_leafgreen"])
    assert len(seasons) == 3 and not errors and all(s.sample for s in seasons)
    assert pipeline.check(seasons)[0] == []
