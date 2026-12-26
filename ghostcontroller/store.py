"""Remembers which videos exist and which are on YouTube (library/videos.json)."""

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from .config import GhostError


@dataclass
class Video:
    key: str
    kind: str  # "short" or "long"
    title: str
    description: str
    tags: list[str]
    file: str  # relative to the library folder
    thumbnail: str
    fingerprint: str
    sample: bool = False
    status: str = "ready"  # ready -> uploading -> uploaded
    video_id: str = ""
    publish_at: str = ""  # UTC, ISO 8601; empty when not scheduled
    thumbnail_set: bool = False

    @property
    def url(self) -> str:
        return f"https://youtu.be/{self.video_id}" if self.video_id else ""


class Store:
    def __init__(self, library: Path):
        self.library = library
        self.path = library / "videos.json"
        self.videos: dict[str, Video] = {}
        if self.path.exists():
            try:
                self.videos = {v["key"]: Video(**v) for v in json.loads(self.path.read_text(encoding="utf-8"))}
            except (ValueError, TypeError, KeyError) as e:
                # Starting over silently could upload everything twice.
                raise GhostError(f"{self.path} is damaged ({e}). Restore it from a backup before uploading.") from None

    def put(self, video: Video) -> None:
        self.videos[video.key] = video
        self.library.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps([asdict(v) for v in self.videos.values()], indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def taken(self, kind: str) -> set[datetime]:
        return {datetime.fromisoformat(v.publish_at) for v in self.videos.values() if v.kind == kind and v.publish_at}
