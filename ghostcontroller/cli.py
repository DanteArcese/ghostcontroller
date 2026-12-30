"""The `ghost` command."""

import argparse
import copy
import dataclasses
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config, daily_stats, pipeline, playlists, report, youtube
from .config import Config, GhostError
from .schedule import LEAD, next_free
from .store import Store, Video


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ghost", description="Make and post Ghost Controller videos.")
    p.add_argument("--config", type=Path, default=Path("ghost.toml"), help="settings file (default: ghost.toml)")
    sub = p.add_subparsers(dest="command", required=True)
    make = sub.add_parser("make", help="make videos from new season reports")
    up = sub.add_parser("upload", help="upload finished videos and schedule them")
    run = sub.add_parser("run", help="make, then upload")
    sync = sub.add_parser("sync", help="read publish times from YouTube, e.g. after changing them in Studio")
    sync.add_argument(
        "--reschedule", action="store_true", help="also move every scheduled video onto the times in ghost.toml, on YouTube"
    )
    sync.add_argument("--dry-run", action="store_true", help="show what would change, changing nothing")
    sync.add_argument("--no-browser", action="store_true", help="stop instead of opening a browser if the sign-in has expired")
    lists = sub.add_parser("playlists", help="make each series' playlist and add every uploaded video missing from it")
    lists.add_argument("--series", metavar="GAME/SERIES", help='only this series, such as "football_gm/chargers-insane"')
    lists.add_argument("--add-links", action="store_true", help="also add the playlist's link to full videos already on YouTube")
    lists.add_argument("--dry-run", action="store_true", help="show what would change, changing nothing")
    lists.add_argument("--no-browser", action="store_true", help="stop instead of opening a browser if the sign-in has expired")
    links = sub.add_parser("short-links", help="list the Shorts to link to their series' full video in YouTube Studio")
    links.add_argument("--series", metavar="GAME/SERIES", help='only this series, such as "football_gm/chargers-insane"')
    sub.add_parser("auth", help="sign in to YouTube and check the channel")
    sub.add_parser("status", help="list every video")
    stats = sub.add_parser("stats", help="show views, likes and how much of each public video people watched")
    stats.add_argument("--limit", type=int, metavar="N", help="show only the N videos that went public most recently")
    stats.add_argument("--since", type=date.fromisoformat, metavar="YYYY-MM-DD", help="show only videos that went public on or after this day")
    stats.add_argument("--no-browser", action="store_true", help="stop instead of opening a browser if the sign-in has expired")
    stats.add_argument("--json", type=Path, metavar="FILE", help="also save the numbers to FILE as JSON, for a program to read")
    daily = sub.add_parser("daily-stats", help="save today's stats to the stats branch on GitHub; the daily launch agent runs this")
    daily.add_argument("--dry-run", action="store_true", help="read the stats and show them, saving nothing")
    daily.add_argument("--install", action="store_true", help="set up the launch agent that runs this every day")
    daily.add_argument("--at", default=daily_stats.DEFAULT_TIME, metavar="HH:MM", help="with --install: the time it runs each day (default: %(default)s)")
    daily.add_argument("--remove", action="store_true", help="turn the launch agent off and delete it")
    check = sub.add_parser("check", help="check season reports without making anything")
    check.add_argument("--folder", type=Path, help="read reports from this folder instead of the ones in ghost.toml")
    for c in (make, run):
        c.add_argument("--force", action="store_true", help="remake videos that are not uploaded yet")
    make.add_argument("--folder", type=Path, help="read reports from this folder instead of the ones in ghost.toml")
    for c in (up, run):
        c.add_argument("--private", action="store_true", help="upload as private with no publish date")
        c.add_argument("--limit", type=int, metavar="N", help="upload at most N videos")
        c.add_argument("--dry-run", action="store_true", help="show what would be uploaded and when, without signing in")
        c.add_argument("--shorts", action="store_true", help="upload only Shorts, leaving full videos for later")
        c.add_argument("--no-browser", action="store_true", help="stop instead of opening a browser if the sign-in has expired")
    args = p.parse_args(argv)
    try:
        cfg = config.load(args.config)
        store = Store(cfg.library)
        code = 0
        if args.command in ("make", "run"):
            code = do_make(cfg, store, args.force, getattr(args, "folder", None))
        if args.command in ("upload", "run"):
            do_upload(cfg, store, args.private, args.limit, args.dry_run, args.shorts, not args.no_browser)
        if args.command == "sync":
            do_sync(cfg, store, args.reschedule, args.dry_run, not args.no_browser)
        if args.command == "playlists":
            do_playlists(cfg, store, args.series, args.add_links, args.dry_run, not args.no_browser)
        if args.command == "short-links":
            code = do_short_links(cfg, store, args.series)
        if args.command == "auth":
            youtube.check_channel(youtube.connect(cfg), cfg.handle)
            print(f"Signed in to {cfg.handle}. You're ready to upload.")
        if args.command == "status":
            do_status(cfg, store)
        if args.command == "stats":
            do_stats(cfg, store, args.limit, args.since, not args.no_browser, json_file=args.json)
        if args.command == "daily-stats":
            if args.install:
                daily_stats.install(args.config, args.at)
            elif args.remove:
                daily_stats.remove()
            else:
                code = daily_stats.run(cfg, store, dry_run=args.dry_run)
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


def do_upload(
    cfg: Config,
    store: Store,
    private: bool,
    limit: int | None,
    dry_run: bool,
    shorts_only: bool = False,
    browser: bool = True,
) -> None:
    def to_do():
        waiting = queue(cfg, [v for v in store.videos.values() if v.status != "uploaded" and not v.sample])
        waiting = [v for v in waiting if v.kind == "short"] if shorts_only else waiting
        waiting = waiting[:limit] if limit is not None else waiting
        return waiting, [v for v in store.videos.values() if v.status == "uploaded" and not v.thumbnail_set]

    waiting, thumbs = to_do()
    # With playlists on, a run with nothing to upload still fills in playlists.
    if not waiting and not (thumbs and not dry_run) and not (cfg.fill_playlists and not dry_run):
        print("Nothing to upload.")
        return

    if dry_run:
        taken = _taken(store)
        for v in waiting:
            when = None if private else _slot(cfg, v, taken)
            if when:
                taken[v.kind][v.key] = when
            print(f"{v.title}\n  {_when(cfg, when)}")
        if not waiting:
            print("Nothing to upload.")
        if cfg.fill_playlists:
            print("Each is added to its series' playlist, and then any video already up that's missing from one is added.")
        return

    yt, fill = _connect_for_upload(cfg, browser, cfg.fill_playlists)
    playlist = youtube.check_channel(yt, cfg.handle)
    lists = playlists.Playlists(yt, cfg, store) if fill else None
    # Pick up times changed in Studio, so new videos are placed around them, and put back in line
    # any video whose copy on YouTube will never finish.
    checked = {v.video_id for v in store.videos.values() if v.status == "uploaded" and v.video_id}
    found = pull(yt, cfg, store, save=True)
    gone = checked - set(found)
    waiting, _ = to_do()
    if not waiting:
        print("Nothing to upload.")
    for v in waiting:
        print(f"Uploading {v.title}")
        if youtube.upload(
            yt,
            store,
            cfg,
            v,
            playlist,
            lambda v=v: None if private else _slot(cfg, v, _taken(store)),
            description=lambda v=v: _linked_description(lists, v),
        ):
            print(f"  {v.url}  {_when(cfg, datetime.fromisoformat(v.publish_at) if v.publish_at else None)}")
            if lists:
                _add_to_playlist(cfg, store, lists, v)
            if v.kind == "long":
                path = playlists.write_short_links(cfg, store, playlists.series_of(v), _series_videos(cfg, store, v))
                if path:
                    print(f"  Once it's public, link each Short of the series to it in Studio: the list is in {path}")
    youtube.set_thumbnails(yt, store, to_do()[1])
    if lists:
        # Last, so the uploads and thumbnails get today's quota first.
        _fill_missing(cfg, store, lists, gone)


def _fill_missing(cfg: Config, store: Store, lists, gone: set[str]) -> None:
    """Add videos already up, but missing from their series' playlist, until today's quota runs out.

    gone holds the ids of videos this run found are no longer on the channel. What's left when the quota
    runs out is added on the next run.
    """
    on_youtube = queue(
        cfg, [v for v in store.videos.values() if v.status == "uploaded" and v.video_id and v.video_id not in gone and not v.sample]
    )
    added = 0
    for name in dict.fromkeys(playlists.series_of(v) for v in on_youtube):
        try:
            added += lists.fill(name, [v for v in on_youtube if playlists.series_of(v) == name])
        except playlists.QuotaUsedUp:
            break
    if added:
        print(f"Added {added} video{'s' if added != 1 else ''} already on YouTube to {'their' if added != 1 else 'its'} playlist{'s' if added != 1 else ''}.")
    if lists.quota_gone:
        print("Today's YouTube quota ran out, so the rest of the playlists are filled on the next ghost upload.")


def _connect_for_upload(cfg: Config, browser: bool, fill: bool):
    """Sign in for ghost upload. Returns the client and whether videos can be added to playlists.

    A run nobody is watching that hasn't been given the playlist permission yet still uploads, leaving playlists
    for ghost playlists, rather than stop.
    """
    if fill and not browser:
        try:
            return youtube.connect(cfg, browser=False, edit=True), True
        except GhostError:
            yt = youtube.connect(cfg, browser=False)
            print("Not adding videos to playlists: the saved sign-in can't change playlists yet. Run ghost playlists once to allow it.")
            return yt, False
    return youtube.connect(cfg, browser=browser, edit=fill), fill


def _series_videos(cfg: Config, store: Store, video: Video) -> list[Video]:
    """Every video of this video's series, in posting order."""
    name = playlists.series_of(video)
    return queue(cfg, [v for v in store.videos.values() if playlists.series_of(v) == name and not v.sample])


def _linked_description(lists, video: Video) -> str | None:
    """A full video's description with its series' playlist link, making the playlist if needed. None: keep its own.

    Shorts keep their own: YouTube doesn't make links in a Short's description clickable.
    """
    from googleapiclient.errors import HttpError

    if not lists or video.kind != "long":
        return None
    try:
        pid = lists.playlist(playlists.series_of(video))
    except (GhostError, HttpError) as e:
        print(f"  Its description won't link the series' playlist: {e}")
        return None
    return playlists.with_link(video.description, pid) if pid else None


def _add_to_playlist(cfg: Config, store: Store, lists, video: Video) -> None:
    from googleapiclient.errors import HttpError

    on_youtube = [v for v in _series_videos(cfg, store, video) if v.status == "uploaded" and v.video_id]
    if lists.quota_gone:
        return
    before = len(lists.failed)
    try:
        lists.fill(playlists.series_of(video), on_youtube, only={video.video_id})
    except playlists.QuotaUsedUp:
        print("  Not added to its playlist yet: today's YouTube quota ran out. The next ghost upload adds it.")
        return
    except (GhostError, HttpError) as e:
        print(f"  Not added to its playlist: {e} The next ghost upload tries again.")
        return
    if len(lists.failed) > before:
        print("  The next ghost upload tries again.")


def do_playlists(cfg: Config, store: Store, series: str | None, add_links: bool, dry_run: bool, browser: bool) -> None:
    """Make each series' playlist if needed and add every uploaded video missing from it, in posting order."""
    on_youtube = [v for v in store.videos.values() if v.status == "uploaded" and v.video_id and not v.sample]
    if series:
        on_youtube = [v for v in on_youtube if playlists.series_of(v) == series]
    if not on_youtube:
        print(f"No videos of {series} are on YouTube yet." if series else "No videos are on YouTube yet.")
        return
    # A dry run only reads, which the upload sign-in allows already.
    yt = youtube.connect(cfg, browser=browser, edit=not dry_run)
    youtube.check_channel(yt, cfg.handle)
    found = youtube.fetch(yt, [v.video_id for v in on_youtube], "status,snippet")
    gone = [v for v in on_youtube if v.video_id not in found]
    for v in gone:
        print(f"{v.title}\n  is no longer on the channel ({v.url}), so it's left out.")
    ordered = queue(cfg, [v for v in on_youtube if v.video_id in found])
    lists = playlists.Playlists(yt, cfg, store, dry_run=dry_run)
    linked = 0
    for name in dict.fromkeys(playlists.series_of(v) for v in ordered):
        group = [v for v in ordered if playlists.series_of(v) == name]
        print(f'{playlists.title(cfg, name)}: {len(group)} video{"s" if len(group) != 1 else ""} on YouTube')
        failed = len(lists.failed)
        try:
            n = lists.fill(name, group)
            if add_links:
                linked += _add_links(yt, lists, name, group, found, dry_run)
        except playlists.QuotaUsedUp:
            break
        if not n and len(lists.failed) == failed:
            print("  every one is already in the playlist")
    added = lists.added
    would = "would be " if dry_run else ""
    print(f"{added} video{'s' if added != 1 else ''} {would}added to playlists.")
    if add_links:
        print(f"{linked} full video description{'s' if linked != 1 else ''} {would}changed.")
    if lists.quota_gone:
        print("Today's YouTube quota ran out, so the rest wait. The next ghost upload adds them, or run ghost playlists again "
              "after midnight Pacific time.")
    if lists.failed:
        n = len(lists.failed)
        print(f"{n} video{'s' if n != 1 else ''} couldn't be added (named above). Run ghost playlists again to add them.")


def _add_links(yt, lists, series: str, group: list[Video], found: dict[str, dict], dry_run: bool) -> int:
    """Add the playlist's link to the description of the series' full video on YouTube. Returns how many changed."""
    changed = 0
    for v in [v for v in group if v.kind == "long"]:
        item = found[v.video_id]
        old = item["snippet"].get("description", "")
        pid = lists.ids.get(series)
        if pid is None:
            # Only in a dry run, for a playlist not made yet.
            print(f"  would add the new playlist's link to the description of {v.title}")
            changed += 1
            continue
        new = playlists.with_link(old, pid)
        if new == old:
            if playlists.url(pid) not in old:
                print(f"  {v.title}: the description is too long to add the playlist's link.")
            continue
        print(f"  {'would add' if dry_run else 'adding'} the playlist's link to the description of {v.title}")
        if not dry_run:
            youtube.set_description(yt, item, new)
        changed += 1
    return changed


def do_short_links(cfg: Config, store: Store, series: str | None) -> int:
    """Print, and save, the list of Shorts to link to each series' full video in Studio."""
    names = dict.fromkeys(playlists.series_of(v) for v in queue(cfg, list(store.videos.values())) if not v.sample)
    names = [n for n in names if series is None or n == series]
    texts = []
    for name in names:
        group = [v for v in queue(cfg, list(store.videos.values())) if playlists.series_of(v) == name and not v.sample]
        path = playlists.write_short_links(cfg, store, name, group)
        if path:
            texts.append(f"{path.read_text(encoding='utf-8')}Saved to {path}")
    if not texts:
        print(f"The full video of {series} isn't on YouTube yet." if series else "No series has its full video on YouTube yet.")
        return 0
    print("\n\n".join(texts))
    return 0


def do_sync(cfg: Config, store: Store, reschedule: bool, dry_run: bool, browser: bool) -> None:
    yt = youtube.connect(cfg, browser=browser, edit=reschedule and not dry_run)
    playlist = youtube.check_channel(yt, cfg.handle)
    if dry_run:
        # Work on copies, so nothing in this run's records changes either.
        store = copy.copy(store)
        store.videos = {k: dataclasses.replace(v) for k, v in store.videos.items()}
    # An upload stopped partway may be on YouTube after all, holding its time; or not, holding nothing.
    for v in [v for v in store.videos.values() if v.status == "uploading"]:
        print(f"{v.title}\n  its last upload stopped partway.")
        state = youtube.resume(yt, store, v, playlist, save=not dry_run)
        if state == "done":
            print(f"  YouTube got all of it after all: {v.url}")
        elif state == "waiting":
            print("  YouTube is still taking in the file. Run ghost sync again later.")
        else:
            print("  It will be uploaded again on the next ghost upload.")
    found = pull(yt, cfg, store, save=not dry_run)
    if not reschedule:
        print("Publish times match YouTube." if not dry_run else "That's what syncing would change.")
        return

    # Scheduled videos not public yet, and not so close to their time that YouTube may be publishing them.
    soon = datetime.now(timezone.utc) + LEAD
    movable = [
        v
        for v in store.videos.values()
        if v.status == "uploaded"
        and v.video_id in found
        and found[v.video_id]["status"].get("privacyStatus") == "private"
        and v.publish_at
        and datetime.fromisoformat(v.publish_at) > soon
    ]
    taken = _taken(store)
    for v in movable:
        del taken[v.kind][v.key]
    plan = []
    for v in queue(cfg, movable):
        when = _slot(cfg, v, taken)
        taken[v.kind][v.key] = when
        if when != datetime.fromisoformat(v.publish_at):
            plan.append((v, when))
    if not plan:
        print(f"All {len(movable)} scheduled videos are already on the times in ghost.toml.")
        return
    for v, when in plan:
        print(f"{v.title}\n  was: {_when(cfg, datetime.fromisoformat(v.publish_at))}\n  now: {_when(cfg, when)}")
        if not dry_run:
            youtube.set_publish_time(yt, cfg, found[v.video_id], when)
            v.publish_at = when.isoformat()
            store.put(v)
    print(f"{len(plan)} video{'s' if len(plan) != 1 else ''} {'would be ' if dry_run else ''}rescheduled on YouTube.")


def pull(yt, cfg: Config, store: Store, save: bool) -> dict[str, dict]:
    """Copy each uploaded video's publish time from YouTube into videos.json. Returns what YouTube said, by id."""
    uploaded = [v for v in store.videos.values() if v.status == "uploaded" and v.video_id]
    found = youtube.fetch(yt, [v.video_id for v in uploaded], youtube.CHECK_PARTS)
    now = datetime.now(timezone.utc)
    for v in uploaded:
        item = found.get(v.video_id)
        state = youtube.received(item, youtube.file_size(store, v), v.kind) if item else "gone"
        if state == "redo":
            print(f"{v.title}\n  never finished uploading: {v.url} will never go public. Delete it in YouTube Studio.")
            print("  This video will be uploaded again on the next ghost upload.")
            _requeue(store, v, save)
            continue
        if state == "refused":
            print(f"{v.title}\n  was turned down by YouTube ({youtube.why_refused(item)}): {v.url}. It won't be sent again.")
        if state == "gone":
            if not v.publish_at or datetime.fromisoformat(v.publish_at) > now:
                # Deleted before anyone saw it, such as a copy that never finished: send it again.
                print(f"{v.title}\n  is no longer on the channel ({v.url}) and never went public. It will be uploaded again.")
                _requeue(store, v, save)
            else:
                print(f"{v.title}\n  is no longer on the channel ({v.url}). It won't be uploaded again; remove it from videos.json to re-upload.")
                # It won't go public again, so its time is free for another video.
                if v.publish_at:
                    v.publish_at = ""
                    if save:
                        store.put(v)
            continue
        when = youtube.published_at(found[v.video_id])
        old = datetime.fromisoformat(v.publish_at) if v.publish_at else None
        if when != old:
            print(f"{v.title}\n  changed on YouTube: {_when(cfg, old)} -> {_when(cfg, when)}")
            v.publish_at = when.isoformat() if when else ""
            if save:
                store.put(v)
    return found


def _requeue(store: Store, v: Video, save: bool) -> None:
    """Forget a video's copy on YouTube, so the next ghost upload sends it again in its usual turn."""
    v.status, v.video_id, v.publish_at, v.thumbnail_set = "ready", "", "", False
    if save:
        store.put(v)


def queue(cfg: Config, videos: list) -> list:
    """Videos in posting order: series by [series] order in ghost.toml, then by season number.

    A Short can be remade after later ones, so the order they were made is not the order of the story.
    Series not listed there post in the order they were made. A series' full video always comes after its Shorts.
    """
    rank = {name: i for i, name in enumerate(cfg.series_order)}

    def place(v):
        listed = _series(v.key) in rank
        season = re.search(r"/season-(\d+)/", v.key)
        return rank.get(_series(v.key), len(rank)), v.kind == "long", int(season[1]) if listed and season else 0

    return sorted(videos, key=place)


def _series(key: str) -> str:
    return "/".join(key.split("/")[:2])


def _taken(store: Store) -> dict[str, dict[str, datetime]]:
    """Publish times in use on YouTube: kind -> video key -> time.

    Only uploaded videos hold a time. One picked for an upload that never finished holds nothing,
    and counting it would push every Short after it.
    """
    out = {"short": {}, "long": {}}
    for v in store.videos.values():
        if v.status == "uploaded" and v.publish_at:
            out[v.kind][v.key] = datetime.fromisoformat(v.publish_at)
    return out


def _slot(cfg: Config, video: Video, taken: dict[str, dict[str, datetime]]) -> datetime:
    """The next free time. A full video waits until every Short of its series is out.

    A Short goes after every Short already scheduled, so a new or freed slot never puts it ahead of them.
    """
    after = datetime.now(timezone.utc)
    if video.kind == "short":
        after = max([after, *taken["short"].values()])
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



@dataclasses.dataclass
class Stats:
    """What ghost stats found. public holds (went public, video, YouTube's item) for each video shown, newest first."""

    made_at: datetime
    today: date  # the last day Analytics was asked about, in Pacific time
    public: list
    watch: dict[str, dict]
    waiting: int = 0  # uploaded but not public yet
    gone: int = 0  # uploaded but no longer on the channel


def gather_stats(
    cfg: Config, store: Store, limit: int | None, since: date | None, browser: bool, now: datetime | None = None
) -> Stats | None:
    """Read how each public video is doing. None when nothing is on YouTube yet."""
    uploaded = [v for v in store.videos.values() if v.status == "uploaded" and v.video_id and not v.sample]
    if not uploaded:
        return None
    yt, ya = youtube.connect_analytics(cfg, browser=browser)
    youtube.check_channel(yt, cfg.handle)
    found = youtube.fetch(yt, [v.video_id for v in uploaded], part="statistics,status,snippet")
    now = now or datetime.now(timezone.utc)
    public, waiting, gone = [], 0, 0
    for v in uploaded:
        item = found.get(v.video_id)
        when = youtube.published_at(item) if item else None
        if not item:
            gone += 1
        elif item["status"].get("privacyStatus") == "public" and when and when <= now:
            if since is None or when.astimezone(ZoneInfo(cfg.timezone)).date() >= since:
                public.append((when, v, item))
        else:
            waiting += 1
    public.sort(key=lambda p: p[0], reverse=True)
    public = public[:limit] if limit is not None else public

    pacific = ZoneInfo("America/Los_Angeles")  # Analytics counts days in Pacific time.
    today = now.astimezone(pacific).date()
    watch = {}
    if public:
        start = min(when for when, _, _ in public).astimezone(pacific).date()
        watch = youtube.watch_numbers(ya, [v.video_id for _, v, _ in public], start, today)
    return Stats(now, today, public, watch, waiting, gone)


def do_stats(
    cfg: Config,
    store: Store,
    limit: int | None,
    since: date | None,
    browser: bool,
    now: datetime | None = None,
    json_file: Path | None = None,
) -> None:
    """Print how each public video is doing, newest first, as plain text to read or paste."""
    stats = gather_stats(cfg, store, limit, since, browser, now)
    if json_file:
        json_file.write_text(json.dumps(stats_data(cfg, stats, now), indent=2) + "\n", encoding="utf-8")
    print(full_stats_text(cfg, stats))


def full_stats_text(cfg: Config, stats: Stats | None) -> str:
    """The report ghost stats prints, with the note on videos not shown."""
    if stats is None:
        return "No videos are on YouTube yet."
    text = stats_text(cfg, stats.public, stats.watch, stats.today)
    notes = []
    if stats.waiting:
        notes.append(f"{stats.waiting} video{'s' if stats.waiting != 1 else ''} not public yet")
    if stats.gone:
        notes.append(f"{stats.gone} no longer on the channel")
    if notes:
        text += f"\n\nNot shown: {', '.join(notes)}."
    return text


def stats_data(cfg: Config, stats: Stats | None, now: datetime | None = None) -> dict:
    """The same numbers as the report, for a program to read. The format is in the README."""
    made_at = stats.made_at if stats else (now or datetime.now(timezone.utc))
    videos = []
    for when, v, item in stats.public if stats else []:
        counts = item.get("statistics", {})
        w = stats.watch.get(v.video_id) or {}
        videos.append(
            {
                "video_id": v.video_id,
                "url": v.url,
                "title": v.title,
                "kind": v.kind,
                "series": "/".join(v.key.split("/")[:2]),
                "public_since": _utc(when),
                "views": int(counts.get("viewCount", 0)),
                "likes": int(counts["likeCount"]) if "likeCount" in counts else None,  # None when hidden
                "comments": int(counts.get("commentCount", 0)),
                "average_view_seconds": float(w["averageViewDuration"]) if "averageViewDuration" in w else None,
                "average_view_percent": float(w["averageViewPercentage"]) if "averageViewPercentage" in w else None,
                "engaged_views": int(w["engagedViews"]) if "engagedViews" in w else None,
            }
        )
    return {
        "format": 1,
        "channel": cfg.channel_name,
        "made_at": _utc(made_at),
        "analytics_through": stats.today.isoformat() if stats else None,
        "videos": videos,
        "totals": {
            "videos": len(videos),
            "views": sum(x["views"] for x in videos),
            "likes": sum(x["likes"] or 0 for x in videos),
            "comments": sum(x["comments"] for x in videos),
        },
        "not_public_yet": stats.waiting if stats else 0,
        "no_longer_on_channel": stats.gone if stats else 0,
    }


def _utc(when: datetime) -> str:
    return when.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def stats_text(cfg: Config, public: list, watch: dict[str, dict], today: date) -> str:
    """The stats report. public holds (went public, video, YouTube's item) for each video, in the order to show."""
    lines = [f"{cfg.channel_name} stats, {today:%b %d %Y}"]
    if not public:
        return "\n".join([*lines, "", "No videos match."])
    lines.append("Views, likes and comments are live. Watch numbers come from Analytics, which runs a day or two behind.")
    totals = {"viewCount": 0, "likeCount": 0, "commentCount": 0}
    for when, v, item in public:
        counts = item.get("statistics", {})
        for k in totals:
            totals[k] += int(counts.get(k, 0))
        kind = "Short" if v.kind == "short" else "Full video"
        lines += ["", v.title, f"  {kind}, public since {when.astimezone(ZoneInfo(cfg.timezone)):%a %b %d %Y}  {v.url}"]
        lines.append(
            f"  {_count(counts, 'viewCount')} views, {_count(counts, 'likeCount')} likes, {_count(counts, 'commentCount')} comments"
        )
        w = watch.get(v.video_id)
        if not w:
            lines.append("  Watch numbers: not in Analytics yet")
            continue
        watched = f"  Average watched: {_duration(w.get('averageViewDuration', 0))} ({w.get('averageViewPercentage', 0):.0f}%)"
        if "engagedViews" in w:
            watched += f", {int(w['engagedViews']):,} engaged views"
        lines.append(watched)
    n = len(public)
    lines += [
        "",
        f"Total for {n} video{'s' if n != 1 else ''}: {totals['viewCount']:,} views, {totals['likeCount']:,} likes, "
        f"{totals['commentCount']:,} comments",
    ]
    return "\n".join(lines)


def _count(counts: dict, key: str) -> str:
    # A channel can hide like counts; YouTube then leaves the field out.
    return f"{int(counts[key]):,}" if key in counts else "hidden"


def _duration(seconds: float) -> str:
    seconds = round(seconds)
    return f"{seconds // 60}:{seconds % 60:02d}"


if __name__ == "__main__":
    sys.exit(main())
