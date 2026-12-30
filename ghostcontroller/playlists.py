"""One YouTube playlist per series, and the list of Shorts to link to a series' full video in Studio."""

import json
import os
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import games
from .config import Config, GhostError
from .store import Store, Video

# How a full video's description points to the rest of its series.
LINK_LINE = "Every season of this run, in order: {url}"
STUDIO = "https://studio.youtube.com/video/{id}/edit"
# 409s YouTube sometimes gives an insert that should work, such as the first video added to a new playlist.
# Seen as alreadyExists on a playlist that was still empty: not a real duplicate, and gone on a retry.
TRY_AGAIN = ("alreadyExists", "conflict", "SERVICE_UNAVAILABLE", "backendError", "rateLimitExceeded")
# Waits between tries, in seconds.
WAITS = (2, 4, 8, 16)


class QuotaUsedUp(GhostError):
    """Today's YouTube quota ran out. Nothing more can be done until it resets at midnight Pacific time."""


def url(playlist_id: str) -> str:
    return f"https://www.youtube.com/playlist?list={playlist_id}"


def series_of(video: Video) -> str:
    return "/".join(video.key.split("/")[:2])


def title(cfg: Config, series: str) -> str:
    """The playlist's name: from [playlists] titles in ghost.toml, or made from the game's name."""
    if series in cfg.playlist_titles:
        return cfg.playlist_titles[series]
    game_key, series_id = series.split("/")
    try:
        name = games.get(game_key).name
    except GhostError:
        name = game_key
    return f"AI Plays {name}: {series_id}"


def describe(cfg: Config, series: str) -> str:
    game_key = series.split("/")[0]
    try:
        name = games.get(game_key).name
    except GhostError:
        name = game_key
    return (
        f"Every season in order, then the full video. An AI plays {name} and explains every decision. "
        f"No human picks, and the voice is AI too.\n\n{cfg.channel_name} {cfg.handle}"
    )


def with_link(description: str, playlist_id: str) -> str:
    """The description with a line linking the series' playlist, just above the channel's sign-off at the end.

    Unchanged if the link is already there, or if adding it would go over YouTube's 5000 characters.
    """
    link = url(playlist_id)
    if link in description:
        return description
    parts = description.split("\n\n")
    line = LINK_LINE.format(url=link)
    out = "\n\n".join([*parts[:-1], line, parts[-1]]) if len(parts) > 1 else f"{description}\n\n{line}"
    return out if len(out) <= 5000 else description


class Saved:
    """Which playlist belongs to each series (library/playlists.json), so none is ever made twice."""

    def __init__(self, library: Path):
        self.path = library / "playlists.json"
        self.ids: dict[str, str] = {}
        if self.path.exists():
            try:
                self.ids = dict(json.loads(self.path.read_text(encoding="utf-8")))
            except (ValueError, TypeError) as e:
                raise GhostError(f"{self.path} is damaged ({e}). Delete it: ghost finds the playlists by name again.") from None

    def put(self, series: str, playlist_id: str) -> None:
        self.ids[series] = playlist_id
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.ids, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)


class Playlists:
    """Finds, makes and fills each series' playlist. Remembers what it read, for one run.

    With dry_run, nothing is made or added on YouTube, and nothing is saved: it only says what would be.
    """

    def __init__(self, yt, cfg: Config, store: Store, dry_run: bool = False, sleep=time.sleep):
        self.yt, self.cfg, self.dry_run, self.sleep = yt, cfg, dry_run, sleep
        self.failed: list[Video] = []  # videos that couldn't be added this run
        self.added = 0  # videos added (or that would be, in a dry run) this run
        self.quota_gone = False  # set once YouTube says today's quota is used up; nothing more is tried
        self.saved = Saved(store.library)
        self.ids: dict[str, str | None] = {}
        self.items: dict[str, list[str]] = {}  # playlist id -> video ids, in playlist order
        self._mine: dict[str, str] | None = None

    def playlist(self, series: str) -> str | None:
        """The series' playlist id, making the playlist if there is none. None in a dry run that would make it."""
        if series in self.ids:
            return self.ids[series]
        found = self.saved.ids.get(series)
        if found and not self._exists(found):
            print(f"The playlist for {series} is no longer on the channel ({url(found)}).")
            found = None
        name = title(self.cfg, series)
        if not found:
            # Made by an earlier run whose record was lost, or by hand: use it rather than make a second one.
            found = self._by_title().get(name)
        if not found:
            if self.dry_run:
                print(f'Would make the {self.cfg.playlist_privacy} playlist "{name}"')
                self.ids[series] = None
                return None
            found = self._make(name, describe(self.cfg, series))
            print(f'Made the {self.cfg.playlist_privacy} playlist "{name}": {url(found)}')
        if not self.dry_run and self.saved.ids.get(series) != found:
            self.saved.put(series, found)
        self.ids[series] = found
        return found

    def fill(self, series: str, ordered: list[Video], only: set[str] | None = None) -> int:
        """Add the series' videos missing from its playlist, each in its place by posting order. Returns how many.

        ordered is every uploaded video of the series in posting order (Shorts by season, then the full video).
        With only, just those video ids are added; the rest only help place them.
        A video that can't be added is named and skipped, so one refusal stops no other; they're kept in failed.
        When today's quota runs out, QuotaUsedUp stops it, and later calls do nothing.
        """
        if self.quota_gone:
            return 0
        pid = self.playlist(series)
        current = self._items(pid) if pid else []
        wanted = [v.video_id for v in ordered if v.video_id]
        added = 0
        for i, v in enumerate(ordered):
            if not v.video_id or v.video_id in current or (only is not None and v.video_id not in only):
                continue
            if any(f.video_id == v.video_id for f in self.failed):
                continue  # refused once this run already; the next run tries again
            position = _place(current, wanted, i)
            if self.dry_run:
                print(f'  would add {v.title} to "{title(self.cfg, series)}"')
            else:
                try:
                    new = self._add(pid, v.video_id, position)
                except QuotaUsedUp:
                    raise
                except GhostError as e:
                    print(f"  {v.title} was not added: {e}")
                    self.failed.append(v)
                    current = self._items(pid)
                    continue
                # A retry may have read the playlist again.
                current = self._items(pid)
                print(f'  {"added" if new else "already there:"} {v.title} {"to " if new else "in "}"{title(self.cfg, series)}"')
                if not new:
                    continue
            if v.video_id not in current:
                current.insert(position, v.video_id)
            added += 1
            self.added += 1
        return added

    def _exists(self, playlist_id: str) -> bool:
        items = self._run(self.yt.playlists().list(part="id", id=playlist_id, maxResults=1)).get("items", [])
        return bool(items)

    def _by_title(self) -> dict[str, str]:
        """The channel's playlists, by title. The first one listed wins if two share a title."""
        if self._mine is None:
            self._mine, token = {}, None
            while True:
                page = self._run(self.yt.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=token))
                for item in page.get("items", []):
                    self._mine.setdefault(item["snippet"]["title"], item["id"])
                token = page.get("nextPageToken")
                if not token:
                    break
        return self._mine

    def _make(self, name: str, description: str) -> str:
        body = {"snippet": {"title": name[:150], "description": description}, "status": {"privacyStatus": self.cfg.playlist_privacy}}
        made = self._run(self.yt.playlists().insert(part="snippet,status", body=body), f'Could not make the playlist "{name}".')
        self._by_title()[name] = made["id"]
        self.items[made["id"]] = []
        return made["id"]

    def _items(self, playlist_id: str) -> list[str]:
        if playlist_id not in self.items:
            out, token = [], None
            while True:
                page = self._run(self.yt.playlistItems().list(part="snippet", playlistId=playlist_id, maxResults=50, pageToken=token))
                items = sorted(page.get("items", []), key=lambda i: i["snippet"].get("position", 0))
                out += [i["snippet"]["resourceId"]["videoId"] for i in items]
                token = page.get("nextPageToken")
                if not token:
                    break
            self.items[playlist_id] = out
        return self.items[playlist_id]

    def _add(self, playlist_id: str, video_id: str, position: int) -> bool:
        """Add one video at this position. True if added; False if YouTube shows it's already in the playlist.

        A 409 is tried again after a wait. If one keeps coming, the playlist is read again: an insert YouTube
        answered with an error may have gone through after all, and then the video is there.
        """
        from googleapiclient.errors import HttpError

        from .youtube import _reason, explain

        snippet = {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}, "position": position}
        for wait in (*WAITS, None):
            try:
                self._run(self.yt.playlistItems().insert(part="snippet", body={"snippet": snippet}), raw=True)
                return True
            except HttpError as e:
                reason = _reason(e)[0]
                if reason == "videoAlreadyInPlaylist":
                    self._there_after_all(playlist_id, video_id)
                    return False
                if reason == "manualSortRequired" and "position" in snippet:
                    # The playlist was set to sort by date or popularity in Studio, so YouTube places it.
                    del snippet["position"]
                    continue
                if reason not in TRY_AGAIN and e.resp.status != 409:
                    raise GhostError(f"Could not add https://youtu.be/{video_id} to its playlist. {explain(e)}") from None
                if self._there_after_all(playlist_id, video_id):
                    return False
                if wait is None:
                    raise GhostError(
                        f"Could not add https://youtu.be/{video_id} to its playlist. {explain(e)} Run ghost playlists again later."
                    ) from None
                self.sleep(wait)
        return True

    def _run(self, request, what: str = "", raw: bool = False) -> dict:
        """Send one request. Running out of quota raises QuotaUsedUp; any other refusal a GhostError, or with raw
        the HttpError itself, for the caller to read."""
        from googleapiclient.errors import HttpError

        from .youtube import _reason, explain

        try:
            return request.execute()
        except HttpError as e:
            if _reason(e)[0] in ("quotaExceeded", "dailyLimitExceeded"):
                self.quota_gone = True
                raise QuotaUsedUp(explain(e)) from None
            if raw:
                raise
            raise GhostError(f"{what} {explain(e)}".strip()) from None

    def _there_after_all(self, playlist_id: str, video_id: str) -> bool:
        """Read the playlist again, so the next video is placed by what's really there. True if this video is in it."""
        self.items.pop(playlist_id, None)
        fresh = self._items(playlist_id)
        return video_id in fresh


def _place(current: list[str], wanted: list[str], i: int) -> int:
    """Where wanted[i] goes in current: just after the nearest earlier video already there,
    or else just before the nearest later one, or else at the end. Other videos in the playlist stay put."""
    for earlier in reversed(wanted[:i]):
        if earlier in current:
            return current.index(earlier) + 1
    for later in wanted[i + 1 :]:
        if later in current:
            return current.index(later)
    return len(current)


def short_links(cfg: Config, store: Store, series: str, ordered: list[Video]) -> str | None:
    """The checklist for linking each of a series' Shorts to its full video in Studio. None until the full video is up.

    ordered is the series' videos in posting order.
    """
    full = next((v for v in ordered if v.kind == "long" and v.status == "uploaded" and v.video_id), None)
    shorts = [v for v in ordered if v.kind == "short" and v.status == "uploaded" and v.video_id]
    if not full or not shorts:
        return None
    if full.publish_at:
        when = datetime.fromisoformat(full.publish_at).astimezone(ZoneInfo(cfg.timezone))
        public = f"goes public {when:%a %b %d %Y, %H:%M %Z}"
    else:
        public = "private, not scheduled"
    lines = [
        f"Link each Short of {title(cfg, series)} to its full video",
        "",
        f"Full video: {full.title}",
        f"  {full.url}  ({public})",
        "",
        "YouTube's API can't set a Short's related video, so this is done in YouTube Studio. For each Short:",
        "open its link below, find Related video, pick the full video, and Save.",
        "Studio can only pick the full video once it's public or unlisted, so do this once it has gone public.",
        "",
    ]
    for v in shorts:
        lines += [f"[ ] {v.title}", f"    {STUDIO.format(id=v.video_id)}"]
    lines += ["", f"{len(shorts)} Short{'s' if len(shorts) != 1 else ''}."]
    return "\n".join(lines) + "\n"


def write_short_links(cfg: Config, store: Store, series: str, ordered: list[Video]) -> Path | None:
    """Save the checklist next to the series' videos, as library/<series>/short-links.txt. None if there's none yet."""
    text = short_links(cfg, store, series, ordered)
    if text is None:
        return None
    path = store.library / series / "short-links.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
