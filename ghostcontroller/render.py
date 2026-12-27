"""Draws full videos and encodes them with ffmpeg. Shorts are drawn by cartoon.py.

Each scene becomes its own short file, several at a time, and the files are then joined.
Text is drawn with Pillow because many ffmpeg builds come without text support.
"""

import multiprocessing
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import draw
from .config import GhostError
from .draw import ACCENT, INK, LINE, MUTED, PANEL, WHITE
from .games import Beat
from .voice import RATE, Speech, read_wav, write_wav

FPS = 30
H264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-video_track_timescale", "30000"]
H264 += ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
CLIP_MAX = 15.0
POP_IN, POP_SIZE = 0.5, 380  # when the reacting ghost appears, and how big
LEAD, TAIL = 0.3, 0.6  # quiet before and after the voice in each scene


@dataclass
class Layout:
    size: tuple[int, int]
    media: tuple[int, int, int, int]  # x, y, w, h
    text: tuple[int, int, int, int]  # x, y, w, h: where the tag, headline and reason go
    headline: range  # font sizes to try, largest first
    tag: int


# The full video leaves the reasons to the voice. Its bar is on top because subtitles cover the bottom.
WIDE = Layout((1920, 1080), (0, 240, 1920, 840), (48, 0, 1824, 240), range(76, 35, -4), 24)


@dataclass
class Scene:
    beat: Beat
    footer: str = ""  # small text, such as the season
    style: str = "beat"  # "beat" or "title"
    speech: Speech | None = None
    ghost: Path | None = None  # folder of pictures of the coach reacting
    cartoon: dict | None = None  # drawn when the report has no picture; see cartoon.clip_spec

    def seconds(self) -> float:
        need = 2.4 if self.style == "title" else 3.4
        if self.speech:
            need = max(need, LEAD + self.speech.seconds + TAIL)
        if self.style == "beat" and self.beat.media and self.beat.media.is_clip:
            need = max(need, min(CLIP_MAX, probe_seconds(self.beat.media.path)))
        return need


def need_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise GhostError(f"{tool} is not installed. On a Mac: brew install ffmpeg")


def probe_seconds(path: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
    )
    try:
        return float(r.stdout.strip())
    except ValueError:
        raise GhostError(f"Could not read the clip {path}: {r.stderr.strip() or 'unknown length'}") from None


def render(scenes: list[Scene], layout: Layout, out: Path, music: Path | None = None) -> list[float]:
    """Write the video. Returns the start time of each scene."""
    need_ffmpeg()
    out.parent.mkdir(parents=True, exist_ok=True)
    counts = [round(s.seconds() * FPS) for s in scenes]
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".render-") as tmp:
        parts = [Path(tmp) / f"{i:04d}.mp4" for i in range(len(scenes))]
        workers = max(1, min(len(scenes), (os.cpu_count() or 2) - 1))
        with ProcessPoolExecutor(workers, multiprocessing.get_context("spawn")) as pool:
            list(pool.map(_encode, scenes, [layout] * len(scenes), counts, parts))
        join(parts, sum(counts) / FPS, _narration(scenes, counts), music, out)
    starts, t = [], 0
    for c in counts:
        starts.append(t / FPS)
        t += c
    return starts


def join(parts: list[Path], total: float, sound: np.ndarray, music: Path | None, out: Path) -> None:
    """Put the pieces and the sound together. The pieces must share a temporary folder."""
    tmp = parts[0].parent
    listing = tmp / "list.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in parts))
    track = tmp / "voice.wav"
    write_wav(track, sound)
    audio = ["-i", str(track)]
    # -14 LUFS is about how loud YouTube plays things.
    mix = "[1:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo"
    if music:
        audio += ["-stream_loop", "-1", "-i", str(music)]
        mix += (
            "[v];[2:a]loudnorm=I=-34,aresample=48000,aformat=channel_layouts=stereo,"
            f"afade=t=in:d=0.5,afade=t=out:st={max(0, total - 1.5):.2f}:d=1.5[m];[v][m]amix=2:duration=first:normalize=0"
        )
    done = tmp / "done.mp4"
    _ffmpeg(
        ["-f", "concat", "-i", str(listing), *audio, "-filter_complex", mix + "[a]", "-map", "0:v", "-map", "[a]", "-c:v", "copy"]
        + ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{total:.3f}", "-movflags", "+faststart", str(done)]
    )
    os.replace(done, out)


def _narration(scenes: list[Scene], counts: list[int]) -> np.ndarray:
    """One track with each scene's speech at the right time."""
    track = np.zeros(round(sum(counts) / FPS * RATE), np.float32)
    frame = 0
    for scene, count in zip(scenes, counts, strict=True):
        if scene.speech:
            at = round((frame / FPS + LEAD) * RATE)
            sound = read_wav(scene.speech.path)[: len(track) - at]
            track[at : at + len(sound)] = sound
        frame += count
    return track


def _ffmpeg(args: list[str]) -> None:
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", *args], capture_output=True, text=True)
    if r.returncode:
        raise GhostError(f"ffmpeg failed: {r.stderr.strip()[-800:]}")


def _encode(scene: Scene, layout: Layout, count: int, out: Path) -> None:
    w, h = layout.size
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS)]
    cmd += ["-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"]
    pipe_to_ffmpeg([*cmd, *H264, str(out)], (frame.tobytes() for frame in frames(scene, layout, count)))


def pipe_to_ffmpeg(cmd: list[str], chunks) -> None:
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=err)
        try:
            for chunk in chunks:
                p.stdin.write(chunk)
            p.stdin.close()
        except BrokenPipeError:
            pass  # ffmpeg stopped early; its message is raised below
        except BaseException:
            p.kill()
            raise
        finally:
            p.wait()
        if p.returncode:
            err.seek(0)
            raise GhostError(f"ffmpeg failed: {err.read().decode(errors='replace').strip()[-800:]}")


def frames(scene: Scene, layout: Layout, count: int):
    """Yield every frame of a scene."""
    if scene.style == "title":
        still = _title(scene, layout)
        for _ in range(count):
            yield still
        return

    base = Image.new("RGB", layout.size, INK)
    _bar(base, scene, layout)
    x, y, w, h = layout.media
    reaction = _reaction(scene.ghost, count)
    current, dirty = None, False
    for i, shot in enumerate(_media(scene.beat, layout, count)):
        current = shot or current
        pose = reaction.get(i)
        if shot is not None or pose or dirty:
            base.paste(current, (x, y))
        dirty = pose is not None
        if pose:
            picture, risen = pose
            base.paste(picture, (x + w - picture.width - 30, y + h - round(picture.height * 0.93 * risen)), picture)
        yield base


def _reaction(folder: Path | None, count: int) -> dict[int, tuple[Image.Image, float]]:
    """Which picture of the coach to show on which frame, and how far it has popped up."""
    if folder is None:
        return {}
    pictures = [Image.open(p).convert("RGBA") for p in sorted(folder.glob("*.png"))]
    first = round(POP_IN * FPS)
    length = min(2 * len(pictures), count - first)  # the pictures run at half the frame rate
    out = {}
    for i in range(max(0, length)):
        edge = min(i, length - 1 - i) / 8
        out[first + i] = (pictures[i // 2], 1 - (1 - min(1.0, edge)) ** 3)
    return out


def _bar(img: Image.Image, scene: Scene, layout: Layout) -> None:
    """The strip above the picture in full videos: what happened and the options."""
    d = ImageDraw.Draw(img)
    beat = scene.beat
    x, y, w, h = layout.text
    right = x + w
    g = draw.ghost(140)
    img.paste(g, (x, y + (h - g.height) // 2), g)
    x += g.width + 40
    y += 34
    options = beat.options[:4] if _uses_media(beat) else []
    split = x + 640 if options else right
    top = y + draw.tag(d, (x, y), beat.tag, layout.tag) + 18
    space = layout.text[1] + h - 24 - top
    font, lines, step = draw.fit(beat.headline.upper(), draw.display, layout.headline, split - x, 2, space)
    ty = top + (space - step * len(lines)) / 2
    for line in lines:
        d.text((x, ty), line, font=font, fill=WHITE)
        ty += step
    d.text((right, y + 20), scene.footer, font=draw.body(22, 600), fill=MUTED, anchor="rm")
    if options:
        left = split + 40
        d.text((left, y + 20), "Options it weighed", font=draw.body(22, 600), fill=MUTED, anchor="lm")
        gap = 14
        col = (right - left + gap) / len(options)
        for i, option in enumerate(options):
            _option_rows(d, [option], (left + i * col, top, col - gap, space / 0.86), 25, 3)


def _option_rows(d: ImageDraw.ImageDraw, options: list[tuple[str, bool]], box, size: int, most: int = 2) -> None:
    x, y, w, h = box
    row = h / len(options)
    gap = row * 0.14
    for i, (label, chosen) in enumerate(options):
        top = y + i * row
        fill, ink = (ACCENT, INK) if chosen else (LINE, WHITE)
        d.rounded_rectangle((x, top, x + w, top + row - gap), radius=size // 2, fill=fill)
        pad = round(size * 0.7)
        font, lines, step = draw.fit(
            label, lambda s: draw.body(s, 700 if chosen else 500), range(size, size // 2, -2), w - 2 * pad, most, int(row - gap)
        )
        ty = top + (row - gap - step * len(lines)) / 2
        for line in lines:
            d.text((x + pad, ty), line, font=font, fill=ink)
            ty += step


def _uses_media(beat: Beat) -> bool:
    return beat.media is not None or beat.card is not None


def _media(beat: Beat, layout: Layout, count: int):
    """Yield the picture area for each frame, or None when it has not changed."""
    _, _, w, h = layout.media
    if beat.media and beat.media.is_clip:
        yield from _clip(beat.media.path, w, h, count)
        return
    if not beat.media:
        yield _card(beat, w, h)
        for _ in range(count - 1):
            yield None
        return

    src = load_image(beat.media.path)
    sw, sh = src.size
    focus = beat.media.focus
    # Largest area of the screenshot with the right shape, then zoomed in.
    cw = min(sw, sh * w / h)
    ch = cw * h / w
    if focus:
        fx, fy, fw, fh = focus[0] * sw, focus[1] * sh, focus[2] * sw, focus[3] * sh
        cx, cy = fx + fw / 2, fy + fh / 2
        pad = 0.004 * sw
        ImageDraw.Draw(src).rounded_rectangle(
            (fx - pad, fy - pad, fx + fw + pad, fy + fh + pad), radius=pad * 2, outline=ACCENT, width=max(3, round(sw / 420))
        )
    else:
        cx, cy = sw / 2, sh / 2
    for i in range(count):
        z = 1 + 0.10 * (i / max(1, count - 1))  # slow push in
        bw, bh = cw / z, ch / z
        left = min(max(0, cx - bw / 2), sw - bw)
        top = min(max(0, cy - bh / 2), sh - bh)
        yield src.resize((w, h), Image.BICUBIC, box=(left, top, left + bw, top + bh))


def load_image(path: Path) -> Image.Image:
    try:
        with Image.open(path) as im:
            return im.convert("RGB")
    except OSError as e:
        raise GhostError(f"Could not open the image {path}: {e}") from None


def _clip(path: Path, w: int, h: int, count: int):
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-t", str(count / FPS), "-an"]
    cmd += ["-vf", f"fps={FPS},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"]
    cmd += ["-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    size, got = w * h * 3, 0
    try:
        for _ in range(count):
            data = p.stdout.read(size)
            if len(data) == size:
                got += 1
                yield Image.frombytes("RGB", (w, h), data)
            elif got:
                yield None  # clip is over: hold the last frame
            else:
                raise GhostError(f"Could not read any video from {path}")
    finally:
        p.stdout.close()
        p.kill()
        p.wait()


def _card(beat: Beat, w: int, h: int) -> Image.Image:
    """The picture area when the report has no screenshot."""
    img = Image.new("RGB", (w, h), PANEL)
    d = ImageDraw.Draw(img)
    m = round(w * 0.07)
    kind, rows = beat.card or (None, [])
    if kind == "score":
        best = max(points for _, points in rows)
        tie = rows[0][1] == rows[1][1]
        for i, (name, points) in enumerate(rows):
            cy = h * (0.3 + 0.4 * i)
            won = points == best and not tie
            size = round(h * 0.26)
            num = draw.display(size)
            room = int(w - 2 * m - num.getlength(str(points)) - m)
            font, lines, step = draw.fit(name, draw.display, range(round(h * 0.13), 27, -4), room, 2)
            for j, line in enumerate(lines):
                d.text((m, cy + (j - (len(lines) - 1) / 2) * step), line, font=font, fill=WHITE if won else MUTED, anchor="lm")
            d.text((w - m, cy), str(points), font=num, fill=ACCENT if won else MUTED, anchor="rm")
        d.line((m, h / 2, w - m, h / 2), fill=LINE, width=3)
    elif kind == "stats":
        row = (h - 2 * m) / len(rows)
        for i, (label, value) in enumerate(rows):
            top = m + i * row
            d.text((m, top + row * 0.18), label, font=draw.body(round(h * 0.045), 600), fill=MUTED)
            font, lines, _ = draw.fit(value, draw.display, range(round(h * 0.18), 39, -4), w - 2 * m, 1)
            d.text((m, top + row * 0.62), lines[0] if lines else "", font=font, fill=ACCENT if i == 0 else WHITE, anchor="lm")
            if i:
                d.line((m, top, w - m, top), fill=LINE, width=3)
    elif beat.options:
        rows = beat.options[:4]
        size = round(min(w, h) * 0.055)
        d.text((m, m), "Options it weighed", font=draw.body(round(size * 0.8), 600), fill=MUTED)
        top = m + round(size * 1.6)
        row = min((h - top - m) / len(rows), h * 0.24)
        _option_rows(d, rows, (m, top, w - 2 * m, row * len(rows)), size)
    else:
        g = draw.ghost(round(h * 0.42))
        img.paste(g, ((w - g.width) // 2, (h - g.height) // 2), g)
    return img


def backdrop(media, size: tuple[int, int], dim: float = 0.72) -> Image.Image:
    """A dark, softened screenshot to put big text on."""
    base = Image.new("RGB", size, INK)
    if media is None or media.is_clip:
        return base
    src = load_image(media.path)
    scale = max(size[0] / src.width, size[1] / src.height)
    src = src.resize((round(src.width * scale) + 1, round(src.height * scale) + 1), Image.BICUBIC)
    left, top = (src.width - size[0]) // 2, (src.height - size[1]) // 2
    src = src.crop((left, top, left + size[0], top + size[1])).filter(ImageFilter.GaussianBlur(size[0] / 220))
    return Image.blend(src, base, dim)


def _title(scene: Scene, layout: Layout) -> Image.Image:
    img = backdrop(scene.beat.media, layout.size, 0.8)
    d = ImageDraw.Draw(img)
    w, h = layout.size
    m = 140
    room = w - 2 * m - 420
    font, lines, step = draw.fit(scene.beat.headline.upper(), draw.display, range(150, 67, -6), room, 5)
    why_font, why_lines, why_step = draw.fit(scene.beat.why, draw.body, range(50, 29, -2), room, 4)
    size = 34
    block = round(size * 1.8) + 40 + step * len(lines) + 30 + why_step * len(why_lines)
    y = h * 0.5 - block / 2
    y += draw.tag(d, (m, round(y)), scene.beat.tag, size) + 40
    for line in lines:
        d.text((m, y), line, font=font, fill=WHITE)
        y += step
    y += 30
    for line in why_lines:
        d.text((m, y), line, font=why_font, fill=WHITE)
        y += why_step
    g = draw.ghost(380)
    img.paste(g, (w - m - g.width, (h - g.height) // 2), g)
    return img
