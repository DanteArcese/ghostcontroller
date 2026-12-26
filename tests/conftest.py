import json

import pytest
from PIL import Image

from ghostcontroller.config import load


@pytest.fixture
def cfg(tmp_path):
    (tmp_path / "ghost.toml").write_text(
        """
[channel]
name = "Ghost Controller"
handle = "@GhostController"
[reports]
folders = ["inbox"]
[schedule]
timezone = "America/New_York"
short_times = ["12:00"]
long_times = ["Sat 11:00"]
[video]
music = ""
short_max_seconds = 55
[upload]
category_id = "20"
made_for_kids = false
"""
    )
    (tmp_path / "inbox").mkdir()
    return load(tmp_path / "ghost.toml")


@pytest.fixture
def write_season(tmp_path):
    def write(number=1, final=False, playoffs="missed", wins=8, losses=9, events=None, **extra):
        folder = tmp_path / "inbox" / "run" / f"season-{number:02d}"
        folder.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (320, 180), "navy").save(folder / "shot.png")
        report = {
            "format": 1,
            "game": "football_gm",
            "series": {"id": "run", "final": final},
            "season": {"number": number, "label": str(2025 + number)},
            "team": "Atlanta",
            "result": {"wins": wins, "losses": losses, "playoffs": playoffs},
            "events": events
            or [{"type": "trade", "headline": "Trade", "why": "Because.", "media": {"file": "shot.png", "focus": [0, 0, 0.5, 0.5]}}],
            **extra,
        }
        path = folder / "season.json"
        path.write_text(json.dumps(report))
        return path

    return write
