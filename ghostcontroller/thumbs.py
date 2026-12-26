"""Thumbnails: a dimmed screenshot, two or three huge words, and the ghost."""

from pathlib import Path

from PIL import ImageDraw

from . import draw
from .draw import ACCENT, WHITE
from .render import backdrop


def make(out: Path, *, big: str, small: str, media, tall: bool) -> None:
    size = (1080, 1920) if tall else (1280, 720)
    img = backdrop(media, size, 0.6).convert("RGB")
    d = ImageDraw.Draw(img)
    w, h = size
    m = round(w * 0.06)
    g = draw.ghost(round(h * 0.3) if tall else round(h * 0.66))
    room = w - 2 * m if tall else w - 3 * m - g.width
    sizes = range(420, 119, -10) if tall else range(330, 89, -10)
    font, lines, step = draw.fit(big.upper(), draw.display, sizes, room, 2)
    sfont, slines, sstep = draw.fit(small.upper(), draw.display, range(110, 49, -4), room, 2)
    total = step * len(lines) + sstep * len(slines) + 20
    y = h * 0.4 - total / 2 if tall else (h - total) / 2
    for line in slines:
        d.text((m, y), line, font=sfont, fill=WHITE)
        y += sstep
    y += 20
    for line in lines:
        d.text((m, y), line, font=font, fill=ACCENT)
        y += step
    img.paste(g, (m, round(h * 0.6)) if tall else (w - m - g.width, (h - g.height) // 2), g)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=90)


def pick_media(seasons) -> object:
    """The most important screenshot in these seasons."""
    events = [e for s in seasons for e in s.events if e.media and not e.media.is_clip]
    return max(events, key=lambda e: e.importance).media if events else None


