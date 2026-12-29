"""Writes milestones for the video pipeline, in the format described in docs/REPORT_FORMAT.md."""

import json
import re
from datetime import date
from pathlib import Path

from PIL import Image

from .referee import Referee

GAME, SERIES, TITLE = "pokemon_leafgreen", "leafgreen-nuzlocke", "AI Plays a Hardcore Nuzlocke"
SCALE = 8  # 240x160 becomes 1920x1280


def prepare(referee: Referee, milestone: str) -> dict:
    """Everything since the last report, with the facts as they are now."""
    run = referee.run
    events, run.events = run.events, []
    main = max(events, key=lambda e: e["importance"])
    losses = [e["data"]["pokemon"] for e in events if e["type"] == "loss"]
    text, big = {
        "gym": lambda: (f"beat {main['data'].get('leader')} for badge {run.badges.bit_count()}", f"BADGE {run.badges.bit_count()}"),
        "loss": lambda: (f"lost {' and '.join(p['nickname'] for p in losses)}", "R.I.P."),
        "elite_four": lambda: ("beat the Elite Four", "ELITE FOUR"),
        "champion": lambda: ("beat the champion", "CHAMPION"),
        "wiped_out": lambda: ("the run is over", "GAME OVER"),
        "other": lambda: ("chose a first partner", "DAY 1"),
    }[milestone]()
    team = [referee.pokemon(k) for k, m in run.roster.items() if m["status"] == "alive"]
    return {
        "result": {"milestone": milestone, "text": text, "big": big, "badges": run.badges.bit_count(), "alive": len(run.alive()), "lost": len(run.lost()), "team": team},
        "final": bool(run.over),
        "events": events,
    }


def write(folder: Path, pending: dict, shots: Path, summary: str = "", lesson: str = "", sample: bool = False) -> Path:
    """season.json goes last, so a report is never picked up half-written."""
    root = folder / SERIES
    taken = [int(m[1]) for p in root.glob("season-*") if (m := re.fullmatch(r"season-(\d+)", p.name)) and (p / "season.json").exists()]
    number = max(taken, default=0) + 1
    out = root / f"season-{number:02d}"
    out.mkdir(parents=True, exist_ok=True)
    events = []
    for i, e in enumerate(pending["events"], 1):
        e = {k: v for k, v in e.items() if v not in ("", None)}
        shot = e.pop("shot", None)
        if shot and (shots / shot).is_file():
            with Image.open(shots / shot) as im:
                im.convert("RGB").resize((im.width * SCALE, im.height * SCALE), Image.Resampling.NEAREST).save(out / f"{i:02d}-{e['type']}.png")
            e["media"] = {"file": f"{i:02d}-{e['type']}.png"}
        events.append(e)
    if lesson:
        events.append({"type": "lesson", "headline": "What the AI learned", "why": lesson, "importance": 5})
    report = {
        "format": 1,
        "game": GAME,
        "series": {"id": SERIES, "title": TITLE, "final": pending["final"]},
        "season": {"number": number, "label": date.today().isoformat()},
        "team": "Ghost Controller",
        "result": pending["result"],
        **({"summary": summary} if summary else {}),
        **({"sample": True} if sample else {}),
        "events": events,
    }
    tmp = out / "season.tmp"
    tmp.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(out / "season.json")
    return out / "season.json"
