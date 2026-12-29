"""Shorts, and cartoon pieces for full videos: ghosts act out a script while the coach tells the story.

The drawing happens in assets/cartoon/stage.js (three.js) inside a hidden Chrome window.
This file plans the timing, asks Chrome for each frame and hands them to ffmpeg.
"""

import base64
import colorsys
import hashlib
import json
import multiprocessing
import os
import re
import sys
import tempfile
import zlib
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

import numpy as np

from . import render, sound
from .config import GhostError
from .script import SCENES, Line
from .voice import RATE, Speech, read_wav

FPS = render.FPS
GAP = 0.12  # pause between lines
SPEED = 1.12  # Shorts are spoken a little faster than full videos
ASSETS = Path(__file__).parent / "assets"
SITE = "http://stage.ghost/"  # not a real address: answered from ASSETS, and nothing else is reachable
TEAM_COLORS = [("#5b2fc4", "#f2b632"), ("#1f62d1", "#ffffff"), ("#d2452f", "#ffe3b0"), ("#128a6a", "#f4e04d"), ("#e07b1a", "#22304f"), ("#22304f", "#7df0be")]


@dataclass
class Story:
    name: str
    lines: list[Line]
    thumb: Line
    colors: tuple[str, str] | None = None
    number: int = 1
    sport: str = "football"  # the venue: a stadium, court, ballpark, rink, chessboard or open country


INDOORS = {"basketball", "hockey", "chess"}


def team_colors(name: str) -> tuple[str, str]:
    return TEAM_COLORS[zlib.crc32(name.encode()) % len(TEAM_COLORS)]


def rival_colors(ours: tuple[str, str]) -> tuple[str, str]:
    """Red, unless we are red."""
    r, g, b = (int(ours[0][i : i + 2], 16) / 255 for i in (1, 3, 5))
    hue, strength, _ = colorsys.rgb_to_hsv(r, g, b)
    return ("#1f62d1", "#ffffff") if strength > 0.3 and (hue < 0.1 or hue > 0.9) else ("#d63b3b", "#ffffff")


def line_seconds(line: Line, speech: Speech) -> float:
    s = SCENES[line.scene]
    return max(speech.seconds + GAP + s.beat, s.shortest, line.moves.seconds if line.moves else 0)


def _words(line: Line, start: float, seconds: float) -> list[dict]:
    """When each word is said, judged by its length. Digits take longer to say than letters."""
    words, hot = [], False
    for chunk in re.split(r"(\*)", line.say):
        if chunk == "*":
            hot = not hot
            continue
        for w in chunk.split():
            # Punctuation left over after a closing star belongs to the word before it.
            if words and not re.search(r"\w", w):
                words[-1]["w"] += w
            else:
                words.append({"w": w, "hot": hot})
    weights = [2 + sum(5 if c.isdigit() else 1 for c in w["w"]) for w in words]
    at = 0
    for w, weight in zip(words, weights, strict=True):
        w["t"] = start + seconds * at / sum(weights)
        at += weight
    return words


def plan(story: Story, speech: list[Speech]) -> tuple[dict, np.ndarray]:
    """The spec stage.js draws from, and the finished sound."""
    ours = story.colors or team_colors(story.name)
    rival = rival_colors(ours)
    lines, crowd, effects, voices, used = [], [], [], [], {}
    start = 0.0

    def entry(line: Line, version: int) -> dict:
        return {
            "scene": line.scene,
            "label": line.label.upper(),
            "mood": line.mood,
            "score": line.score,
            "note": line.note.upper(),
            "options": [{"label": text, "chosen": chosen} for text, chosen in line.options[:4]],
            "moves": line.moves and {"fen": line.moves.fen, "play": line.moves.play, "black": line.moves.black, "mate": line.moves.mate, "at": line.moves.at},
            "rival": rival,
            "version": version,
            "monster": line.monster,
            "items": line.items or None,
        }

    for i, (line, said) in enumerate(zip(story.lines, speech, strict=True)):
        scene = SCENES[line.scene]
        rival = line.rival or rival
        seconds = line_seconds(line, said) + (0.5 if i == len(story.lines) - 1 else 0)
        words = _words(line, start, said.seconds)
        # A long speech to the camera is cut into different angles.
        cuts = max(1, round(seconds / 2.8)) if line.scene == "talk" else 1
        for c in range(cuts):
            # Steps of 3 change both the side and the staging each time a scene comes back.
            version = story.number * 5 + used.get(line.scene, 0) * 3
            used[line.scene] = used.get(line.scene, 0) + 1
            a, b = start + seconds * c / cuts, start + seconds * (c + 1) / cuts
            some = [w for w in words if (a <= w["t"] or c == 0) and (w["t"] < b or c == cuts - 1)]
            lines.append({**entry(line, version), "start": a, "dur": b - a, "words": some})
            if a > 0:
                effects.append((a - 0.05, "swish"))
        if line.label:
            effects.append((start + min(0.35, seconds * 0.25), "pop"))
        effects += [(start + at, name) for at, name in scene.effects]
        if line.moves:
            effects += [(start + at + line.moves.LANDS - 0.05, "thud") for at in line.moves.at]
            if line.moves.mate:
                effects.append((start + line.moves.at[-1] + line.moves.LANDS + 0.45, "thud"))
        crowd.append((start, seconds, scene.crowd))
        voices.append((start, said.path))
        start += seconds

    mix = np.zeros(round(start * RATE), np.float32)
    for at, path in voices:
        i, heard = round(at * RATE), read_wav(path)
        heard = heard[: len(mix) - i]
        mix[i : i + len(heard)] = heard
    mix = mix / max(0.05, np.abs(mix).max()) * 0.85 + sound.track(start, crowd, effects)[: len(mix)]
    spec = {
        "name": story.name.upper(),
        "colors": ours,
        "sport": story.sport,
        "sky": "arena" if story.sport in INDOORS else ("day", "sunset", "night")[(story.number - 1) % 3],
        "seconds": start,
        "lines": lines,
        "thumb": {**entry(story.thumb, story.number * 2), "start": 0, "dur": 2, "words": []},
    }
    return spec, mix / max(1, np.abs(mix).max())


CLIP_FPS, CLIP_SIZE = 15, (1280, 560)  # the shape of the picture area in full videos; it is scaled up there


def clip_spec(story: Story, seconds: list[float], version: int) -> dict:
    """What a silent, wordless piece of cartoon for a full video shows: each line's scene, for that long."""
    ours = story.colors or team_colors(story.name)
    lines, start = [], 0.0
    for i, (line, dur) in enumerate(zip(story.lines, seconds, strict=True)):
        look = {"scene": line.scene, "mood": line.mood, "rival": line.rival or rival_colors(ours), "version": version + i}
        lines.append({**look, "start": start, "dur": dur})
        start += dur
    sky = "arena" if story.sport in INDOORS else ("day", "sunset", "night")[(story.number - 1) % 3]
    return {"name": story.name.upper(), "colors": ours, "sport": story.sport, "sky": sky, "seconds": start, "lines": lines, "wide": CLIP_SIZE}


def clips(specs: list[dict], folder: Path) -> list[Path]:
    """Draw every clip that is not in the folder yet, several at a time."""
    render.need_ffmpeg()
    folder.mkdir(parents=True, exist_ok=True)
    paths = [folder / f"{hashlib.sha256(json.dumps(s, sort_keys=True).encode()).hexdigest()[:24]}.mp4" for s in specs]
    todo = [(s, p) for p, s in dict(zip(paths, specs, strict=True)).items() if not p.exists()]
    if todo:
        workers = max(1, min(4, os.cpu_count() or 1, len(todo)))
        with ProcessPoolExecutor(workers, multiprocessing.get_context("spawn")) as pool:
            list(pool.map(_shoot_clips, [todo[i::workers] for i in range(workers)]))
    return paths


def _shoot_clips(todo: list[tuple[dict, Path]]) -> None:
    with _Stage() as stage:
        for spec, out in todo:
            stage.page.evaluate("s => setup(s)", spec)
            count = max(1, round(spec["seconds"] * CLIP_FPS))
            part = out.with_suffix(".part.mp4")
            render.pipe_to_ffmpeg(
                [*_from_pictures(CLIP_FPS), *render.H264, str(part)],
                (_image(stage.page.evaluate("t => plain(t)", i / CLIP_FPS)) for i in range(count)),
            )
            os.replace(part, out)


def film(story: Story, speech: list[Speech], out: Path, still: Path, music: Path | None = None) -> float:
    """Write the Short and a wordless picture for its thumbnail. Returns the length."""
    render.need_ffmpeg()
    spec, track = plan(story, speech)
    count = round(spec["seconds"] * FPS)
    out.parent.mkdir(parents=True, exist_ok=True)
    workers = max(1, min(4, os.cpu_count() or 1, count))
    edges = [count * i // workers for i in range(workers + 1)]
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".render-") as tmp:
        parts = [Path(tmp) / f"{i:04d}.mp4" for i in range(workers)]
        with ProcessPoolExecutor(workers, multiprocessing.get_context("spawn")) as pool:
            stills = [still if i == 0 else None for i in range(workers)]
            list(pool.map(_shoot, [spec] * workers, edges[:-1], edges[1:], parts, stills))
        render.join(parts, count / FPS, track, music, out)
    return count / FPS


def _from_pictures(fps: int) -> list[str]:
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(fps), "-i", "-"]
    return [*cmd, "-vf", "scale=in_range=pc:in_color_matrix=bt601:out_range=tv:out_color_matrix=bt709,format=yuv420p"]


def _shoot(spec: dict, first: int, last: int, out: Path, still: Path | None) -> None:
    with _Stage() as stage:
        stage.page.evaluate("s => setup(s)", spec)
        if still:
            still.write_bytes(_image(stage.page.evaluate("still(0.6)")))
        render.pipe_to_ffmpeg(
            [*_from_pictures(FPS), *render.H264, str(out)], (_image(stage.page.evaluate("t => frame(t)", i / FPS)) for i in range(first, last))
        )


def sprites(mood: str, folder: Path, seconds: float = 3.2, fps: int = 15, size: int = 380) -> Path:
    """Pictures of the coach reacting, for the corner of full videos. Made once per mood."""
    done = folder / mood
    if done.is_dir():
        return done
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder, prefix=".") as tmp, _Stage() as stage:
        made = Path(tmp) / mood
        made.mkdir()
        for i in range(round(seconds * fps)):
            (made / f"{i:03d}.png").write_bytes(_image(stage.page.evaluate("a => sprite(...a)", [mood, i / fps, size])))
        os.replace(made, done)
    return done


def _image(data_url: str) -> bytes:
    return base64.b64decode(data_url.split(",", 1)[1])


class _Stage:
    """A hidden Chrome window with the stage loaded."""

    def __init__(self, page: str = "index.html", media: Path | None = None):
        self._start, self._media = page, media

    def __enter__(self):
        from playwright.sync_api import Error, sync_playwright

        self._playwright = sync_playwright().start()
        try:
            self._browser = _launch(self._playwright.chromium, Error)
            self.page = self._browser.new_page()
            self.page.route("**/*", lambda route: _serve(route, self._media))
            self.page.goto(SITE + self._start)
            self.page.wait_for_function("window.staged || window.failed", timeout=60_000)
            if failed := self.page.evaluate("window.failed"):
                raise GhostError(f"The cartoon could not start in Chrome: {failed}")
        except BaseException:
            self._playwright.stop()
            raise
        return self

    def __exit__(self, *_):
        self._browser.close()
        self._playwright.stop()


def _serve(route, media: Path | None) -> None:
    name = unquote(route.request.url.removeprefix(SITE))
    if media and name.startswith("media/"):
        route.fulfill(path=media / name.removeprefix("media/"))
        return
    folder = ASSETS / ("fonts" if name.endswith(".ttf") else "cartoon")
    path = folder / name
    if "/" in name or not path.is_file():
        route.abort()
    else:
        kind = {".html": "text/html", ".js": "text/javascript", ".ttf": "font/ttf"}[path.suffix]
        route.fulfill(body=path.read_bytes(), content_type=kind)


def _launch(chromium, error):
    # Software drawing is allowed as a fallback for computers without a usable graphics chip.
    args = ["--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
    if sys.platform.startswith("linux"):
        args.append("--use-angle=swiftshader")
    if path := os.environ.get("GHOST_BROWSER"):
        return chromium.launch(executable_path=path, args=args)
    for choice in ({"channel": "chrome"}, {}):
        try:
            return chromium.launch(args=args, **choice)
        except error:
            continue
    raise GhostError("Google Chrome is needed to draw Shorts. Install it from https://www.google.com/chrome and try again.")
