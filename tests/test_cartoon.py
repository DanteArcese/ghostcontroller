import json
import multiprocessing
import os
import subprocess
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pytest
from PIL import Image

from ghostcontroller import cartoon, games, pipeline, report, sound
from ghostcontroller.config import GhostError
from ghostcontroller.script import ITEMS, MONSTERS, MOODS, SCENES, Line
from ghostcontroller.voice import Narrator

FOOTBALL = games.get("football_gm")


@pytest.fixture(scope="module")
def stage():
    try:
        with cartoon._Stage() as s:
            yield s
    except GhostError as e:
        if "Google Chrome is needed" not in str(e):
            raise
        pytest.skip("no Chrome here")


def story(cfg, lines):
    voice = Narrator(cfg)
    return cartoon.Story("Atlanta", lines, thumb=lines[-1]), [voice.say(x.spoken) for x in lines]


def test_python_and_the_stage_know_the_same_scenes(stage):
    assert set(stage.page.evaluate("sceneNames")) == set(SCENES)
    assert set(stage.page.evaluate("moodNames")) == set(MOODS)
    assert set(stage.page.evaluate("monsterNames")) == set(MONSTERS)
    assert set(stage.page.evaluate("itemNames")) == set(ITEMS)
    assert {e for s in SCENES.values() for _, e in s.effects} <= set(sound.EFFECTS)


def test_every_scene_draws_something_in_every_version(stage, cfg):
    errors = []
    stage.page.on("pageerror", lambda e: errors.append(e))
    for version in range(8):
        lines = [Line(s, "Some *words* here", label="Label", options=[("A", True), ("B", False)], score=[("A", 1), ("B", 2)]) for s in SCENES]
        spec, _ = cartoon.plan(*story(cfg, lines))
        for x in spec["lines"]:
            x["version"] = version
        stage.page.evaluate("s => setup(s)", spec)
        # Small copies are enough to see that a picture is there.
        looks = stage.page.evaluate("ts => ts.map(t => frame(t).length)", [x["start"] + x["dur"] * 0.7 for x in spec["lines"]])
        assert min(looks) > 60_000 and not errors


def test_a_real_short(stage, cfg, tmp_path):
    lines = [Line("run", "Go"), Line("trophy", "Won it")]
    s, speech = story(cfg, lines)
    out, still = tmp_path / "o" / "short.mp4", tmp_path / "o" / "short.jpg"
    # Workers start their own Chrome; the one in this test stays open meanwhile.
    seconds = cartoon.film(s, speech, out, still)
    probe = subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out)])
    video, audio = json.loads(probe)["streams"]
    assert (video["width"], video["height"]) == (1080, 1920) and audio["codec_type"] == "audio"
    assert abs(float(video["duration"]) - seconds) < 0.05
    assert Image.open(still).size == (1080, 1920)


def test_coach_pictures_have_a_clear_background(stage, tmp_path):
    # In its own process: one process can only drive one Chrome at a time.
    with ProcessPoolExecutor(1, multiprocessing.get_context("spawn")) as pool:
        folder = pool.submit(cartoon.sprites, "happy", tmp_path, 0.2).result()
    first = Image.open(sorted(folder.glob("*.png"))[0])
    assert first.size == (380, 380) and first.getpixel((2, 2))[3] == 0 and first.getpixel((190, 200))[3] == 255


def test_words_and_highlights():
    words = cartoon._words(Line("talk", "So we *went for it!* Rated *100*. OK"), 1.0, 2.0)
    assert [(w["w"], w["hot"]) for w in words] == [
        ("So", False), ("we", False), ("went", True), ("for", True), ("it!", True), ("Rated", False), ("100.", True), ("OK", False)
    ]  # fmt: skip
    times = [w["t"] for w in words]
    assert times[0] == 1.0 and times == sorted(times) and times[-1] < 3.0


def test_plan_covers_the_whole_video_and_cuts_long_speeches(cfg):
    lines = [Line("talk", "word " * 30), Line("win", "Yes"), Line("talk", "Bye")]
    s, speech = story(cfg, lines)
    spec, track = cartoon.plan(s, speech)
    got = spec["lines"]
    assert got[0]["start"] == 0 and sum(x["scene"] == "talk" for x in got) > 2
    for a, b in zip(got, got[1:], strict=False):
        assert a["start"] + a["dur"] == pytest.approx(b["start"])
    assert sum(len(x["words"]) for x in got) == 32
    assert len(track) / cartoon.RATE == pytest.approx(spec["seconds"], abs=0.01) and np.abs(track).max() <= 1
    assert got[0]["version"] != got[1]["version"]


def test_script_is_used_when_there_is_one(cfg, write_season):
    s = report.load(write_season(script=[{"scene": "run", "say": "We *ran*.", "rival": ["#112233", "#ffffff"]}, {"scene": "lose", "say": "Oh."}]))
    made, speech = pipeline.short_story(Narrator(cfg), FOOTBALL, s, 55)
    assert [x.say for x in made.lines] == ["We *ran*.", "Oh."] and len(speech) == 2
    assert made.lines[0].spoken == "We ran."


def test_script_that_is_too_long_is_reported_and_others_still_made(cfg, write_season):
    s = report.load(write_season(script=[{"scene": "talk", "say": "word " * 400}]))
    with pytest.raises(pipeline.TooLong, match="Shorten it"):
        pipeline.short_story(Narrator(cfg), FOOTBALL, s, 55)


def test_without_a_script_the_biggest_moments_fit_in_order(cfg, write_season):
    events = [{"type": "trade", "headline": f"Move {i}", "why": "word " * 20, "importance": 1 + i % 10} for i in range(30)]
    s = report.load(write_season(events=events))
    made, speech = pipeline.short_story(Narrator(cfg), FOOTBALL, s, 55)
    assert sum(map(cartoon.line_seconds, made.lines, speech)) + 0.5 <= 55
    order = [int(x.say.split()[1].strip(".")) for x in made.lines if x.scene == "trade"]
    assert order == sorted(order) and {9, 19, 29} <= set(order)


def test_plain_telling_of_a_game(write_season):
    game = {"type": "game", "headline": "Beat Dallas", "why": "First. Second.", "data": {"score": [["Atlanta", 24], ["Dallas", 17]]}}
    lines = FOOTBALL.event_lines(report.load(write_season(events=[game])).events[0])
    assert [x.scene for x in lines] == ["celebrate", "scoreboard", "talk", "talk"]
    assert lines[1].spoken == "Atlanta 24, Dallas 17."


def test_script_mistakes_are_all_listed(write_season):
    bad = [{"scene": "dance", "say": "Hi"}, {"scene": "talk"}, {"scene": "talk", "say": "x", "mood": "zen", "score": 3, "rival": "red"}]
    with pytest.raises(GhostError) as e:
        report.load(write_season(script=bad, colors=["purple", "gold"]))
    for part in ("line 1: scene", "line 2: say", "line 3: mood", "line 3: score", "line 3: rival", "colors should"):
        assert part in str(e.value)


def test_every_football_event_type_has_a_real_scene():
    assert set(FOOTBALL.scenes.values()) <= set(SCENES) and set(FOOTBALL.moods.values()) <= set(MOODS)


def test_rivals_never_wear_our_red():
    assert cartoon.rival_colors(("#d2452f", "#ffffff"))[0] != cartoon.rival_colors(("#5b2fc4", "#ffffff"))[0]


@pytest.mark.skipif(not os.environ.get("GHOST_BROWSER"), reason="checks the setting only where it is used")
def test_nothing_outside_the_stage_can_be_loaded(stage):
    assert stage.page.evaluate("fetch('https://example.com').then(() => 'loaded', () => 'blocked')") == "blocked"


def test_guide_lists_every_scene():
    guide = (cartoon.ASSETS.parents[1] / "docs" / "REPORT_FORMAT.md").read_text()
    assert all(f"| `{s}` |" in guide for s in SCENES)


def test_clip_for_a_full_video(tmp_path):
    lines = [Line("trade", ""), Line("talk", "", mood="smug")]
    spec = cartoon.clip_spec(cartoon.Story("Atlanta", lines, lines[0]), [0.4, 0.4], 3)
    first = cartoon.clips([spec, spec], tmp_path)
    assert first[0] == first[1] and [p.name for p in tmp_path.iterdir()] == [first[0].name]
    info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-count_frames", "-of", "json", str(first[0])]))
    video = info["streams"][0]
    assert (video["width"], video["height"], int(video["nb_read_frames"])) == (*cartoon.CLIP_SIZE, 12)
    stamp = first[0].stat().st_mtime_ns
    assert cartoon.clips([spec], tmp_path)[0].stat().st_mtime_ns == stamp  # kept, not drawn again
