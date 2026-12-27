"""Thumbnails: a picture, two or three huge words, and the ghost."""

import io
from pathlib import Path

from PIL import Image, ImageDraw

from . import draw
from .draw import ACCENT, INK, WHITE
from .render import backdrop


def make(out: Path, *, big: str, small: str, media) -> None:
    """For full videos, on a dimmed screenshot."""
    w, h = size = (1280, 720)
    img = backdrop(media, size, 0.6).convert("RGB")
    m = round(w * 0.06)
    g = draw.ghost(round(h * 0.66))
    _words(img, big, small, m, w - 3 * m - g.width, range(330, 89, -10), range(110, 49, -4))
    img.paste(g, (w - m - g.width, (h - g.height) // 2), g)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=90)


def film(out: Path, picture: bytes, *, big: str, small: str) -> None:
    """For full videos with a script: words beside a wordless picture from the cartoon."""
    with Image.open(io.BytesIO(picture)) as im:
        img = im.convert("RGB").resize((1280, 720))
    _words(img, big, small, 50, 540, range(230, 119, -10), range(64, 39, -4), top=70)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=90)


def short(picture: Path, *, big: str, small: str) -> None:
    """For Shorts: writes over a wordless picture from the cartoon, in place."""
    with Image.open(picture) as im:
        img = im.convert("RGB")
    _words(img, big, small, 70, img.width - 140, range(330, 119, -10), range(100, 49, -4), top=150)
    img.save(picture, quality=90)


def _words(img: Image.Image, big: str, small: str, x: int, room: int, big_sizes: range, small_sizes: range, top: int | None = None) -> None:
    d = ImageDraw.Draw(img)
    font, lines, step = draw.fit(big.upper(), draw.display, big_sizes, room, 2)
    sfont, slines, sstep = draw.fit(small.upper(), draw.display, small_sizes, room, 2)
    y = top if top is not None else (img.height - step * len(lines) - sstep * len(slines) - 20) / 2
    edge = 10 if top is not None else 0  # only needed on a busy picture
    for line in slines:
        d.text((x, y), line, font=sfont, fill=WHITE, stroke_width=edge, stroke_fill=INK)
        y += sstep
    y += 20
    for line in lines:
        d.text((x, y), line, font=font, fill=ACCENT, stroke_width=edge, stroke_fill=INK)
        y += step


def pick_media(seasons) -> object:
    """The most important screenshot in these seasons."""
    events = [e for s in seasons for e in s.events if e.media and not e.media.is_clip]
    return max(events, key=lambda e: e.importance).media if events else None
