"""Picks publish times."""

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .config import GhostError

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
LEAD = timedelta(minutes=30)  # leave YouTube time to process the video first


def parse_slot(text: str) -> tuple[int | None, time]:
    """"12:00" -> every day; "Sat 11:00" -> Saturdays."""
    day, _, clock = text.strip().rpartition(" ")
    try:
        at = datetime.strptime(clock, "%H:%M").time()
        return (DAYS.index(day.strip().lower()[:3]) if day else None), at
    except ValueError:
        raise GhostError(f'Schedule time "{text}" should look like "12:00" or "Sat 11:00".') from None


def next_free(slots: list[str], tz: str, taken: set[datetime], now: datetime) -> datetime:
    """The first slot after now that nothing else is using, in UTC."""
    if not slots:
        raise GhostError("No publish times are set in ghost.toml.")
    try:
        zone = ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError):
        raise GhostError(f'Unknown timezone "{tz}". Use a name like "America/New_York".') from None
    parsed = [parse_slot(s) for s in slots]
    today = now.astimezone(zone).date()
    for offset in range(3650):
        day = today + timedelta(days=offset)
        for at in sorted(at for weekday, at in parsed if weekday in (None, day.weekday())):
            when = datetime.combine(day, at, zone).astimezone(timezone.utc)
            if when >= now + LEAD and when not in taken:
                return when
    raise GhostError("Every publish time for the next ten years is taken.")
