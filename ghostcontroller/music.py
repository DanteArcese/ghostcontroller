"""Quiet background music for full videos. It is generated, so there are no rights to worry about."""

import numpy as np

from .voice import RATE

# Beats per minute, then four bars of notes (counted in half steps from A at 220 Hz).
MOODS = {
    "calm": (84, [(0, 4, 7, 11), (-3, 0, 4, 9), (-7, -3, 0, 5), (-5, -1, 2, 7)]),
    "drive": (112, [(-3, 0, 4, 9), (-7, -3, 0, 5), (0, 4, 7, 12), (-5, -1, 2, 7)]),
    "sad": (62, [(-3, 0, 4, 7), (-7, -3, 0, 4), (-10, -3, 2, 5), (-5, -1, 2, 5)]),
    "tense": (92, [(-12, -5, 0, 3), (-12, -5, 0, 3), (-11, -4, 1, 5), (-12, -5, 0, 3)]),
    "warm": (72, [(0, 4, 7, 12), (-5, -1, 2, 7), (-3, 0, 4, 9), (-7, -3, 0, 5)]),
}
NAMES = (*MOODS, "none")


def _tone(half_steps: float, seconds: float, soft: float) -> np.ndarray:
    """One struck note, a little like an electric piano."""
    t = np.arange(round(seconds * RATE)) / RATE
    f = 220 * 2 ** (half_steps / 12)
    wave = np.sin(2 * np.pi * f * t) + 0.35 * np.exp(-4 * t) * np.sin(4 * np.pi * f * t) + 0.1 * np.exp(-9 * t) * np.sin(8 * np.pi * f * t)
    fade = np.minimum(1, t / soft) * np.exp(-2.2 * t / seconds) * np.minimum(1, (seconds - t) / 0.08)
    return (wave * fade).astype(np.float32)


def _loop(mood: str) -> np.ndarray:
    tempo, bars = MOODS[mood]
    beat = 60 / tempo
    out = np.zeros(round(16 * beat * RATE), np.float32)

    def put(at: float, sound: np.ndarray, loud: float) -> None:
        i = round(at * RATE)
        where = (i + np.arange(len(sound))) % len(out)  # what rings past the end is heard at the start
        out[where] += sound * loud

    for b, chord in enumerate(bars):
        start = b * 4 * beat
        put(start, _tone(chord[0] - 12, 4 * beat, 0.02), 0.5)
        if mood == "tense":
            for i in range(8):
                put(start + i * beat / 2, _tone(chord[0], beat / 2, 0.01), 0.32 if i % 2 == 0 else 0.18)
            put(start, _tone(chord[3], 4 * beat, 0.6), 0.2)
            continue
        for note in chord[1:]:
            put(start, _tone(note, 4 * beat, 0.25), 0.22)
        pattern = (0, 2, 1, 3, 2, 1, 3, 2) if mood == "drive" else (0, 1, 2, 3)
        for i, n in enumerate(pattern):
            put(start + i * 4 * beat / len(pattern), _tone(chord[n] + 12, 1.6 * beat, 0.01), 0.22)
        if mood == "drive":
            for i in range(4):
                t = np.arange(round(0.14 * RATE)) / RATE
                put(start + i * beat, (np.sin(2 * np.pi * (95 - 260 * t) * t) * np.exp(-26 * t)).astype(np.float32), 0.5)
    return out / np.sqrt(np.mean(out**2))


def track(seconds: float, parts: list[tuple[float, str]], loud: float = 0.016) -> np.ndarray:
    """parts: (start, mood), each lasting until the next. Changes fade over about a second."""
    n = round(seconds * RATE)
    out = np.zeros(n, np.float32)
    fade = round(0.6 * RATE)
    for (start, mood), end in zip(parts, [p[0] for p in parts[1:]] + [seconds], strict=True):
        a, b = round(start * RATE), min(n, round(end * RATE) + fade)
        if mood == "none" or b <= a:
            continue
        loop = _loop(mood)
        piece = np.tile(loop, (b - a) // len(loop) + 1)[: b - a] * loud
        ramp = min(fade, (b - a) // 2)
        piece[:ramp] *= np.linspace(0, 1, ramp)
        piece[len(piece) - ramp :] *= np.linspace(1, 0, ramp)
        out[a:b] += piece
    return out
