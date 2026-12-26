"""Fonts, colours, text layout and the ghost."""

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = Path(__file__).parent / "assets" / "fonts"

INK = (16, 18, 24)
PANEL = (28, 31, 40)
LINE = (62, 67, 82)
WHITE = (244, 243, 238)
MUTED = (164, 168, 180)
ACCENT = (125, 240, 190)


@lru_cache(maxsize=64)
def display(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / "Anton-Regular.ttf"), size)


@lru_cache(maxsize=64)
def body(size: int, weight: int = 500) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONTS / "Inter.ttf"), size)
    font.set_variation_by_axes([min(32, max(14, size)), weight])
    return font


@lru_cache(maxsize=4096)
def _has_glyph(font, ch: str) -> bool:
    # A character the font lacks draws as its "missing" box.
    return ch.isspace() or bytes(font.getmask(ch)) != bytes(font.getmask("\U0010fffe"))


def clean(text: str, font) -> str:
    """Drop characters (such as emoji) the font can't draw."""
    return " ".join("".join(c for c in text if _has_glyph(font, c)).split())


def wrap(text: str, font, width: int) -> list[str]:
    lines: list[str] = []
    for word in clean(text, font).split():
        while font.getlength(word) > width:  # one very long word
            cut = next(i for i in range(len(word), 0, -1) if font.getlength(word[:i]) <= width or i == 1)
            lines.append(word[:cut])
            word = word[cut:]
        if lines and font.getlength(f"{lines[-1]} {word}") <= width:
            lines[-1] += f" {word}"
        elif word:
            lines.append(word)
    return lines


def fit(text: str, make_font, sizes: range, width: int, max_lines: int, max_height: int | None = None):
    """Largest size at which the text fits. Returns (font, lines, line height)."""
    for size in sizes:
        font = make_font(size)
        lines = wrap(text, font, width)
        step = round(size * (1.16 if make_font is display else 1.32))
        whole = all(font.getlength(word) <= width for word in clean(text, font).split())
        if whole and len(lines) <= max_lines and (max_height is None or len(lines) * step <= max_height):
            return font, lines, step
    # Still too long at the smallest size: cut it and show that it was cut.
    keep = max_lines if max_height is None else max(1, min(max_lines, max_height // step))
    if len(lines) > keep:
        lines = lines[:keep]
        while lines[-1] and font.getlength(lines[-1] + "…") > width:
            lines[-1] = lines[-1][:-1]
        lines[-1] = lines[-1].rstrip(" ,.;:") + "…"
    return font, lines, step


def tag(d: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, size: int) -> int:
    """A filled label. Returns its height."""
    font = body(size, 800)
    text = clean(text, font)
    pad = round(size * 0.55)
    h = round(size * 1.8)
    x, y = xy
    d.rounded_rectangle((x, y, x + font.getlength(text) + 2 * pad, y + h), radius=round(size * 0.35), fill=ACCENT)
    d.text((x + pad, y + h / 2), text, font=font, fill=INK, anchor="lm")
    return h


@lru_cache(maxsize=16)
def ghost(height: int) -> Image.Image:
    """The mascot: a ghost whose eyes are a D-pad and a face button."""
    s = 4  # drawn large, then shrunk for smooth edges
    h, w = height * s, round(height * 0.86) * s
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    foot = h * 0.86
    d.ellipse((0, 0, w - 1, w - 1), fill=WHITE)
    d.rectangle((0, w / 2, w - 1, foot), fill=WHITE)
    n = 3
    for i in range(n):  # scalloped hem
        r = w / n / 2
        cx = r + i * 2 * r
        d.ellipse((cx - r, foot - r, cx + r, foot + min(r, h - foot)), fill=WHITE)
    cy, u = w * 0.47, w * 0.085
    lx, rx = w * 0.31, w * 0.69
    d.rounded_rectangle((lx - 1.7 * u, cy - 0.62 * u, lx + 1.7 * u, cy + 0.62 * u), u * 0.25, fill=INK)
    d.rounded_rectangle((lx - 0.62 * u, cy - 1.7 * u, lx + 0.62 * u, cy + 1.7 * u), u * 0.25, fill=INK)
    d.ellipse((rx - 1.45 * u, cy - 1.45 * u, rx + 1.45 * u, cy + 1.45 * u), fill=INK)
    d.ellipse((rx - 0.62 * u, cy - 0.62 * u, rx + 0.62 * u, cy + 0.62 * u), fill=ACCENT)
    return img.resize((w // s, h // s), Image.LANCZOS)
