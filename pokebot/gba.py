"""Talks to bridge.lua inside mGBA."""

import socket
from pathlib import Path

PORT = 8765
KEYS = {"a": 1, "b": 2, "select": 4, "start": 8, "right": 16, "left": 32, "up": 64, "down": 128, "r": 256, "l": 512}


class BridgeError(Exception):
    pass


class GBA:
    def __init__(self, port: int = PORT, timeout: float = 30):
        try:
            self.sock = socket.create_connection(("127.0.0.1", port), timeout)
        except OSError:
            raise BridgeError("mGBA isn't answering. Open the game in mGBA and load pokebot/bridge.lua from Tools > Scripting.") from None
        self.replies = self.sock.makefile("r", encoding="utf-8", newline="\n")

    def ask(self, line: str) -> str:
        try:
            self.sock.sendall(line.encode() + b"\n")
            reply = self.replies.readline()
        except OSError as e:
            raise BridgeError(f"Lost mGBA ({e}). Is the game paused or closed?") from None
        if not reply:
            raise BridgeError("mGBA closed the connection. Was the script stopped, or another player started?")
        if not reply.startswith("ok"):
            raise BridgeError(f"mGBA said: {reply.strip()}")
        return reply[3:].rstrip("\n")

    def info(self) -> tuple[str, str]:
        code, title, _ = self.ask("info").split("|")
        return code, title

    def read(self, *spans: str) -> list[bytes]:
        """Each span is "address:length" in hex:decimal, or "*pointer+offset:length". All are read in the same instant."""
        out = [bytes.fromhex(x) for x in self.ask("read " + ",".join(spans)).split(",")]
        if len(out) != len(spans):
            raise BridgeError("mGBA sent back the wrong amount of memory")
        return out

    def find(self, data: bytes, start: int = 0x8000000, length: int = 0x1000000) -> list[int]:
        """Where these bytes appear in the cartridge. Goes 4 MB at a time, because mGBA 0.10 hangs after a 16 MB search."""
        out, step = [], 0x400000
        for at in range(start, start + length, step):
            size = min(step + len(data) - 1, start + length - at)
            out += [int(x, 16) for x in self.ask(f"find {at:x} {size:x} {data.hex()}").split(",") if x]
        return out

    def press(self, button: str, hold: int = 8, gap: int = 16) -> None:
        self.ask(f"press {KEYS[button]} {hold} {gap}")

    def wait(self, frames: int) -> None:
        self.ask(f"wait {frames}")

    def shot(self, path: Path) -> None:
        self.ask(f"shot {path}")

    def save(self, path: Path) -> None:
        self.ask(f"save {path}")

    def load(self, path: Path) -> None:
        self.ask(f"load {path}")
