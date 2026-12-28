import subprocess

import pytest
from PIL import Image

from ghostcontroller import cartoon, film, music, pipeline, report
from ghostcontroller.config import GhostError
from ghostcontroller.script import MOODS, SCENES
from ghostcontroller.store import Store
from ghostcontroller.voice import Narrator

SCRIPT = """# An AI Ran a Team

- Thumbnail big: FIRED
- Description: What a run.
- Team Atlanta: #aa2222 #ffffff
- Team Denver: #ee7722 #112244

## The start

[[talk team=Atlanta year=2026 titles=0]]
Hello there. This is *my* team.

It is a good team.

[[trade vs=Denver label="Bye, Joe"]]
I trade Joe.

## The end

[[seasons upto=2]]
Two seasons.

## Notes

[[nonsense]] is fine down here.
"""


@pytest.fixture
def script(cfg):
    path = cfg.root / "films" / "run.md"
    path.parent.mkdir()
    path.write_text(SCRIPT)
    return path


@pytest.fixture
def seasons(cfg, write_season):
    write_season(1)
    write_season(2, final=True, playoffs="champion")
    return report.find(cfg.report_folders)[0]


def test_reading_a_script(script, cfg):
    f = film.load(script, cfg.root)
    assert f.title == "An AI Ran a Team" and f.settings["Thumbnail big"] == "FIRED"
    assert [s.kind for s in f.shots] == ["talk", "trade", "seasons"]
    assert f.shots[0].text == ["Hello there. This is *my* team.", "It is a good team."]
    assert f.chapters == [(0, "The start"), (2, "The end")]


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("[[trade", "[[tradee", 'called "tradee"'),
        ("vs=Denver", "vs=Dallas", 'the team "Dallas" has no colours'),
        ("titles=0", "title5=0", '"title5" is not a setting'),
        ("titles=0", "mood=hangry", '"hangry" is not a mood'),
        ("titles=0", "music=polka", '"polka" is not a kind of music'),
        ("titles=0", "file=no.png", "no picture no.png"),
        ("Two seasons.", "", "no words"),
        ("[[seasons upto=2]]", '[[calendar pages="1992,1993"]]', "three parts"),
    ],
)
def test_mistakes_are_explained(script, cfg, old, new, problem):
    script.write_text(SCRIPT.replace(old, new))
    with pytest.raises(GhostError, match=problem):
        film.load(script, cfg.root)


def test_shots_fill_the_sound_exactly(script, cfg, seasons):
    f = film.load(script, cfg.root)
    specs, track, starts = film.plan(f, seasons, "football", Narrator(cfg), {})
    assert len(track) == round(sum(s["frames"] for s in specs) / film.FPS * 24000)
    assert starts == sorted(starts) and starts[0] == 0
    trade = next(s for s in specs if s.get("scene") == "trade")
    assert trade["rival"] == ("#ee7722", "#112244") and trade["label"] == "BYE, JOE" and trade["year"] == "2026"
    assert specs[-1]["results"] == ["", "title"]


def test_scores_can_be_words(script, cfg, seasons):
    script.write_text(SCRIPT.replace("titles=0", 'score="Us|1st / Them|-3"'))
    specs, _, _ = film.plan(film.load(script, cfg.root), seasons, "football", Narrator(cfg), {})
    assert specs[0]["score"] == [["Us", "1st"], ["Them", -3]]


def test_music_is_quiet_and_the_right_length():
    tune = music.track(3, [(0, "calm"), (1.5, "none")])
    assert len(tune) == 3 * 24000 and 0 < abs(tune).max() < 0.2


@pytest.fixture
def stage():
    try:
        with cartoon._Stage("film.html") as s:
            yield s
    except GhostError as e:
        if "Google Chrome is needed" not in str(e):
            raise
        pytest.skip("no Chrome here")


def test_python_and_the_page_know_the_same_scenes(stage):
    assert set(stage.page.evaluate("filmScenes")) == set(SCENES) | set(film.FILM_SCENES)
    assert set(stage.page.evaluate("filmCards")) == set(film.CARDS)
    assert set(stage.page.evaluate("moodNames")) == set(MOODS)


def test_the_shelf_holds_many_titles(stage):
    for count in (1, 15, 16, 24, 30):
        look = {"scene": "shelf", "count": count, "colors": ["#222222", "#ffffff"], "rival": ["#ffffff", "#222222"], "name": "", "sport": "baseball"}
        stage.page.evaluate("s => shot(s)", {**look, "sky": "day", "version": 0, "at": [0], "dur": 2, "frames": 2})
        assert stage.page.evaluate("shotFrame(1)")


def test_a_real_full_video(script, cfg, seasons):
    try:
        cartoon._Stage().__enter__().__exit__(None, None, None)
    except GhostError as e:
        if "Google Chrome is needed" not in str(e):
            raise
        pytest.skip("no Chrome here")
    script.write_text(SCRIPT.replace("Hello there. This is *my* team.\n\nIt is a good team.", "Hi."))
    store = Store(cfg.library)
    found = pipeline.find_film(cfg, "run", seasons)
    pipeline._film(cfg, store, Narrator(cfg), "football_gm/run", seasons, found)
    video = store.videos["football_gm/run/long"]
    assert video.title == "An AI Ran a Team" and video.description.startswith("What a run.")
    size = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of", "csv=p=0", cfg.library / video.file],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert size == "1920,1080"
    with Image.open(cfg.library / video.thumbnail) as im:
        assert im.size == (1280, 720)
    assert not pipeline._needed(store, video.key, pipeline._film_print(cfg, found, seasons), False, [])
