"""Narration. Kokoro, a small open speech model, runs on this computer: no account or fees."""

import hashlib
import os
import re
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .config import Config, GhostError

RATE = 24000  # what Kokoro produces
SPEED = 1.05
SOURCE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = {  # name -> sha256
    "kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}


@dataclass
class Speech:
    path: Path
    seconds: float


class Narrator:
    """Turns text into sound files, and keeps them so a remake is quick."""

    def __init__(self, cfg: Config):
        self.voice = cfg.voice
        self.model_folder = cfg.root / "voice"
        self.cache = cfg.library / "voice"
        self._model = None

    def say(self, text: str, words: dict[str, str] | None = None, speed: float = SPEED) -> Speech:
        text = speakable(text, words)
        name = hashlib.sha256(f"{self.voice}|{speed}|{text}".encode()).hexdigest()[:24]
        path = self.cache / f"{name}.wav"
        if not path.is_file():
            sound = self._speak(text, speed)
            path.parent.mkdir(parents=True, exist_ok=True)
            part = path.with_suffix(".part")
            write_wav(part, sound)
            os.replace(part, path)
        with wave.open(str(path)) as f:
            return Speech(path, f.getnframes() / f.getframerate())

    def _speak(self, text: str, speed: float) -> np.ndarray:
        if self._model is None:
            for name, digest in FILES.items():
                _download(self.model_folder / name, digest)
            from kokoro_onnx import Kokoro  # slow to import, so only when needed

            self._model = Kokoro(*(str(self.model_folder / name) for name in FILES))
        voices = [v for v in self._model.get_voices() if v[0] in "ab"]  # a: American, b: British
        if self.voice not in voices:
            raise GhostError(f'No voice called "{self.voice}". Choose one of: {", ".join(voices)}.')
        sound, _ = self._model.create(text, voice=self.voice, speed=speed, lang="en-gb" if self.voice[0] == "b" else "en-us")
        return sound


def write_wav(path: Path, sound: np.ndarray) -> None:
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as f:
        return np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32767


def _download(path: Path, digest: str) -> None:
    if path.is_file():
        return
    import requests

    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    print(f"Downloading the voice (one time): {path.name} ...", flush=True)
    seen = hashlib.sha256()
    try:
        with requests.get(SOURCE + path.name, stream=True, timeout=60) as r, part.open("wb") as f:
            r.raise_for_status()
            for block in r.iter_content(1 << 20):
                seen.update(block)
                f.write(block)
    except requests.RequestException as e:
        part.unlink(missing_ok=True)
        raise GhostError(f"Could not download the voice: {e}") from None
    if seen.hexdigest() != digest:
        part.unlink()
        raise GhostError(f"The downloaded {path.name} is not the expected file. Try again.")
    os.replace(part, path)


UNITS = {"k": " thousand", "m": " million", "b": " billion", "": ""}
RECORD_BEFORE = r"\b(?:went|go|goes|going|is|are|was|were|at|finish|finished|start|started)\s+"
RECORD_AFTER = r"\s+(?:record|season|start|finish|year|team)\b"


def speakable(text: str, words: dict[str, str] | None = None) -> str:
    """Spell out what a voice would stumble on: $790k, 12-5, 31-26, QB."""

    def money(m: re.Match) -> str:
        article, amount, unit = m.groups()
        one = article or (amount == "1" and not unit)
        return f"{article or ''}{amount}{UNITS[(unit or '').lower()]} dollar{'' if one else 's'}"

    text = re.sub(r"(\ban?\s+)?\$(\d[\d,]*(?:\.\d+)?)([kKmMbB]\b)?", money, text)
    pair = r"(?<![\d.-])(\d{1,3})[-–](\d{1,3})(?![\d-])"
    text = re.sub(r"(?<![\d-])(\d{1,2})[-–](\d{1,2})[-–](\d{1,2})(?![\d-])", r"\1, \2 and \3", text)
    text = re.sub(f"({RECORD_BEFORE}){pair}", r"\1\2 and \3", text, flags=re.I)
    text = re.sub(f"{pair}(?={RECORD_AFTER})", r"\1 and \2", text, flags=re.I)
    text = re.sub(pair, r"\1 to \2", text)
    text = re.sub(r"#(?=\d)", "number ", text)
    text = re.sub(r"\bvs\b\.?", "versus", text)
    for short, full in (words or {}).items():
        text = re.sub(rf"\b{re.escape(short)}\b", full, text)
    return " ".join(text.split())
