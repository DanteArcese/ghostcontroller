"""Turns season reports into finished videos."""

from pathlib import Path

from . import games, render, thumbs
from .config import Config, GhostError
from .games import Beat, Game
from .render import TALL, WIDE, Scene
from .report import Season
from .store import Store, Video

VERSION = "1"  # raise this when a look or wording change should remake videos not yet uploaded


def short_scenes(game: Game, season: Season, limit: float) -> list[Scene]:
    """A title, the season's biggest moments in order, then the result."""
    footer = f"{game.name}  ·  Season {season.number}"
    first = max(season.events, key=lambda e: e.importance)
    title = Scene(
        Beat(f"SEASON {season.number}", game.intro(season), "Every decision here was made by AI.", media=first.media),
        style="title",
    )
    end = Scene(game.result_beat(season), footer)
    left = limit - title.seconds() - end.seconds()
    chosen = []
    # sorted() is stable, so equally important moments keep their order.
    for i, event in sorted(enumerate(season.events), key=lambda pair: -pair[1].importance):
        scene = Scene(game.beat(event), footer)
        if scene.seconds() <= left:
            chosen.append((i, scene))
            left -= scene.seconds()
    return [title, *(s for _, s in sorted(chosen, key=lambda pair: pair[0])), end]


def long_scenes(game: Game, seasons: list[Season]) -> tuple[list[Scene], list[int]]:
    """Everything, in order. Also returns which scene starts each season."""
    n = len(seasons)
    scenes = [
        Scene(
            Beat("FULL SERIES", f"{game.intro(seasons[0])} for {n} season{'s' if n != 1 else ''}", "Every decision here was made by AI."),
            style="title",
        )
    ]
    starts = []
    for i, season in enumerate(seasons):
        footer = f"{season.team}  ·  Season {season.number}"
        starts.append(len(scenes))
        before = f"Last season: {game.outcome(seasons[i - 1])}" if i else "Where it all starts."
        scenes.append(Scene(Beat(f"SEASON {season.number} OF {n}", season.label, before), style="title"))
        scenes += [Scene(game.beat(e), footer) for e in season.events]
        scenes.append(Scene(game.result_beat(season), footer))
    recap = [(f"Season {s.number}", game.outcome(s)) for s in seasons]
    for i in range(0, n, 5):
        scenes.append(Scene(Beat("THE WHOLE RUN", "How every season ended", card=("stats", recap[i : i + 5])), seasons[0].team))
    return scenes, starts


def describe(cfg: Config, game: Game, seasons: list[Season], chapters: list[tuple[float, str]]) -> str:
    parts = []
    if len(seasons) == 1 and seasons[0].summary:
        parts.append(seasons[0].summary)
    parts.append(f"An AI plays {game.name} and explains every decision on screen. No human picks, no voice-over.")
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


def make(cfg: Config, store: Store, seasons: list[Season], *, force: bool = False) -> list[str]:
    """Render every video that is missing or out of date. Returns problems found."""
    problems, good = [], []
    for s in seasons:
        try:
            wrong = games.get(s.game).problems(s)
        except GhostError as e:
            wrong = [str(e)]
        if wrong:
            problems.append(f"{s.path} needs fixing:\n" + "\n".join(f"  - {p}" for p in wrong))
        else:
            good.append(s)

    for s in good:
        if _needed(store, f"{s.key}/short", _print([s]), force, problems):
            _short(cfg, store, s)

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
        if _needed(store, f"{name}/long", _print(group), force, problems):
            _long(cfg, store, name, group)
    return problems


def _print(seasons: list[Season]) -> str:
    return "-".join([VERSION, *(s.fingerprint for s in seasons)])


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


def _short(cfg: Config, store: Store, s: Season) -> None:
    game = games.get(s.game)
    print(f"Making the Short for {s.key} ...", flush=True)
    folder = Path(s.key)
    render.render(short_scenes(game, s, cfg.short_max_seconds), TALL, store.library / folder / "short.mp4", cfg.music)
    thumb = folder / "short.jpg"
    thumbs.make(store.library / thumb, big=game.big_text(s), small=game.thumb_line(s), media=thumbs.pick_media([s]), tall=True)
    store.put(
        Video(
            key=f"{s.key}/short",
            kind="short",
            title=plain(s.title or game.short_title(s), 100),
            description=describe(cfg, game, [s], []),
            tags=fit_tags(game.tags),
            file=str(folder / "short.mp4"),
            thumbnail=str(thumb),
            fingerprint=_print([s]),
            sample=s.sample,
        )
    )


def _long(cfg: Config, store: Store, name: str, group: list[Season]) -> None:
    game = games.get(group[0].game)
    print(f"Making the full video for {name} ...", flush=True)
    folder = Path(name)
    scenes, season_scenes = long_scenes(game, group)
    starts = render.render(scenes, WIDE, store.library / folder / "long.mp4", cfg.music)
    # Chapters must begin at 0:00, so the first season's chapter includes the opening.
    chapters = [
        (0.0 if i == 0 else starts[at], f"Season {s.number}: {game.outcome(s)}")
        for i, (at, s) in enumerate(zip(season_scenes, group, strict=True))
    ]
    best = max(group, key=lambda s: (game.big_text(s) == "CHAMPIONS", s.number))
    thumb = folder / "long.jpg"
    big = game.big_text(best) if game.big_text(best) == "CHAMPIONS" else f"{len(group)} seasons"
    thumbs.make(store.library / thumb, big=big, small=game.thumb_line(None), media=thumbs.pick_media(group), tall=False)
    store.put(
        Video(
            key=f"{name}/long",
            kind="long",
            title=plain(game.long_title(group), 100),
            description=describe(cfg, game, group, chapters),
            tags=fit_tags(game.tags),
            file=str(folder / "long.mp4"),
            thumbnail=str(thumb),
            fingerprint=_print(group),
            sample=any(s.sample for s in group),
        )
    )
