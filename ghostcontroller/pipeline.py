"""Turns season reports into finished videos."""

from pathlib import Path

from . import cartoon, games, render, thumbs
from .cartoon import Story
from .config import Config, GhostError
from .games import Beat, Game
from .render import WIDE, Scene
from .report import Season
from .script import Line
from .store import Store, Video
from .voice import Narrator, Speech

VERSION = "3"  # raise this when a look or wording change should remake videos not yet uploaded


class TooLong(GhostError):
    """One script that needs shortening. Other videos can still be made."""


def _scene(voice: Narrator, game: Game, beat: Beat, footer: str = "", style: str = "beat", mood: str = "") -> Scene:
    return Scene(beat, footer, style, voice.say(beat.script, game.spoken), Path(mood) if mood else None)


def short_story(voice: Narrator, game: Game, season: Season, limit: float) -> tuple[Story, list[Speech]]:
    """The report's own script or, without one, its biggest moments told plainly."""

    def speak(lines: list[Line]) -> tuple[list[Speech], float]:
        speech = [voice.say(x.spoken, game.spoken, cartoon.SPEED) for x in lines]
        return speech, sum(map(cartoon.line_seconds, lines, speech))

    ending = game.ending(season)
    if season.script:
        lines = season.script
        speech, seconds = speak(lines)
        if seconds + 0.5 > limit:
            raise TooLong(f"{season.path}: the script takes {seconds:.0f} seconds, over the {limit:.0f} allowed. Shorten it.")
    else:
        opening = Line("team", f"{game.intro(season)}, season {season.number}.", label=f"Season {season.number}")
        left = limit - 0.5 - speak([opening, ending])[1]
        chosen = []
        # sorted() is stable, so equally important moments keep their order.
        for i, event in sorted(enumerate(season.events), key=lambda pair: -pair[1].importance):
            told = game.event_lines(event)
            seconds = speak(told)[1]
            if seconds <= left:
                chosen.append((i, told))
                left -= seconds
        lines = [opening, *(x for _, told in sorted(chosen, key=lambda pair: pair[0]) for x in told), ending]
        speech, _ = speak(lines)
    return Story(season.team, lines, thumb=ending, colors=season.colors, number=season.number, sport=game.sport), speech


def long_scenes(voice: Narrator, game: Game, seasons: list[Season]) -> tuple[list[Scene], list[int]]:
    """Everything, in order. Also returns which scene starts each season."""
    n = len(seasons)
    scenes = [
        _scene(
            voice,
            game,
            Beat("FULL SERIES", f"{game.intro(seasons[0])} for {n} season{'s' if n != 1 else ''}", "Every decision here was made by AI."),
            style="title",
        )
    ]
    starts = []
    for i, season in enumerate(seasons):
        footer = f"{season.team}  ·  Season {season.number}"
        starts.append(len(scenes))
        before, said = "Where it all starts.", "Where it all starts."
        if i:
            before = f"Last season: {game.outcome(seasons[i - 1])}"
            said = f"Last season: {game.spoken_outcome(seasons[i - 1])}."
        title = Beat(f"SEASON {season.number} OF {n}", season.label, before, say=f"Season {season.number}. {said}")
        scenes.append(_scene(voice, game, title, style="title"))
        scenes += [_scene(voice, game, game.beat(e), footer, mood=game.mood(e) if e.media else "") for e in season.events]
        scenes.append(_scene(voice, game, game.result_beat(season), footer))
    for i in range(0, n, 5):
        some = seasons[i : i + 5]
        recap = Beat(
            "THE WHOLE RUN",
            "How every season ended",
            card=("stats", [(f"Season {s.number}", game.outcome(s)) for s in some]),
            say=" ".join(f"Season {s.number}: {game.spoken_outcome(s)}." for s in some),
        )
        scenes.append(_scene(voice, game, recap, seasons[0].team))
    return scenes, starts


def describe(cfg: Config, game: Game, seasons: list[Season], chapters: list[tuple[float, str]]) -> str:
    parts = []
    if len(seasons) == 1 and seasons[0].summary:
        parts.append(seasons[0].summary)
    parts.append(f"An AI plays {game.name} and explains every decision. No human picks, and the voice is AI too.")
    # YouTube only shows chapters when there are three or more, each at least 10 seconds long.
    gaps = [b[0] - a[0] for a, b in zip(chapters, chapters[1:], strict=False)]
    if len(chapters) >= 3 and min(gaps) >= 10:
        parts.append("\n".join(f"{int(t) // 60:02d}:{int(t) % 60:02d} {name}" for t, name in chapters))
    if game.link:
        parts.append(f"Game: {game.name}, {game.link}")
    parts.append(f"{cfg.channel_name} {cfg.handle}\n#AI #gaming #{game.key.replace('_', '')}")
    return plain("\n\n".join(parts), 5000)


def plain(text: str, limit: int) -> str:
    """YouTube rejects < and > and anything over the limit."""
    text = text.replace("<", "").replace(">", "")
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def fit_tags(tags: list[str]) -> list[str]:
    """YouTube allows 500 characters in total; tags with spaces count two extra."""
    out, used = [], 0
    for t in dict.fromkeys(tags):
        size = len(t) + (2 if " " in t else 0) + 1
        if used + size <= 500:
            out.append(t)
            used += size
    return out


def check(seasons: list[Season]) -> tuple[list[str], list[Season]]:
    """What each game says is wrong with its reports, and the reports that are fine."""
    problems, good = [], []
    for s in seasons:
        try:
            game = games.get(s.game)
            wrong = game.problems(s) + game.scene_problems(s)
        except GhostError as e:
            wrong = [str(e)]
        if wrong:
            problems.append(f"{s.path} needs fixing:\n" + "\n".join(f"  - {p}" for p in wrong))
        else:
            good.append(s)
    return problems, good


def make(cfg: Config, store: Store, seasons: list[Season], *, force: bool = False) -> list[str]:
    """Render every video that is missing or out of date. Returns problems found."""
    voice = Narrator(cfg)
    problems, good = check(seasons)

    for s in good:
        _retitle(cfg, store, s)
        if _needed(store, f"{s.key}/short", _print(cfg, [s]), force, problems):
            try:
                _short(cfg, store, voice, s)
            except TooLong as e:
                problems.append(str(e))

    series: dict[tuple[str, str], list[Season]] = {}
    for s in good:
        series.setdefault((s.game, s.series_id), []).append(s)
    for (game_key, series_id), group in series.items():
        last = next((s for s in group if s.final), None)
        if not last:
            continue
        name = f"{game_key}/{series_id}"
        have = {s.number for s in group}
        missing = [n for n in range(1, last.number + 1) if n not in have]
        if missing:
            problems.append(f"{name} is marked final, but season {', '.join(map(str, missing))} is missing or has errors.")
            continue
        group = [s for s in group if s.number <= last.number]
        if _needed(store, f"{name}/long", _print(cfg, group), force, problems):
            _long(cfg, store, voice, name, group)
    return problems


def _print(cfg: Config, seasons: list[Season]) -> str:
    return "-".join([VERSION, cfg.voice, *(s.fingerprint for s in seasons)])


def _needed(store: Store, key: str, fingerprint: str, force: bool, problems: list[str]) -> bool:
    old = store.videos.get(key)
    if old is None:
        return True
    changed = old.fingerprint != fingerprint
    if old.status != "ready":
        if changed or force:
            problems.append(f"{key} is already on YouTube (or partway there), so it was not remade.")
        return False
    return force or changed or not (store.library / old.file).exists() or not (store.library / old.thumbnail).exists()


def _short_text(cfg: Config, s: Season) -> tuple[str, str]:
    game = games.get(s.game)
    return plain(s.title or game.short_title(s), 100), describe(cfg, game, [s], [])


def _retitle(cfg: Config, store: Store, s: Season) -> None:
    """A new title or summary needs no new video, as long as the Short is not on YouTube yet."""
    old = store.videos.get(f"{s.key}/short")
    if old and old.status == "ready" and (old.title, old.description) != _short_text(cfg, s):
        print(f"New title or description for {s.key}.", flush=True)
        old.title, old.description = _short_text(cfg, s)
        store.put(old)


def _short(cfg: Config, store: Store, voice: Narrator, s: Season) -> None:
    game = games.get(s.game)
    print(f"Making the Short for {s.key} ...", flush=True)
    folder = Path(s.key)
    story, speech = short_story(voice, game, s, cfg.short_max_seconds)
    thumb = folder / "short.jpg"
    cartoon.film(story, speech, store.library / folder / "short.mp4", store.library / thumb, cfg.music)
    title, description = _short_text(cfg, s)
    thumbs.short(store.library / thumb, big=game.big_text(s), small=game.thumb_line(s))
    store.put(
        Video(
            key=f"{s.key}/short",
            kind="short",
            title=title,
            description=description,
            tags=fit_tags(game.tags),
            file=str(folder / "short.mp4"),
            thumbnail=str(thumb),
            fingerprint=_print(cfg, [s]),
            sample=s.sample,
        )
    )


def _long(cfg: Config, store: Store, voice: Narrator, name: str, group: list[Season]) -> None:
    game = games.get(group[0].game)
    print(f"Making the full video for {name} ...", flush=True)
    folder = Path(name)
    scenes, season_scenes = long_scenes(voice, game, group)
    for scene in scenes:
        if scene.ghost:
            scene.ghost = cartoon.sprites(scene.ghost.name, store.library / "ghosts" / VERSION)
    starts = render.render(scenes, WIDE, store.library / folder / "long.mp4", cfg.music)
    # Chapters must begin at 0:00, so the first season's chapter includes the opening.
    chapters = [
        (0.0 if i == 0 else starts[at], f"Season {s.number}: {game.outcome(s)}")
        for i, (at, s) in enumerate(zip(season_scenes, group, strict=True))
    ]
    best = max(group, key=lambda s: (game.big_text(s) == "CHAMPIONS", s.number))
    thumb = folder / "long.jpg"
    big = game.big_text(best) if game.big_text(best) == "CHAMPIONS" else f"{len(group)} seasons"
    thumbs.make(store.library / thumb, big=big, small=game.thumb_line(None), media=thumbs.pick_media(group))
    store.put(
        Video(
            key=f"{name}/long",
            kind="long",
            title=plain(game.long_title(group), 100),
            description=describe(cfg, game, group, chapters),
            tags=fit_tags(game.tags),
            file=str(folder / "long.mp4"),
            thumbnail=str(thumb),
            fingerprint=_print(cfg, group),
            sample=any(s.sample for s in group),
        )
    )
