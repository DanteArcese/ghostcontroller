"""The hand-off format: what a gameplay project writes and this project reads.

docs/REPORT_FORMAT.md is the version to give to a gameplay project. Keep the two in step.
"""

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .config import GhostError
from .script import ITEMS, MONSTERS, MOODS, SCENES, Line, Moves

IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
CLIPS = {".mp4", ".mov", ".webm", ".mkv"}


@dataclass
class Media:
    path: Path
    focus: tuple[float, float, float, float] | None = None  # x, y, w, h as 0-1 fractions

    @property
    def is_clip(self) -> bool:
        return self.path.suffix.lower() in CLIPS


@dataclass
class Event:
    type: str
    headline: str
    why: str = ""
    options: list[tuple[str, bool]] = field(default_factory=list)  # label, chosen
    importance: int = 5
    media: Media | None = None
    data: dict = field(default_factory=dict)
    mood: str = ""


@dataclass
class Season:
    path: Path
    game: str
    series_id: str
    series_title: str
    final: bool
    number: int
    label: str
    team: str
    result: dict
    summary: str
    title: str
    events: list[Event]
    sample: bool
    fingerprint: str
    script: list[Line] = field(default_factory=list)
    colors: tuple[str, str] | None = None

    @property
    def key(self) -> str:
        return f"{self.game}/{self.series_id}/season-{self.number:02d}"


def load(path: Path) -> Season:
    """Read one season.json. Raises GhostError listing everything wrong with it."""
    try:
        text = path.read_bytes()
        raw = json.loads(text)
    except (OSError, ValueError) as e:
        raise GhostError(f"{path}: could not be read as JSON ({e})") from None

    problems: list[str] = []
    if not isinstance(raw, dict):
        raise GhostError(f"{path}: must be a JSON object")

    def get(obj, name, kind, where, default=None, required=True):
        value = obj.get(name) if isinstance(obj, dict) else None
        if value is None:
            if required:
                problems.append(f"{where}{name} is missing")
            return default
        # bool is an int in Python; don't let `true` pass as a number
        if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
            problems.append(f"{where}{name} should be a {kind.__name__}")
            return default
        return value

    if raw.get("format") != 1:
        problems.append("format must be 1")
    game = get(raw, "game", str, "", "")
    series = get(raw, "series", dict, "", {})
    season = get(raw, "season", dict, "", {})
    series_id = get(series, "id", str, "series.", "")
    number = get(season, "number", int, "season.", 0)
    if number is not None and number < 1:
        problems.append("season.number must be 1 or more")
    for name, value in (("game", game), ("series.id", series_id)):
        if value and not all(c.isalnum() or c in "-_" for c in value):
            problems.append(f"{name} may only use letters, numbers, - and _")

    # The title and summary only appear next to a Short, so changing them does not mean remaking it.
    drawn = {k: v for k, v in raw.items() if k not in ("title", "summary")}
    digest = hashlib.sha256(json.dumps(drawn, sort_keys=True).encode())
    folder = path.parent.resolve()
    events = []
    raw_events = get(raw, "events", list, "", [])
    if not raw_events:
        problems.append("events must have at least one entry")
    for i, e in enumerate(raw_events, 1):
        where = f"event {i}: "
        if not isinstance(e, dict):
            problems.append(f"{where}should be an object")
            continue
        importance = get(e, "importance", int, where, 5, required=False)
        if not 1 <= importance <= 10:
            problems.append(f"{where}importance must be 1 to 10")
        options = []
        for o in get(e, "options", list, where, [], required=False):
            if not isinstance(o, dict) or not isinstance(o.get("label"), str):
                problems.append(f"{where}each option needs a label")
                continue
            options.append((o["label"], o.get("chosen") is True))
        media = _media(e, folder, where, problems)
        if media:
            stat = media.path.stat()
            digest.update(f"{media.path.name}:{stat.st_size}:{stat.st_mtime_ns}".encode())
        events.append(
            Event(
                type=get(e, "type", str, where, ""),
                headline=(get(e, "headline", str, where, "") or "").strip(),
                why=(get(e, "why", str, where, "", required=False) or "").strip(),
                options=options,
                importance=importance,
                media=media,
                data=get(e, "data", dict, where, {}, required=False),
                mood=_mood(e, where, problems),
            )
        )

    out = Season(
        path=path,
        game=game,
        series_id=series_id,
        series_title=get(series, "title", str, "series.", "", required=False) or series_id,
        final=series.get("final") is True,
        number=number,
        label=str(season.get("label") or number),
        team=get(raw, "team", str, "", ""),
        result=get(raw, "result", dict, "", {}),
        summary=get(raw, "summary", str, "", "", required=False),
        title=get(raw, "title", str, "", "", required=False),
        events=events,
        sample=raw.get("sample") is True,
        fingerprint=digest.hexdigest()[:16],
        script=[_line(x, f"script line {i}: ", problems) for i, x in enumerate(get(raw, "script", list, "", [], required=False), 1)],
        colors=_colors(raw.get("colors"), "colors", problems),
    )
    if problems:
        raise GhostError(f"{path} needs fixing:\n" + "\n".join(f"  - {p}" for p in problems))
    return out


def _mood(obj: dict, where: str, problems: list[str]) -> str:
    mood = obj.get("mood") or ""
    if mood and mood not in MOODS:
        problems.append(f"{where}mood should be one of: {', '.join(MOODS)}")
        return ""
    return mood


def _colors(value, where: str, problems: list[str]) -> tuple[str, str] | None:
    if value is None:
        return None
    if isinstance(value, list) and len(value) == 2 and all(isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in value):
        return (value[0], value[1])
    problems.append(f'{where} should look like ["#5b2fc4", "#f2b632"]')
    return None


def _line(raw, where: str, problems: list[str]) -> Line:
    """One line of a Short's script."""
    if not isinstance(raw, dict):
        problems.append(f"{where}should be an object")
        return Line("talk", "")
    scene, say = raw.get("scene"), raw.get("say")
    if scene not in SCENES:
        problems.append(f"{where}scene should be one of: {', '.join(SCENES)}")
        scene = "talk"
    if not isinstance(say, str) or not re.search(r"\w", say):
        problems.append(f"{where}say is missing")
        say = ""
    for name in ("label", "note"):
        if not isinstance(raw.get(name) or "", str):
            problems.append(f"{where}{name} should be a str")
    score = raw.get("score")
    if score is not None:
        ok = isinstance(score, list) and 1 <= len(score) <= 3
        ok = ok and all(isinstance(s, list) and len(s) == 2 and isinstance(s[0], str) and isinstance(s[1], int) for s in score)
        if not ok:
            problems.append(f'{where}score should look like [["Atlanta", 10], ["Dallas", 3]]')
            score = None
    options = raw.get("options") or []
    if not (isinstance(options, list) and all(isinstance(o, dict) and isinstance(o.get("label"), str) for o in options)):
        problems.append(f"{where}each option needs a label")
        options = []
    monster = raw.get("monster") or ""
    if monster and monster not in MONSTERS:
        problems.append(f"{where}monster should be one of: {', '.join(MONSTERS)}")
        monster = ""
    items = raw.get("items") or []
    if not isinstance(items, list) or len(items) > 6 or any(i not in ITEMS for i in items):
        problems.append(f"{where}items should be a list of up to 6 of: {', '.join(ITEMS)}")
        items = []
    return Line(
        scene=scene,
        say=say.strip(),
        label=str(raw.get("label") or ""),
        mood=_mood(raw, where, problems),
        score=[(s[0], s[1]) for s in score] if score else None,
        note=str(raw.get("note") or ""),
        options=[(o["label"], o.get("chosen") is True) for o in options],
        moves=_moves(raw.get("moves"), scene, where, problems),
        rival=_colors(raw.get("rival"), f"{where}rival", problems),
        monster=monster,
        items=items,
    )


FEN = re.compile(r"([pnbrqkPNBRQK1-8]{1,8}/){7}[pnbrqkPNBRQK1-8]{1,8} [wb]( .*)?")


def _moves(raw, scene: str, where: str, problems: list[str]) -> Moves | None:
    if scene != "moves" and raw is None:
        return None
    play = raw.get("play") if isinstance(raw, dict) else None
    ok = scene == "moves" and isinstance(play, list) and play and all(isinstance(m, str) and re.fullmatch(r"([a-h][1-8]){2}[qrbn]?", m) for m in play)
    if not ok or not isinstance(raw.get("fen"), str) or not FEN.fullmatch(raw["fen"]):
        problems.append(f'{where}scene moves needs moves, like {{"fen": "<the position>", "play": ["e2e4"]}}, and no other scene can have them')
        return None
    return Moves(raw["fen"], tuple(play), raw.get("black") is True, raw.get("mate") is True)


def _media(event: dict, folder: Path, where: str, problems: list[str]) -> Media | None:
    raw = event.get("media")
    if raw is None:
        return None
    if isinstance(raw, str):
        raw = {"file": raw}
    if not isinstance(raw, dict) or not isinstance(raw.get("file"), str):
        problems.append(f"{where}media needs a file name")
        return None
    path = (folder / raw["file"]).resolve()
    # Reports may only show files from their own folder, never others on this computer.
    if not path.is_relative_to(folder):
        problems.append(f"{where}media must be inside the report's folder: {raw['file']}")
        return None
    if path.suffix.lower() not in IMAGES | CLIPS:
        problems.append(f"{where}media type is not supported: {raw['file']}")
        return None
    if not path.is_file():
        problems.append(f"{where}media file not found: {raw['file']}")
        return None
    focus = raw.get("focus")
    if focus is not None:
        ok = (
            isinstance(focus, list)
            and len(focus) == 4
            and all(isinstance(v, int | float) and not isinstance(v, bool) and 0 <= v <= 1 for v in focus)
        )
        if not ok:
            problems.append(f"{where}focus must be [x, y, width, height], each from 0 to 1")
            focus = None
    return Media(path, tuple(focus) if focus else None)


def find(folders: list[Path]) -> tuple[list[Season], list[str]]:
    """Every readable season under the folders, plus messages about the ones that aren't."""
    seasons: dict[str, Season] = {}
    errors: list[str] = []
    for folder in folders:
        if not folder.is_dir():
            errors.append(f"Report folder not found: {folder}")
            continue
        for path in sorted(folder.rglob("season.json")):
            try:
                s = load(path)
            except GhostError as e:
                errors.append(str(e))
                continue
            if s.key in seasons:
                errors.append(f"{path} is the same season as {seasons[s.key].path} ({s.key}); skipped")
                continue
            seasons[s.key] = s
    ordered = sorted(seasons.values(), key=lambda s: (s.game, s.series_id, s.number))
    return ordered, errors
