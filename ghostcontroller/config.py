"""Reads ghost.toml."""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path


class GhostError(Exception):
    """A problem the person running the tool can fix. Shown without a traceback."""


@dataclass
class Config:
    root: Path
    channel_name: str
    handle: str
    report_folders: list[Path]
    timezone: str
    short_times: list[str]
    long_times: list[str]
    voice: str
    music: Path | None
    short_max_seconds: float
    category_id: str
    made_for_kids: bool
    # "game/series" names, such as "football_gm/chargers-insane". Waiting videos of an earlier
    # series are posted before any of a later one; series not listed go last.
    series_order: list[str] = field(default_factory=list)
    # [playlists]: one YouTube playlist per series, filled as videos upload. Off when the section is missing.
    fill_playlists: bool = False
    playlist_privacy: str = "public"
    playlist_titles: dict[str, str] = field(default_factory=dict)

    @property
    def library(self) -> Path:
        return self.root / "library"

    @property
    def client_secret(self) -> Path:
        return self.root / "secrets" / "client_secret.json"

    @property
    def token(self) -> Path:
        return self.root / "secrets" / "token.json"


def load(path: Path) -> Config:
    path = path.expanduser().resolve()
    if not path.is_file():
        raise GhostError(f"Settings file not found: {path}. Run this from the ghostcontroller folder.")
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise GhostError(f"{path.name} has a typo: {e}") from None
    root = path.parent

    def resolve(p: str) -> Path:
        q = Path(p).expanduser()
        return q if q.is_absolute() else root / q

    try:
        music = raw["video"].get("music") or ""
        cfg = Config(
            root=root,
            channel_name=raw["channel"]["name"],
            handle=raw["channel"]["handle"],
            report_folders=[resolve(p) for p in raw["reports"]["folders"]],
            timezone=raw["schedule"]["timezone"],
            short_times=list(raw["schedule"]["short_times"]),
            long_times=list(raw["schedule"]["long_times"]),
            voice=str(raw["video"]["voice"]),
            music=resolve(music) if music else None,
            short_max_seconds=float(raw["video"]["short_max_seconds"]),
            category_id=str(raw["upload"]["category_id"]),
            made_for_kids=bool(raw["upload"]["made_for_kids"]),
            series_order=list(raw.get("series", {}).get("order", [])),
            fill_playlists=bool(raw.get("playlists", {}).get("fill", False)),
            playlist_privacy=str(raw.get("playlists", {}).get("privacy", "public")),
            playlist_titles={str(k): str(v) for k, v in raw.get("playlists", {}).get("titles", {}).items()},
        )
    except KeyError as e:
        raise GhostError(f"{path.name} is missing the setting {e}.") from None
    for name in cfg.series_order:
        if not isinstance(name, str) or name.count("/") != 1:
            raise GhostError(f'{path.name}: each series in [series] order should look like "football_gm/chargers-insane", not {name!r}.')
    if cfg.playlist_privacy not in ("public", "unlisted", "private"):
        raise GhostError(f'{path.name}: [playlists] privacy should be "public", "unlisted" or "private", not {cfg.playlist_privacy!r}.')
    for name in cfg.playlist_titles:
        if name.count("/") != 1:
            raise GhostError(f'{path.name}: each series in [playlists.titles] should look like "football_gm/chargers-insane", not {name!r}.')
    if cfg.music and not cfg.music.is_file():
        raise GhostError(f"Music file not found: {cfg.music}")
    if not 15 <= cfg.short_max_seconds <= 175:
        raise GhostError("short_max_seconds must be between 15 and 175 (YouTube's Shorts limit is 3 minutes).")
    return cfg
