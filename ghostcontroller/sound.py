"""Crowd noise and sound effects, all generated, so there are no rights to worry about."""

import numpy as np

from .voice import RATE


def _average(x: np.ndarray, width: int) -> np.ndarray:
    """The mean of the `width` values around each value. Quick even for a very long sound."""
    total = np.concatenate([[0.0], np.cumsum(x, dtype=np.float64)])
    end = np.arange(len(x)) + (width - 1) // 2 + 1
    return (total[np.minimum(end, len(x))] - total[np.maximum(end - width, 0)]) / width


def _noise(n: int, smooth: float, seed: int = 1) -> np.ndarray:
    width = max(1, round(RATE / smooth))
    return _average(np.random.default_rng(seed).normal(size=n), width).astype(np.float32)


def _decay(seconds: float, rate: float = 6) -> tuple[np.ndarray, np.ndarray]:
    t = np.arange(round(seconds * RATE)) / RATE
    return t, np.exp(-t / seconds * rate)


def _swish() -> np.ndarray:
    n = round(0.16 * RATE)
    return _noise(n, 3000) * np.sin(np.pi * np.arange(n) / n) * 0.18


def _pop() -> np.ndarray:
    t, e = _decay(0.09)
    return np.sin(2 * np.pi * (500 + 4000 * t) * t) * e * 0.22


def _thud() -> np.ndarray:
    t, e = _decay(0.3)
    return np.sin(2 * np.pi * (110 - 160 * t) * t) * e * 0.6


def _whistle() -> np.ndarray:
    t, e = _decay(0.16, 1)
    one = np.sin(2 * np.pi * 2900 * t + 6 * np.sin(2 * np.pi * 30 * t)) * e * 0.1
    return np.concatenate([one, np.zeros(round(0.06 * RATE)), one])


def _ding() -> np.ndarray:
    t, e = _decay(0.5, 5)
    return (np.sin(2 * np.pi * 1320 * t) + 0.5 * np.sin(2 * np.pi * 1980 * t)) * e * 0.12


def _tick() -> np.ndarray:
    t, e = _decay(0.05)
    return np.sin(2 * np.pi * 1900 * t) * e * 0.25


def _womp() -> np.ndarray:
    out = []
    for i, f in enumerate((311, 293, 277, 262)):
        t, e = _decay(0.3 if i < 3 else 0.8, 2)
        out.append(np.sign(np.sin(2 * np.pi * f * t)) * e * 0.05)
    return np.concatenate(out)


def _fanfare() -> np.ndarray:
    out = []
    for i, f in enumerate((392, 523, 659, 784)):
        t, e = _decay(0.12 if i < 3 else 0.6, 2.5)
        out.append((np.sin(2 * np.pi * f * t) + 0.4 * np.sign(np.sin(2 * np.pi * f * t))) * e * 0.09)
    return np.concatenate(out)


def _heartbeat() -> np.ndarray:
    out = np.zeros(round(0.5 * RATE), np.float32)
    for at, loud in ((0.0, 0.5), (0.24, 0.34)):
        t = np.arange(round(0.2 * RATE)) / RATE
        beat = np.sin(2 * np.pi * (75 * t - 60 * t**2)) * np.exp(-t * 18) * np.minimum(1, t * 200) * loud
        out[round(at * RATE) :][: len(beat)] += beat.astype(np.float32)
    return out


EFFECTS = {
    "heartbeat": _heartbeat,
    "swish": _swish,
    "pop": _pop,
    "thud": _thud,
    "whistle": _whistle,
    "ding": _ding,
    "tick": _tick,
    "womp": _womp,
    "fanfare": _fanfare,
}


def track(seconds: float, crowd: list[tuple[float, float, float]], effects: list[tuple[float, str]]) -> np.ndarray:
    """crowd: (start, length, loudness 0-1) stretches. effects: (time, name)."""
    n = round(seconds * RATE)
    level = np.zeros(n, np.float32)
    for start, length, loud in crowd:
        level[round(start * RATE) : round((start + length) * RATE)] = loud
    ramp = round(RATE / 8)
    level = _average(level, ramp)
    murmur = _noise(n, 1400)
    murmur -= _average(murmur, 120).astype(np.float32)
    out = (murmur / max(1e-6, np.abs(murmur).max()) * level).astype(np.float32)
    for at, name in effects:
        i = max(0, round(at * RATE))
        sound = EFFECTS[name]()[: max(0, n - i)]
        out[i : i + len(sound)] += sound.astype(np.float32)
    return out * 0.6
