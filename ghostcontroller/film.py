"""Full videos made from a written script, such as films/chargers-insane.md.

The script is a Markdown file. A line like [[trade label="Warren Moon"]] starts a shot, and the text
below it is what the ghost says during that shot. docs/FILMS.md describes everything a shot can do.
The drawing happens in assets/cartoon/film.js.
"""

import hashlib
import json
import multiprocessing
import os
import re
import shlex
import tempfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import cartoon, music, render, sound
from .config import GhostError
from .report import Season
from .script import MOODS, SCENES
from .voice import RATE, Narrator, read_wav

FPS = render.FPS
SPEED = 1.08
PARAGRAPH, SHOT = 0.36, 0.26  # pauses, in seconds
SPLIT = 4.6  # a speech to the camera changes angle about this often

# Scenes only full videos have: how loud the crowd is, and sounds.
FILM_SCENES = {
    "wall": (0.05, [(0.8, "thud")]),
    "letter": (0.0, [(0.2, "swish")]),
    "page": (0.0, [(0.1, "swish")]),
    "city": (0.0, []),
    "bus": (0.0, []),
    "shelf": (0.12, [(0.6, "fanfare")]),
    "smiths": (0.02, []),
    "cake": (0.0, [(2.2, "swish")]),
    "store": (0.0, []),
    "alone": (0.0, []),
    "legends": (0.05, []),
    "bench": (0.0, []),
    "slowkick": (0.02, []),
    "gameshow": (0.05, []),
    "cover": (0.0, []),
}
CARDS = {  # sounds; "each" plays when a part of the card appears
    "chapter": [(0.05, "thud")],
    "real": [(0.1, "ding")],
    "words": ["each"],
    "seasons": [],
    "bars": [],
    "line": [],
    "versus": ["each"],
    "calendar": [(0.05, "swish")],
    "screen": [],
    "steps": ["each"],
    "clock": [],
    "totals": ["each"],
    "end": [(0.05, "fanfare")],
}
LISTS = {"items", "left", "right", "heads", "names", "texts"}  # parts separated by /
NUMBERS = {"values", "when", "focus"}  # parts separated by commas
STAYS = {"team", "vs", "year", "titles", "music", "sky"}  # kept until a later shot changes them
OTHERS = {"mood", "label", "score", "note", "big", "small", "years", "pages", "boxes", "file", "marks", "upto", "from", "to", "what", "blink", "plain"}
OTHERS |= {"count", "still", "gloomy", "old", "wait", "leave", "gold", "text", "first", "hold", "pause", "lead", "dur", "version", "fade"}


@dataclass
class Shot:
    kind: str
    keys: dict[str, str]
    text: list[str] = field(default_factory=list)  # paragraphs
    line: int = 0


@dataclass
class Film:
    path: Path
    media: Path
    title: str
    settings: dict[str, str]
    teams: dict[str, tuple[str, str]]
    shots: list[Shot]
    chapters: list[tuple[int, str]]  # (shot, name)

    @property
    def fingerprint(self) -> str:
        series = self.media / "series.json"
        return hashlib.sha256(self.path.read_bytes() + (series.read_bytes() if series.is_file() else b"")).hexdigest()[:16]


def load(path: Path, media: Path) -> Film:
    """media is the folder of the series' reports, where the pictures are."""
    title, settings, teams, shots, chapters, problems = "", {}, {}, [], [], []
    chapter, over = None, False
    for n, raw in enumerate(path.read_text("utf-8").splitlines(), 1):
        line = raw.strip()
        if over or not line or line.startswith(("<!--", "---")):
            if shots and shots[-1].text and shots[-1].text[-1]:
                shots[-1].text.append("")
            continue
        if line.startswith("# "):
            title = line[2:]
        elif line.startswith("## "):
            over = line == "## Notes"
            chapter = line[3:]
        elif m := re.fullmatch(r"- (Team )?([^:]+): (.+)", line) if not shots else None:
            if m[1]:
                teams[m[2]] = tuple(m[3].split())
            else:
                settings[m[2]] = m[3]
        elif m := re.fullmatch(r"\[\[(\w+)(.*)\]\]", line):
            try:
                keys = dict(part.split("=", 1) if "=" in part else (part, "yes") for part in shlex.split(m[2]))
            except ValueError as e:
                keys = {}
                problems.append(f"line {n}: {e}")
            kind = m[1]
            if kind not in SCENES and kind not in FILM_SCENES and kind not in CARDS:
                problems.append(f'line {n}: there is no scene or card called "{kind}"')
            for k in keys.keys() - LISTS - NUMBERS - STAYS - OTHERS:
                problems.append(f'line {n}: "{k}" is not a setting')
            if keys.get("mood", "smile") not in MOODS:
                problems.append(f'line {n}: "{keys["mood"]}" is not a mood')
            if keys.get("music", "none") not in music.NAMES:
                problems.append(f'line {n}: "{keys["music"]}" is not a kind of music')
            for k in ("team", "vs"):
                if k in keys and keys[k] not in teams:
                    problems.append(f'line {n}: the team "{keys[k]}" has no colours at the top of the file')
            if kind == "calendar" and any(page.count("|") != 2 for page in keys.get("pages", "").split(" / ")):
                problems.append(f'line {n}: every page of a calendar needs three parts, like pages="1992|Dallas|Lost again"')
            if "file" in keys and not (media / keys["file"]).is_file():
                problems.append(f"line {n}: there is no picture {keys['file']}")
            shots.append(Shot(kind, keys, line=n))
            if chapter:
                chapters.append((len(shots) - 1, chapter))
                chapter = None
        elif not shots:
            continue  # notes for people, above the first shot
        elif shots[-1].text and shots[-1].text[-1]:
            shots[-1].text[-1] += " " + line
        else:
            shots[-1].text = [*filter(None, shots[-1].text), line]
    for s in shots:
        s.text = [t for t in s.text if t]
        if not s.text and "dur" not in s.keys:
            problems.append(f"line {s.line}: the shot has no words and no dur")
    if not title or not shots:
        problems.append("it needs a title and at least one shot")
    if problems:
        raise GhostError(f"{path} needs fixing:\n" + "\n".join(f"  - {p}" for p in problems))
    return Film(path, media, title, settings, teams, shots, chapters)


def _sentences(paragraph: str, start: float, seconds: float) -> list[float]:
    """When each sentence starts, judged by length."""
    parts = [p for p in re.split(r"(?<=[.!?:])\s+", paragraph) if p]
    sizes = [len(p) + 6 for p in parts]
    return [start + seconds * sum(sizes[:i]) / sum(sizes) for i in range(len(parts))]


def _dollars(millions: float) -> str:
    size = f"${abs(millions) * 1000:.0f}k" if abs(millions) < 1 else f"${abs(millions):.0f}M"
    return ("−" if millions < 0 else "") + size


def _facts(shot: Shot, seasons: list[Season], series: dict) -> dict:
    """What the charts show, straight from the reports."""
    k = shot.keys
    if shot.kind == "seasons":
        results = [{"champion": "title", "final": "final"}.get(s.result.get("playoffs"), "") for s in seasons]
        return {"results": results, "years": [s.label for s in seasons]}
    if shot.kind == "bars" and "what" in k:
        rows = series["seasons"][int(k["from"]) - 1 : int(k["to"])]
        if k["what"] == "profit":
            values = [r["profit_m"] for r in rows]
            return {"values": values, "texts": [_dollars(v) for v in values], "names": [r["label"] for r in rows]}
        # Wins may only be in the season reports.
        values = [r[k["what"]] if k["what"] in r else seasons[r["number"] - 1].result[k["what"]] for r in rows]
        return {"values": values, "texts": [str(v) for v in values], "names": [r["label"] for r in rows]}
    return {}


def _value(key: str, text: str):
    if key in LISTS:
        return [p.strip() for p in text.split(" / ")]
    if key in NUMBERS:
        return [float(p) if key != "when" else int(p) - 1 for p in text.split(",")]
    if key == "boxes":
        return [[float(p) for p in box.split(",")] for box in text.split(";")]
    if key in ("pages", "score"):
        rows = [[p.strip() for p in row.split("|")] for row in text.split(" / ")]
        return [[name, int(points) if re.fullmatch(r"-?\d+", points) else points] for name, points in rows] if key == "score" else rows
    if key == "marks":
        return [[int(row.split("|")[0]), row.split("|")[1]] for row in text.split(" / ")]
    if text == "yes":
        return True
    if key in ("label", "note", "big", "years", "year"):
        return text.upper()
    if key in ("titles", "count", "upto", "from", "old", "first", "version"):
        return int(text)
    if key in ("hold", "wait"):
        return float(text)
    return text


def plan(film: Film, seasons: list[Season], sport: str, voice: Narrator, words: dict[str, str]) -> tuple[list[dict], np.ndarray, list[float]]:
    """What film.js draws for each shot, the finished sound, and when each shot in the script starts."""
    series_file = film.media / "series.json"
    series = json.loads(series_file.read_text("utf-8")) if series_file.is_file() else {"seasons": []}
    specs, voices, crowd, effects, tunes, starts = [], [], [], [], [], []
    keep = {"music": "calm"}
    now, frames, used = 0.0, 0, {}
    for shot in film.shots:
        before = keep.get("titles")
        keep |= {k: v for k, v in shot.keys.items() if k in STAYS}
        keys = {**keep, **shot.keys}
        starts.append(now)
        if not tunes or tunes[-1][1] != keep["music"]:
            tunes.append((now, keep["music"]))
        at, marks = float(shot.keys.get("lead", 0.12)), []
        for i, paragraph in enumerate(shot.text):
            said = voice.say(paragraph.replace("*", ""), words, SPEED)
            at += PARAGRAPH if i else 0
            voices.append((now + at, said.path))
            marks += _sentences(paragraph, at, said.seconds)
            at += said.seconds
        need = at + SHOT + float(shot.keys.get("pause", 0)) if shot.text else 0
        action = SCENES[shot.kind].shortest if shot.kind in SCENES else 0
        # Whole frames, so sound and picture cannot drift apart over a long video.
        count = round(max(need, float(shot.keys.get("dur", 0)), action) * FPS)
        ours = film.teams[keys["team"]] if "team" in keys else cartoon.team_colors(seasons[0].team)
        spec = {k: _value(k, v) for k, v in keys.items() if k not in ("team", "vs", "music", "pause", "lead", "dur", "file", "what", "to")}
        spec |= _facts(shot, seasons, series)
        spec |= {"name": keys.get("team", seasons[0].team).upper(), "colors": ours, "sport": sport, "at": [round(m, 3) for m in marks]}
        spec |= {"rival": film.teams[keys["vs"]] if "vs" in keys else cartoon.rival_colors(ours), "sky": keys.get("sky", "day")}
        if before is not None and before != keep["titles"]:
            spec["titlesNew"] = True
        if "file" in keys:
            spec["picture"] = keys["file"]
        if shot.kind in CARDS:
            spec["card"] = shot.kind
            for sound_at in CARDS[shot.kind]:
                if sound_at == "each":
                    parts = len(spec.get("items") or [1, 2]) - spec.get("old", 0)
                    chosen = [spec["when"][min(i, len(spec["when"]) - 1)] if "when" in spec else i for i in range(parts)]
                    effects += [(now + marks[c], "pop") for c in chosen if c < len(marks)]
                else:
                    effects.append((now + sound_at[0], sound_at[1]))
            crowd.append((now, count / FPS, 0.0))
        else:
            spec["scene"] = shot.kind
            loud, sounds = FILM_SCENES.get(shot.kind) or (SCENES[shot.kind].crowd, SCENES[shot.kind].effects)
            sounds = [] if "still" in shot.keys else sounds
            crowd.append((now, count / FPS, 0.0 if keep["music"] == "none" else loud * 0.8))
            effects += [(now + a, name) for a, name in sounds]
            if shot.kind == "slowkick":  # the ball leaves at 12% of the shot, and then all you hear is a heart
                kick = now + 0.12 * count / FPS
                effects.append((kick, "thud"))
                effects += [(t, "heartbeat") for t in np.arange(kick + 0.7, now + count / FPS - 0.5, 1.0)]
            if "label" in shot.keys:
                effects.append((now + 0.25, "pop"))
        cuts = max(1, round(count / FPS / SPLIT)) if shot.kind == "talk" else 1
        for c in range(cuts):
            a, b = count * c // cuts, count * (c + 1) // cuts
            version = used.get(shot.kind, 0) * 3 + 1
            used[shot.kind] = used.get(shot.kind, 0) + 1
            part = {"version": version, **spec, "dur": (b - a) / FPS, "frames": b - a}
            if c:
                part.pop("label", None)
            specs.append(part)
        frames += count
        now = frames / FPS
    mix = np.zeros(round(now * RATE), np.float32)
    for when, path in voices:
        i = round(when * RATE)
        heard = read_wav(path)[: len(mix) - i]
        mix[i : i + len(heard)] = heard
    mix = mix / max(0.05, np.abs(mix).max()) * 0.85
    mix += sound.track(now, crowd, effects)[: len(mix)] + music.track(now, tunes)[: len(mix)]
    return specs, mix / max(1, np.abs(mix).max()), starts


def shoot(specs: list[dict], media: Path, folder: Path) -> list[Path]:
    """Draw every shot that is not in the folder yet, several at a time."""
    render.need_ffmpeg()
    folder.mkdir(parents=True, exist_ok=True)
    look = b"".join((cartoon.ASSETS / "cartoon" / name).read_bytes() for name in ("stage.js", "film.js"))
    paths = [folder / f"{hashlib.sha256(json.dumps(s, sort_keys=True).encode() + look).hexdigest()[:24]}.mp4" for s in specs]
    todo = [(s, p) for p, s in dict(zip(paths, specs, strict=True)).items() if not p.exists()]
    if todo:
        todo.sort(key=lambda pair: -pair[0]["frames"])
        workers = max(1, min(4, os.cpu_count() or 1, len(todo)))
        with ProcessPoolExecutor(workers, multiprocessing.get_context("spawn")) as pool:
            list(pool.map(_shoot, [todo[i::workers] for i in range(workers)], [media] * workers))
    return paths


def _shoot(todo: list[tuple[dict, Path]], media: Path) -> None:
    with cartoon._Stage("film.html", media) as stage:
        for spec, out in todo:
            stage.page.evaluate("s => shot(s)", spec)
            part = out.with_suffix(".part.mp4")
            images = (cartoon._image(stage.page.evaluate("t => shotFrame(t)", i / FPS)) for i in range(spec["frames"]))
            render.pipe_to_ffmpeg([*cartoon._from_pictures(FPS), *render.H264, str(part)], images)
            os.replace(part, out)


def still(spec: dict, at: float, media: Path) -> bytes:
    with cartoon._Stage("film.html", media) as stage:
        stage.page.evaluate("s => shot(s)", spec)
        return cartoon._image(stage.page.evaluate("t => shotFrame(t)", at))


def make(film: Film, seasons: list[Season], sport: str, voice: Narrator, words: dict[str, str], out: Path, clips: Path, tune: Path | None) -> list[float]:
    """Write the video. Returns when each chapter starts."""
    specs, track, starts = plan(film, seasons, sport, voice, words)
    paths = shoot(specs, film.media, clips)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".render-") as tmp:
        parts = []
        for i, p in enumerate(paths):
            parts.append(Path(tmp) / f"{i:04d}.mp4")
            os.link(p, parts[-1])
        render.join(parts, sum(s["frames"] for s in specs) / FPS, track, tune, out)
    return [starts[shot] for shot, _ in film.chapters]


def cover(film: Film, seasons: list[Season], sport: str) -> bytes:
    """The picture for the thumbnail, without words."""
    team = film.settings.get("Thumbnail team")
    ours = film.teams[team] if team else cartoon.team_colors(seasons[0].team)
    spec = {"scene": "cover", "name": "", "colors": ours, "rival": cartoon.rival_colors(ours), "sport": sport, "sky": "day", "sign": film.settings.get("Thumbnail sign", "YOU'RE FIRED")}
    return still({**spec, "version": 0, "at": [], "dur": 2, "frames": 1}, 0.9, film.media)
