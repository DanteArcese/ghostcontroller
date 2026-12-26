import json
import subprocess

import numpy as np
import pytest
from PIL import Image

from ghostcontroller import cartoon, draw, pipeline, render, report
from ghostcontroller.games import Beat
from ghostcontroller.render import WIDE, Scene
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

    def sprites(mood, folder):
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def film(story, speech, out, still, music=None):
        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=s=1080x1920:d=0.2", "-f", "lavfi", "-i", "sine=d=0.2"]
        subprocess.check_call([*cmd, "-pix_fmt", "yuv420p", str(out)])
        Image.new("RGB", (1080, 1920)).save(still)

    # test_cartoon.py covers the real ones, which need Chrome.
    monkeypatch.setattr(cartoon, "sprites", sprites)
    monkeypatch.setattr(cartoon, "film", film)
    monkeypatch.setattr(Narrator, "_speak", lambda self, text, speed: np.sin(np.arange(2400, dtype=np.float32) / 9))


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


def test_new_title_does_not_remake_the_short(cfg, write_season, quick, monkeypatch):
    path = write_season()
    store = Store(cfg.library)
    pipeline.make(cfg, store, report.find(cfg.report_folders)[0])
    monkeypatch.setattr(pipeline, "_short", lambda *a: pytest.fail("remade"))
    raw = json.loads(path.read_text())
    path.write_text(json.dumps({**raw, "title": "Better title", "summary": "Better summary."}))
    assert not pipeline.make(cfg, store, report.find(cfg.report_folders)[0])
    short = next(v for v in Store(cfg.library).videos.values() if v.kind == "short")
    assert short.title == "Better title" and short.description.startswith("Better summary.")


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


def test_coach_pops_in_and_leaves(tmp_path):
    for i in range(48):
        Image.new("RGBA", (380, 380), "red").save(tmp_path / f"{i:03d}.png")
    corner = (1700, 1000)
    seen = [f.getpixel(corner) == (255, 0, 0) for f in render.frames(Scene(Beat("A", "Hi"), ghost=tmp_path), WIDE, 150)]
    assert not seen[0] and seen[60] and not seen[-1]


def test_clip_plays_then_holds(tmp_path):
    clip = tmp_path / "c.mp4"
    subprocess.check_call(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=d=0.5:s=640x360:r=30", str(clip)])
    scene = Scene(Beat("GAME", "Clip", media=Media(clip)))
    shots = list(render._media(scene.beat, WIDE, 30))
    assert len(shots) == 30 and shots[0].size == WIDE.media[2:] and shots[-1] is None


def test_emoji_and_accents():
    assert draw.clean("José 🏈 wins", draw.body(30)) == "José wins"
    assert draw.clean("José 🏈 wins", draw.display(30)) == "José wins"
