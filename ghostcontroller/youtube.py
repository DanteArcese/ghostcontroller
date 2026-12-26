"""Everything that talks to YouTube."""

import json
import os
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from .config import Config, GhostError
from .store import Store, Video

# upload: add videos and thumbnails. readonly: check which channel is signed in and
# whether a video finished processing.
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
CHUNK = 8 * 1024 * 1024


def connect(cfg: Config):
    """Sign in (opening a browser the first time) and return the YouTube client."""
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    check_client_file(cfg.client_secret)
    creds = None
    if cfg.token.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(cfg.token), SCOPES)
        except ValueError:
            creds = None
    if creds and not creds.valid and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError:
            print("The saved YouTube sign-in has expired, so you need to sign in again.")
            creds = None
    if not creds or not creds.valid:
        print("Opening your browser to sign in to YouTube. Pick the channel's account.")
        flow = InstalledAppFlow.from_client_secrets_file(str(cfg.client_secret), SCOPES)
        creds = flow.run_local_server(port=0)
    _write_private(cfg.token, creds.to_json())
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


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
    if video.status == "uploading":
        # The last run stopped partway. Look for the video before sending it again.
        found = _find_recent(yt, uploads_playlist, video.title)
        if found:
            video.video_id, video.status = found, "uploaded"
            store.put(video)
            print(f"  already on YouTube from an earlier run: {video.url}")
            return
        video.publish_at = ""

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


def _find_recent(yt, playlist: str, title: str) -> str:
    items = yt.playlistItems().list(part="snippet", playlistId=playlist, maxResults=50).execute().get("items", [])
    return next((i["snippet"]["resourceId"]["videoId"] for i in items if i["snippet"]["title"] == title), "")


def explain(e) -> str:
    """Turn a YouTube error into something to act on."""
    try:
        error = json.loads(e.content)["error"]
        reason, message = error["errors"][0]["reason"], error["message"]
    except (ValueError, KeyError, IndexError, TypeError):
        reason, message = "", str(e)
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
