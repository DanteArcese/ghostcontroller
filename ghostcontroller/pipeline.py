"""Turns season reports into finished videos."""

import hashlib
from pathlib import Path

from . import cartoon, film, games, render, thumbs
from .cartoon import Story
from .config import Config, GhostError
from .games import Beat, Game
from .render import WIDE, Scene
from .report import Event, Media, Season
from .script import Line
from .store import Store, Video
from .voice import Narrator, Speech, load_names, said_differently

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
    one_team = len({s.team for s in seasons}) == 1
    who = game.intro(seasons[0]) if one_team else game.thumb_line(None)
    scenes = [
        _scene(
            voice,
            game,
            Beat("FULL SERIES", f"{who} for {n} season{'s' if n != 1 else ''}", "Every decision here was made by AI."),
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
        for e in season.events:
            scene = _scene(voice, game, game.beat(e), footer, mood=game.mood(e) if e.media else "")
            if not (scene.beat.media or scene.beat.card or scene.beat.options):
                scene.cartoon = _cartoon(game, season, e, scene, len(scenes))
            scenes.append(scene)
        scenes.append(_scene(voice, game, game.result_beat(season), footer))
    if n > 15:  # too many to go through one by one again
        titles = _titles(game, seasons)
        won = f"{titles} championship{'s' if titles != 1 else ''}"
        card = ("stats", [("Seasons", str(n)), ("Championships", str(titles))])
        scenes.append(_scene(voice, game, Beat("THE WHOLE RUN", f"{n} seasons, {won}", card=card)))
        return scenes, starts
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


def _cartoon(game: Game, season: Season, event: Event, scene: Scene, version: int) -> dict:
    """An event without a picture is acted out: its scene, then the coach on why, if we know how they felt."""
    lines, seconds = [Line(game.scene(event), "", mood=game.mood(event))], [scene.seconds()]
    beat = scene.beat
    if beat.why and (event.mood or event.type in game.moods):
        first = max(2.6, seconds[0] * len(beat.headline) / len(beat.script))
        rest = seconds[0] - first
        if rest > 1.5:
            cuts = max(1, round(rest / 4))  # a new camera angle every few seconds
            lines += [Line("talk", "", mood=game.mood(event))] * cuts
            seconds = [first] + [rest / cuts] * cuts
    story = Story(season.team, lines, lines[0], season.colors, season.number, game.sport)
    return cartoon.clip_spec(story, seconds, version)


def _titles(game: Game, seasons: list[Season]) -> int:
    return sum(game.big_text(s) == "CHAMPIONS" for s in seasons)


def _clock(t: float) -> str:
    """YouTube reads 1:02:03 in a chapter list, but not 62:03."""
    h, m, s = int(t) // 3600, int(t) // 60 % 60, int(t) % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def describe(cfg: Config, game: Game, seasons: list[Season], chapters: list[tuple[float, str]], about: str = "") -> str:
    parts = [about] if about else []
    if len(seasons) == 1 and seasons[0].summary:
        parts.append(seasons[0].summary)
    parts.append(f"An AI plays {game.name} and explains every decision. No human picks, and the voice is AI too.")
    # YouTube only shows chapters when there are three or more, each at least 10 seconds long.
    gaps = [b[0] - a[0] for a, b in zip(chapters, chapters[1:], strict=False)]
    if len(chapters) >= 3 and min(gaps) >= 10:
        parts.append("\n".join(f"{_clock(t)} {name}" for t, name in chapters))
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

    _hold(store, seasons)
    for s in good:
        if games.get(s.game).needs_script and not s.script:
            print(f"{s.key} waits for a script, so its Short was not made.", flush=True)
            continue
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
        try:
            script = find_film(cfg, series_id, group)
        except GhostError as e:
            problems.append(str(e))
            continue
        if script:
            if _needed(store, f"{name}/long", _film_print(cfg, script, group), force, problems):
                _film(cfg, store, voice, name, group, script)
            continue
        print(f"{name} is finished, but its full video waits for a script: films/{series_id}.md", flush=True)
        old = store.videos.get(f"{name}/long")
        if old and old.status == "ready":
            # Made by an older version, straight from the reports. Without this it would still be uploaded.
            store.drop(old.key)
    return problems


def _hold(store: Store, seasons: list[Season]) -> None:
    """Forget Shorts that were made without the script their game needs, or whose milestone is now part of another.

    Without this, they would still be uploaded.
    """
    waiting = {g.key for g in games.all_games() if g.needs_script}
    seasons = [s for s in seasons if s.game in waiting]
    plain = {f"{s.key}/short" for s in seasons if not s.script}
    # Only some of a series may have been read, so a report counts as gone only when its file is.
    series = {s.key.rsplit("/", 1)[0]: s.path.parent.parent for s in seasons if s.path.parent.name == s.key.rsplit("/", 1)[1]}
    for v in list(store.videos.values()):
        if v.kind != "short" or v.status != "ready":
            continue
        name, season, _ = v.key.rsplit("/", 2)
        if v.key in plain or (name in series and not (series[name] / season / "season.json").is_file()):
            store.drop(v.key)


def find_film(cfg: Config, series_id: str, seasons: list[Season]) -> film.Film | None:
    """The written script for this series' full video, if there is one."""
    path = cfg.root / "films" / f"{series_id}.md"
    # Reports are in <series>/season-01/season.json, and the series' own pictures are next to them.
    return film.load(path, seasons[0].path.parent.parent) if path.is_file() else None


def _film_print(cfg: Config, script: film.Film, seasons: list[Season]) -> str:
    text = " ".join(t for shot in script.shots for t in shot.text)
    return "-".join([VERSION, cfg.voice, script.fingerprint, *(s.fingerprint for s in seasons)]) + _sounds(cfg, text)


def _print(cfg: Config, seasons: list[Season]) -> str:
    text = " ".join(line.spoken for s in seasons for line in s.script)
    return "-".join([VERSION, cfg.voice, *(s.fingerprint for s in seasons)]) + _sounds(cfg, text)


def _sounds(cfg: Config, text: str) -> str:
    chosen = said_differently(text, load_names(cfg.root / "names.toml"))
    return "+" + hashlib.sha256(chosen.encode()).hexdigest()[:8] if chosen else ""


def _needed(store: Store, key: str, fingerprint: str, force: bool, problems: list[str]) -> bool:
    old = store.videos.get(key)
    if old is None:
        return True
    changed = old.fingerprint != fingerprint
    if old.status != "ready":
        # How a name sounds is not worth a warning about a video people can already see.
        if force or old.fingerprint.split("+")[0] != fingerprint.split("+")[0]:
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
    drawn = [s for s in scenes if s.cartoon]
    for scene, clip in zip(drawn, cartoon.clips([s.cartoon for s in drawn], store.library / "clips" / VERSION), strict=True):
        scene.beat.media = Media(clip)
    starts = render.render(scenes, WIDE, store.library / folder / "long.mp4", cfg.music)
    # Chapters must begin at 0:00, so the first season's chapter includes the opening.
    chapters = [
        (0.0 if i == 0 else starts[at], f"Season {s.number}: {game.outcome(s)}")
        for i, (at, s) in enumerate(zip(season_scenes, group, strict=True))
    ]
    thumb = folder / "long.jpg"
    n, titles = len(group), _titles(game, group)
    big = f"{titles} titles" if titles > 1 else "CHAMPIONS" if titles else f"{n} seasons"
    small = f"{game.thumb_line(None)} for {n} seasons" if titles > 1 else game.thumb_line(None)
    thumbs.make(store.library / thumb, big=big, small=small, media=thumbs.pick_media(group))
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


def _film(cfg: Config, store: Store, voice: Narrator, name: str, group: list[Season], script: film.Film) -> None:
    game = games.get(group[0].game)
    print(f"Making the full video for {name} from {script.path.name} ...", flush=True)
    folder = Path(name)
    starts = film.make(
        script, group, game.sport, voice, game.spoken, store.library / folder / "long.mp4", store.library / "clips" / "film", cfg.music
    )
    chapters = [(t, title) for t, (_, title) in zip(starts, script.chapters, strict=True)]
    thumb = folder / "long.jpg"
    thumbs.film(
        store.library / thumb,
        film.cover(script, group, game.sport),
        big=script.settings.get("Thumbnail big", f"{len(group)} seasons"),
        small=script.settings.get("Thumbnail small", game.thumb_line(None)),
    )
    store.put(
        Video(
            key=f"{name}/long",
            kind="long",
            title=plain(script.title, 100),
            description=describe(cfg, game, group, chapters, script.settings.get("Description", "")),
            tags=fit_tags(game.tags),
            file=str(folder / "long.mp4"),
            thumbnail=str(thumb),
            fingerprint=_film_print(cfg, script, group),
            sample=any(s.sample for s in group),
        )
    )
