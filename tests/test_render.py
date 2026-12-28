import json
import subprocess

import numpy as np
import pytest
from PIL import Image

from ghostcontroller import cartoon, draw, games, pipeline, render, report
from ghostcontroller.games import Beat
from ghostcontroller.render import WIDE, Scene
from ghostcontroller.report import Media
from ghostcontroller.store import Store, Video
from ghostcontroller.voice import Narrator, Speech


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

    def clips(specs, folder):
        folder.mkdir(parents=True, exist_ok=True)
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=s=1280x560:r=15:d=0.4", "-pix_fmt", "yuv420p"]
        subprocess.check_call([*cmd, str(folder / "c.mp4")])
        return [folder / "c.mp4" for _ in specs]

    # test_cartoon.py covers the real ones, which need Chrome.
    monkeypatch.setattr(cartoon, "sprites", sprites)
    monkeypatch.setattr(cartoon, "film", film)
    monkeypatch.setattr(cartoon, "clips", clips)
    monkeypatch.setattr(Narrator, "_speak", lambda self, text, speed: np.sin(np.arange(2400, dtype=np.float32) / 9))


def test_season_and_series_make_the_right_videos(cfg, write_season, quick, monkeypatch):
    def make_film(cfg, store, voice, name, group, script):
        pipeline._long(cfg, store, voice, name, group)  # quick, and test_film.py covers the real one
        video = store.videos[f"{name}/long"]
        video.fingerprint = pipeline._film_print(cfg, script, group)
        store.put(video)

    monkeypatch.setattr(pipeline, "_film", make_film)
    (cfg.root / "films").mkdir()
    (cfg.root / "films" / "run.md").write_text("# A Title\n\n[[talk]]\nHello.\n")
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


def test_no_full_video_without_a_script(cfg, write_season, quick, capsys):
    write_season(1, final=True)
    seasons = report.find(cfg.report_folders)[0]
    store = Store(cfg.library)
    key = "football_gm/run/long"
    old = Video(key, "long", "Old", "d", [], "x.mp4", "x.jpg", "f")
    store.put(old)
    assert not pipeline.make(cfg, store, seasons)
    assert set(Store(cfg.library).videos) == {"football_gm/run/season-01/short"}
    assert "waits for a script: films/run.md" in capsys.readouterr().out
    # One that is on YouTube already is still remembered, so nothing uploads twice.
    old.status = "uploaded"
    store.put(old)
    pipeline.make(cfg, store, seasons)
    assert key in Store(cfg.library).videos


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


def test_full_video_draws_a_cartoon_only_where_there_is_no_picture(cfg, write_season):
    events = [
        {"type": "trade", "headline": "Trade a star", "why": "He was getting old and his contract was much too long for us."},
        {"type": "standings", "headline": "Start two and five", "why": "Everyone was hurt."},
        {"type": "game", "headline": "Beat Dallas", "data": {"score": [["Atlanta", 24], ["Dallas", 17]]}},
    ]
    season = report.load(write_season(events=events))
    voice = type("Voice", (), {"say": lambda self, text, words=None: Speech(None, len(text) / 15)})()
    scenes = [s for s in pipeline.long_scenes(voice, games.get("football_gm"), [season])[0] if s.style == "beat"]
    assert [bool(s.cartoon) for s in scenes[:3]] == [True, True, False]
    trade, standings = scenes[0].cartoon, scenes[1].cartoon
    assert {x["scene"] for x in trade["lines"][1:]} == {"talk"} and trade["lines"][0]["scene"] == "trade"
    # No mood in the report, so the coach does not pretend to be happy about it.
    assert [x["scene"] for x in standings["lines"]] == ["scoreboard"]
    assert trade["seconds"] == pytest.approx(scenes[0].seconds())


def test_long_runs_end_with_totals_and_name_no_single_team(cfg, write_season):
    seasons = []
    for n in range(1, 17):
        s = report.load(write_season(n, playoffs="champion" if n % 2 else "missed"))
        s.team = "Bears" if n < 9 else "Jets"
        seasons.append(s)
    voice = type("Voice", (), {"say": lambda self, text, words=None: Speech(None, 3)})()
    scenes, _ = pipeline.long_scenes(voice, games.get("football_gm"), seasons)
    assert scenes[0].beat.headline == "AI runs a team for 16 seasons"
    assert scenes[-1].beat.headline == "16 seasons, 8 championships"


def test_chapter_times():
    assert [pipeline._clock(t) for t in (0, 65, 3599.9, 3600, 3723)] == ["00:00", "01:05", "59:59", "1:00:00", "1:02:03"]
