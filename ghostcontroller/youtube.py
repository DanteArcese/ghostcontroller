"""Everything that talks to YouTube."""

import json
import os
import time
from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path

from .config import Config, GhostError
from .store import Store, Video

# upload: add videos and thumbnails. readonly: check which channel is signed in and
# whether a video finished processing.
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
# Only `ghost sync --reschedule` asks for this: changing the publish time of a video already up.
EDIT_SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
# Only `ghost stats` asks for this: reading watch time and the other Analytics numbers.
ANALYTICS_SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"
# Read from Analytics, by video. engagedViews is newer than the rest, so a run can go on without it.
WATCH_METRICS = ("engagedViews", "averageViewDuration", "averageViewPercentage")
# Status fields to send back when changing a publish time. YouTube resets any that are left out.
KEEP_STATUS = ("privacyStatus", "embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")
CHUNK = 8 * 1024 * 1024


def connect(cfg: Config, browser: bool = True, edit: bool = False):
    """Sign in (opening a browser the first time) and return the YouTube client.

    With browser=False, a missing or expired sign-in stops with an error instead, for runs nobody is watching.
    With edit=True, the sign-in must also allow changing videos already on the channel.
    """
    from googleapiclient.discovery import build

    creds = _sign_in(cfg, browser, [EDIT_SCOPE] if edit else [], "permission to change videos on the channel")
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def connect_analytics(cfg: Config, browser: bool = True):
    """Sign in like connect(), also allowing Analytics to be read. Returns the YouTube and Analytics clients."""
    from googleapiclient.discovery import build

    creds = _sign_in(cfg, browser, [ANALYTICS_SCOPE], "read-only permission to see the channel's Analytics")
    return (
        build("youtube", "v3", credentials=creds, cache_discovery=False),
        build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False),
    )


def _sign_in(cfg: Config, browser: bool, extra: list[str], why: str):
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    check_client_file(cfg.client_secret)
    needed = SCOPES + extra
    creds, had = None, []
    if cfg.token.exists():
        try:
            # The permissions this sign-in was given, so that signing in again never drops one.
            creds = Credentials.from_authorized_user_file(str(cfg.token))
            had = list(creds.scopes or [])
        except ValueError:
            creds = None
    if creds and not creds.has_scopes(needed):
        if browser:
            print(f"This needs {why}, so you need to sign in again.")
        creds = None
    if creds and not creds.valid and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError:
            print("The saved YouTube sign-in has expired, so you need to sign in again.")
            creds = None
    if (not creds or not creds.valid) and not browser:
        raise GhostError("The YouTube sign-in is missing or has expired. Run: ghost auth")
    if not creds or not creds.valid:
        print("Opening your browser to sign in to YouTube. Pick the channel's account.")
        flow = InstalledAppFlow.from_client_secrets_file(str(cfg.client_secret), sorted({*needed, *had}))
        creds = flow.run_local_server(port=0)
    _write_private(cfg.token, creds.to_json())
    return creds


def check_client_file(path: Path) -> None:
    if not path.is_file():
        raise GhostError(f"YouTube login file not found. Save it as {path} (see README, part 2).")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        raise GhostError(f"{path} is not a valid JSON file. Download it again from Google Cloud.") from None
    if not isinstance(raw, dict) or "installed" not in raw:
        raise GhostError(f'{path} is not a "Desktop app" login. Create an OAuth client of that type and use its JSON.')


def _write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(path, 0o600)


def check_channel(yt, handle: str) -> str:
    """Stop unless the signed-in account is the right channel. Returns its uploads playlist."""
    items = yt.channels().list(part="snippet,contentDetails", mine=True).execute().get("items", [])
    if not items:
        raise GhostError("This Google account has no YouTube channel. Delete secrets/token.json and run: ghost auth")
    found = items[0]["snippet"].get("customUrl", "")
    if found.lower().lstrip("@") != handle.lower().lstrip("@"):
        raise GhostError(
            f"Signed in to {found or items[0]['snippet']['title']}, but ghost.toml says {handle}. "
            "Delete secrets/token.json and run: ghost auth"
        )
    return items[0]["contentDetails"]["relatedPlaylists"]["uploads"]


def body(video: Video, cfg: Config, publish_at: datetime | None) -> dict:
    status = {
        # Always set: YouTube makes a video public when this is left out.
        "privacyStatus": "private",
        "selfDeclaredMadeForKids": cfg.made_for_kids,
        # This flag is for realistic altered footage, which game screens are not.
        "containsSyntheticMedia": False,
    }
    if publish_at:
        status["publishAt"] = publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "snippet": {
            "title": video.title,
            "description": video.description,
            "tags": video.tags,
            "categoryId": cfg.category_id,
        },
        "status": status,
    }


def upload(
    yt,
    store: Store,
    cfg: Config,
    video: Video,
    uploads_playlist: str,
    choose_time: Callable[[], datetime | None],
    sleep=time.sleep,
) -> None:
    """Upload one video, saving progress so that nothing is ever uploaded twice."""
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    if video.sample:
        raise GhostError(f"{video.key} was made from sample data and can't be uploaded.")
    if video.status == "uploading" and resume(yt, store, video, uploads_playlist):
        print(f"  already on YouTube from an earlier run: {video.url}")
        return

    publish_at = choose_time()
    video.status = "uploading"
    video.publish_at = publish_at.isoformat() if publish_at else ""
    store.put(video)

    path = store.library / video.file
    media = MediaFileUpload(str(path), mimetype="video/mp4", chunksize=CHUNK, resumable=True)
    request = yt.videos().insert(part="snippet,status", body=body(video, cfg, publish_at), media_body=media)
    response, failures = None, 0
    while response is None:
        try:
            progress, response = request.next_chunk()
            failures = 0
            if progress:
                print(f"  {progress.progress():.0%}", flush=True)
        except (HttpError, OSError) as e:
            temporary = not isinstance(e, HttpError) or e.resp.status in (500, 502, 503, 504)
            failures += 1
            if not temporary:
                # YouTube refused it, so nothing was created.
                video.status, video.publish_at = "ready", ""
                store.put(video)
                raise GhostError(explain(e)) from None
            if failures > 6:
                raise GhostError("The connection to YouTube kept failing. Run ghost upload again later.") from None
            sleep(2**failures)
    video.video_id, video.status = response["id"], "uploaded"
    store.put(video)


def set_thumbnail(yt, store: Store, video: Video, wait: float = 600, sleep=time.sleep) -> bool:
    """Set the thumbnail. False if YouTube isn't ready yet; the next upload run tries again."""
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    # YouTube may ignore a Short's thumbnail if it arrives before processing ends.
    waited = 0.0
    while video.kind == "short":
        items = yt.videos().list(part="processingDetails", id=video.video_id).execute().get("items", [])
        if not items:
            print(f"  {video.url} is no longer on the channel; skipping its thumbnail.")
            return False
        state = items[0].get("processingDetails", {}).get("processingStatus")
        if state != "processing":
            break
        if waited >= wait:
            print("  YouTube is still processing it. The thumbnail will be set on the next ghost upload.")
            return False
        sleep(15)
        waited += 15
    try:
        image = MediaFileUpload(str(store.library / video.thumbnail), mimetype="image/jpeg")
        yt.thumbnails().set(videoId=video.video_id, media_body=image).execute()
    except HttpError as e:
        print(f"  The video is up, but its thumbnail was not set: {explain(e)}")
        return False
    video.thumbnail_set = True
    store.put(video)
    return True


def fetch(yt, video_ids: list[str], part: str = "status,snippet") -> dict[str, dict]:
    """Status and snippet (or the given parts) of each video still on the channel, by id."""
    out = {}
    for i in range(0, len(video_ids), 50):
        batch = video_ids[i : i + 50]
        items = yt.videos().list(part=part, id=",".join(batch)).execute().get("items", [])
        out.update({item["id"]: item for item in items})
    return out


def published_at(item: dict) -> datetime | None:
    """When a video goes (or went) public, or None if it is private or unlisted with no date."""
    status = item.get("status", {})
    when = status.get("publishAt") or (item.get("snippet", {}).get("publishedAt") if status.get("privacyStatus") == "public" else "")
    return datetime.fromisoformat(when).astimezone(timezone.utc) if when else None


def set_publish_time(yt, cfg: Config, item: dict, when: datetime) -> None:
    """Change when a scheduled video goes public."""
    from googleapiclient.errors import HttpError

    status = {k: item["status"][k] for k in KEEP_STATUS if k in item["status"]}
    status.setdefault("selfDeclaredMadeForKids", cfg.made_for_kids)
    status["publishAt"] = when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        yt.videos().update(part="status", body={"id": item["id"], "status": status}).execute()
    except HttpError as e:
        raise GhostError(explain(e)) from None
    item["status"]["publishAt"] = status["publishAt"]


def resume(yt, store: Store, video: Video, uploads_playlist: str, save: bool = True) -> bool:
    """Settle a video whose last upload stopped partway. True if YouTube has it after all.

    If YouTube has it, it's marked uploaded, and its publish time is read from YouTube with the rest.
    If not, the time picked for that upload is cleared, since it's held by nothing on YouTube.
    """
    found = _find_recent(yt, uploads_playlist, video.title)
    if found:
        video.video_id, video.status = found, "uploaded"
    else:
        video.publish_at = ""
    if save:
        store.put(video)
    return bool(found)


def _find_recent(yt, playlist: str, title: str) -> str:
    items = yt.playlistItems().list(part="snippet", playlistId=playlist, maxResults=50).execute().get("items", [])
    return next((i["snippet"]["resourceId"]["videoId"] for i in items if i["snippet"]["title"] == title), "")


def watch_numbers(ya, video_ids: list[str], start: date, end: date) -> dict[str, dict]:
    """Analytics numbers for each video from start to end (inclusive dates, Pacific time), by id.

    Videos with no Analytics data yet (YouTube adds it a day or two late) are left out.
    """
    from googleapiclient.errors import HttpError

    out, metrics = {}, list(WATCH_METRICS)
    i = 0
    while i < len(video_ids):
        batch = video_ids[i : i + 200]
        try:
            response = (
                ya.reports()
                .query(
                    ids="channel==MINE",
                    startDate=start.isoformat(),
                    endDate=end.isoformat(),
                    metrics=",".join(metrics),
                    dimensions="video",
                    filters="video==" + ",".join(batch),
                    maxResults=200,
                    sort="video",
                )
                .execute()
            )
        except HttpError as e:
            if e.resp.status == 400 and "engagedViews" in metrics:
                # An older Analytics version without engaged views: carry on with the rest.
                metrics.remove("engagedViews")
                continue
            raise GhostError(explain_analytics(e)) from None
        names = [h["name"] for h in response.get("columnHeaders", [])]
        for row in response.get("rows", []):
            numbers = dict(zip(names, row))
            out[numbers.pop("video")] = numbers
        i += 200
    return out


def explain_analytics(e) -> str:
    """Turn a YouTube Analytics error into something to act on."""
    reason, message = _reason(e)
    if reason in ("accessNotConfigured", "SERVICE_DISABLED") or "has not been used" in message or "is disabled" in message:
        return (
            "The YouTube Analytics API is not turned on in your Google Cloud project. Turn it on "
            "(README, \"See how videos are doing\"), wait a few minutes, then run ghost stats again."
        )
    if reason in ("insufficientPermissions", "forbidden", "ACCESS_TOKEN_SCOPE_INSUFFICIENT"):
        return "The saved sign-in can't read Analytics. Run ghost stats again and allow the Analytics permission."
    return explain(e)


def _reason(e) -> tuple[str, str]:
    try:
        error = json.loads(e.content)["error"]
    except (ValueError, KeyError, TypeError):
        return "", str(e)
    if not isinstance(error, dict):
        return "", str(e)
    message = str(error.get("message", "")) or str(e)
    for key in ("errors", "details"):
        for item in error.get(key) or []:
            if isinstance(item, dict) and item.get("reason"):
                return item["reason"], message
    return "", message


def explain(e) -> str:
    """Turn a YouTube error into something to act on."""
    reason, message = _reason(e)
    hints = {
        "quotaExceeded": "Today's YouTube API quota is used up. It resets at midnight Pacific time.",
        "uploadLimitExceeded": "YouTube's daily upload limit for this channel is reached. Try again tomorrow.",
        "accessNotConfigured": "The YouTube Data API v3 is not turned on in your Google Cloud project (README, part 2).",
    }
    if reason in hints:
        return hints[reason]
    if "thumbnail" in message.lower() and e.resp.status == 403:
        return "The channel can't use custom thumbnails yet. Verify its phone number at youtube.com/verify."
    return f"YouTube said: {message}" + (f" ({reason})" if reason else "")
