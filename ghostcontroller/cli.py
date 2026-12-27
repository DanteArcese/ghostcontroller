"""The `ghost` command."""

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config, pipeline, report, youtube
from .config import Config, GhostError
from .schedule import next_free
from .store import Store, Video


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ghost", description="Make and post Ghost Controller videos.")
    p.add_argument("--config", type=Path, default=Path("ghost.toml"), help="settings file (default: ghost.toml)")
    sub = p.add_subparsers(dest="command", required=True)
    make = sub.add_parser("make", help="make videos from new season reports")
    up = sub.add_parser("upload", help="upload finished videos and schedule them")
    run = sub.add_parser("run", help="make, then upload")
    sub.add_parser("auth", help="sign in to YouTube and check the channel")
    sub.add_parser("status", help="list every video")
    check = sub.add_parser("check", help="check season reports without making anything")
    check.add_argument("--folder", type=Path, help="read reports from this folder instead of the ones in ghost.toml")
    for c in (make, run):
        c.add_argument("--force", action="store_true", help="remake videos that are not uploaded yet")
    make.add_argument("--folder", type=Path, help="read reports from this folder instead of the ones in ghost.toml")
    for c in (up, run):
        c.add_argument("--private", action="store_true", help="upload as private with no publish date")
        c.add_argument("--limit", type=int, metavar="N", help="upload at most N videos")
        c.add_argument("--dry-run", action="store_true", help="show what would be uploaded and when, without signing in")
    args = p.parse_args(argv)
    try:
        cfg = config.load(args.config)
        store = Store(cfg.library)
        code = 0
        if args.command in ("make", "run"):
            code = do_make(cfg, store, args.force, getattr(args, "folder", None))
        if args.command in ("upload", "run"):
            do_upload(cfg, store, args.private, args.limit, args.dry_run)
        if args.command == "auth":
            youtube.check_channel(youtube.connect(cfg), cfg.handle)
            print(f"Signed in to {cfg.handle}. You're ready to upload.")
        if args.command == "status":
            do_status(cfg, store)
        if args.command == "check":
            code = do_check(cfg, args.folder)
        return code
    except GhostError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 130


def do_make(cfg: Config, store: Store, force: bool, folder: Path | None) -> int:
    seasons, errors = report.find([folder] if folder else cfg.report_folders)
    if not seasons and not errors:
        print("No season reports found. Put them in inbox/, or add their folder to ghost.toml.")
        return 0
    before = {k: v.fingerprint for k, v in store.videos.items()}
    errors += pipeline.make(cfg, store, seasons, force=force)
    made = [v for k, v in store.videos.items() if force or before.get(k) != v.fingerprint]
    for v in made:
        print(f"  {v.title}\n    {store.library / v.file}")
    if not made:
        print("Every video is up to date.")
    for e in errors:
        print(e, file=sys.stderr)
    return 1 if errors else 0


def do_check(cfg: Config, folder: Path | None) -> int:
    seasons, errors = report.find([folder] if folder else cfg.report_folders)
    errors += pipeline.check(seasons)[0]
    for series_id in dict.fromkeys(s.series_id for s in seasons):
        try:
            pipeline.find_film(cfg, series_id, [s for s in seasons if s.series_id == series_id])
        except GhostError as e:
            errors.append(str(e))
    for e in errors:
        print(e, file=sys.stderr)
    print(f"{len(seasons)} season report{'s' if len(seasons) != 1 else ''} read, {len(errors)} with problems.")
    return 1 if errors else 0


def do_upload(cfg: Config, store: Store, private: bool, limit: int | None, dry_run: bool) -> None:
    waiting = queue(cfg, [v for v in store.videos.values() if v.status != "uploaded" and not v.sample])
    waiting = waiting[:limit] if limit is not None else waiting
    thumbs = [v for v in store.videos.values() if v.status == "uploaded" and not v.thumbnail_set]
    if not waiting and not (thumbs and not dry_run):
        print("Nothing to upload.")
        return

    if dry_run:
        taken = _taken(store)
        for v in waiting:
            when = None if private else _slot(cfg, v, taken)
            if when:
                taken[v.kind][v.key] = when
            print(f"{v.title}\n  {_when(cfg, when)}")
        return

    yt = youtube.connect(cfg)
    playlist = youtube.check_channel(yt, cfg.handle)
    for v in waiting:
        print(f"Uploading {v.title}")
        youtube.upload(yt, store, cfg, v, playlist, lambda v=v: None if private else _slot(cfg, v, _taken(store)))
        print(f"  {v.url}  {_when(cfg, datetime.fromisoformat(v.publish_at) if v.publish_at else None)}")
    for v in [*thumbs, *waiting]:
        if not v.thumbnail_set:
            print(f"Setting the thumbnail for {v.title}")
            youtube.set_thumbnail(yt, store, v)


def queue(cfg: Config, videos: list) -> list:
    """Videos in posting order: series by [series] order in ghost.toml, then the order they were made.

    A series' full video always comes after its Shorts.
    """
    rank = {name: i for i, name in enumerate(cfg.series_order)}
    return sorted(videos, key=lambda v: (rank.get(_series(v.key), len(rank)), v.kind == "long"))


def _series(key: str) -> str:
    return "/".join(key.split("/")[:2])


def _taken(store: Store) -> dict[str, dict[str, datetime]]:
    """Publish times in use: kind -> video key -> time."""
    out = {"short": {}, "long": {}}
    for v in store.videos.values():
        if v.publish_at:
            out[v.kind][v.key] = datetime.fromisoformat(v.publish_at)
    return out


def _slot(cfg: Config, video: Video, taken: dict[str, dict[str, datetime]]) -> datetime:
    """The next free time. A full video waits until every Short of its series is out."""
    after = datetime.now(timezone.utc)
    if video.kind == "long":
        after = max([after, *(t for key, t in taken["short"].items() if _series(key) == _series(video.key))])
    times = cfg.short_times if video.kind == "short" else cfg.long_times
    return next_free(times, cfg.timezone, set(taken[video.kind].values()), after)


def _when(cfg: Config, when: datetime | None) -> str:
    return f"goes public {when.astimezone(ZoneInfo(cfg.timezone)):%a %b %d %Y, %H:%M %Z}" if when else "private, not scheduled"


def do_status(cfg: Config, store: Store) -> None:
    if not store.videos:
        print("No videos yet.")
    for v in queue(cfg, list(store.videos.values())):
        if v.sample:
            state = "sample, never uploaded"
        elif v.status == "uploaded":
            state = f"{v.url}  {_when(cfg, datetime.fromisoformat(v.publish_at) if v.publish_at else None)}"
        else:
            state = {"ready": "ready to upload", "uploading": "upload interrupted; run ghost upload"}[v.status]
        print(f"{v.title}\n  {state}")


if __name__ == "__main__":
    sys.exit(main())
