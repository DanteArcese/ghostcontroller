import json
import pickle
import subprocess

import numpy as np
import pytest

from ghostcontroller import draw, pipeline, render, report
from ghostcontroller.games import Beat
from ghostcontroller.render import TALL, WIDE, Scene
from ghostcontroller.report import Media
from ghostcontroller.store import Store
from ghostcontroller.voice import Narrator


def probe(path):
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]
    )
    return json.loads(out)


@pytest.fixture
def quick(monkeypatch):
    """Keep scenes to a fraction of a second. Workers get frame counts, so this reaches them."""
    monkeypatch.setattr(Scene, "seconds", lambda self: 0.5)
    monkeypatch.setattr(Narrator, "_speak", lambda self, text: np.sin(np.arange(2400, dtype=np.float32) / 9))


def test_season_and_series_make_the_right_videos(cfg, write_season, quick, tmp_path):
    write_season(1)
    write_season(2, final=True, playoffs="champion")
    seasons, errors = report.find(cfg.report_folders)
    store = Store(cfg.library)
    assert not errors and not pipeline.make(cfg, store, seasons)
    assert set(store.videos) == {f"football_gm/run/{k}" for k in ("season-01/short", "season-02/short", "long")}
    sizes = {"short": (1080, 1920), "long": (1920, 1080)}
    for v in store.videos.values():
        info = probe(cfg.library / v.file)
        video = info["streams"][0]
        assert (video["width"], video["height"]) == sizes[v.kind]
        assert info["streams"][1]["codec_type"] == "audio"
        assert (cfg.library / v.thumbnail).stat().st_size < 2_000_000

    # Nothing changed: nothing is remade.
    stamp = {k: (cfg.library / v.file).stat().st_mtime_ns for k, v in store.videos.items()}
    pipeline.make(cfg, Store(cfg.library), seasons)
    assert stamp == {k: (cfg.library / v.file).stat().st_mtime_ns for k, v in store.videos.items()}


def test_final_series_with_a_gap_is_reported(cfg, write_season, quick):
    write_season(1)
    write_season(3, final=True)
    store = Store(cfg.library)
    problems = pipeline.make(cfg, store, report.find(cfg.report_folders)[0])
    assert "season 2 is missing" in problems[0]
    assert not any(v.kind == "long" for v in store.videos.values())


def test_uploaded_video_is_never_remade(cfg, write_season, quick):
    write_season(1)
    store = Store(cfg.library)
    pipeline.make(cfg, store, report.find(cfg.report_folders)[0])
    v = store.videos["football_gm/run/season-01/short"]
    v.status, v.video_id = "uploaded", "abc"
    store.put(v)
    write_season(1, wins=17, losses=0)
    problems = pipeline.make(cfg, store, report.find(cfg.report_folders)[0], force=True)
    assert "already on YouTube" in problems[0]
    assert store.videos[v.key].video_id == "abc"


def test_short_stays_under_the_limit_and_in_order(cfg, write_season):
    events = [{"type": "trade", "headline": f"Move {i}", "why": "word " * 20, "importance": 1 + i % 10} for i in range(30)]
    s = report.load(write_season(events=events))
    scenes = pipeline.short_scenes(Narrator(cfg), pipeline.games.get("football_gm"), s, 55)
    assert sum(x.seconds() for x in scenes) <= 55
    order = [int(x.beat.headline.split()[1]) for x in scenes[1:-1]]
    assert order == sorted(order) and {9, 19, 29} <= set(order)


def test_layouts_survive_being_sent_to_a_worker():
    assert pickle.loads(pickle.dumps(TALL)).tall and not pickle.loads(pickle.dumps(WIDE)).tall


def loudness(path, start, length):
    r = subprocess.run(
        ["ffmpeg", "-hide_banner", "-ss", str(start), "-t", str(length), "-i", str(path), "-af", "volumedetect", "-vn", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    return float(r.stderr.split("mean_volume:")[1].split("dB")[0])


@pytest.mark.parametrize("with_music", [False, True])
def test_voice_is_heard_in_its_scene_and_over_music(cfg, tmp_path, with_music):
    music = tmp_path / "music.wav"
    subprocess.check_call(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=f=500:d=2", str(music)])
    said = Narrator(cfg).say("Some words that take a while to say out loud.")  # 3 seconds
    scenes = [Scene(Beat("A", "Quiet")), Scene(Beat("B", "Loud"), speech=said)]
    out = tmp_path / "v.mp4"
    starts = render.render(scenes, WIDE, out, music if with_music else None)
    quiet, loud = loudness(out, 1, 2), loudness(out, starts[1] + 0.8, 2)
    assert loud > -25 and loud > quiet + 12
    assert (quiet > -50) == with_music
    lengths = [float(s["duration"]) for s in probe(out)["streams"]]
    assert abs(lengths[0] - lengths[1]) < 0.1


def test_captions_follow_the_voice(cfg):
    beat = Beat("TRADE", "Short headline", "one two three four five six")
    scene = Scene(beat, speech=Narrator(cfg).say(beat.script))
    times = render._word_times(scene, beat.why.split(), round(scene.seconds() * render.FPS))
    spoken_until = (render.LEAD + scene.speech.seconds) * render.FPS
    assert times == sorted(times) and times[0] > render.LEAD * render.FPS and times[-1] < spoken_until


def test_all_text_is_on_screen_by_the_end():
    layout = TALL
    beat = Beat("TRADE", "A " + "very long headline " * 6, "Reason word " * 60, [("Option " * 20, i == 0) for i in range(4)])
    beat.card = ("score", [("A", 1), ("B", 2)])
    from PIL import Image, ImageDraw

    words = render._text(ImageDraw.Draw(Image.new("RGB", layout.size)), beat, layout)
    x, y, w, h = layout.text
    for (wx, wy), word, font in words:
        assert x <= wx and wx + font.getlength(word) <= x + w + 1 and y <= wy <= y + h


def test_clip_plays_then_holds(tmp_path):
    clip = tmp_path / "c.mp4"
    subprocess.check_call(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=d=0.5:s=640x360:r=30", str(clip)])
    scene = Scene(Beat("GAME", "Clip", media=Media(clip)))
    shots = list(render._media(scene.beat, WIDE, 30))
    assert len(shots) == 30 and shots[0].size == WIDE.media[2:] and shots[-1] is None


def test_emoji_and_accents():
    assert draw.clean("José 🏈 wins", draw.body(30)) == "José wins"
    assert draw.clean("José 🏈 wins", draw.display(30)) == "José wins"
