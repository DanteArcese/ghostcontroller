"""Reads LeafGreen's memory. Nothing here is written back to the game.

RAM addresses are from the FireRed and LeafGreen disassembly (github.com/pret/pokefirered).
Names, types and trainers are looked up in the cartridge itself, so none are stored here.
"""

import struct
from dataclasses import dataclass, field

from .gba import GBA, BridgeError

SAVE1, SAVE2 = "*3005008", "*300500c"  # these two blocks move around, so always go through the pointer
PARTY, FOES = 0x2024284, 0x202402C
MAP_DATA = 0x2031DFC
FIRST_PLACE = 0x58  # Pallet Town's number in the list of place names
TYPES = "normal fighting flying poison ground rock bug ghost steel mystery fire water grass electric psychic ice dragon dark".split()

# gBattleTypeFlags
TRAINER, GHOST = 0x8, 0x8000
LESSONS = 0x200 | 0x10000  # the old man's and the TV's demonstrations
WON, LOST, RAN, CAUGHT = 1, 2, 4, 7

LEADERS = {414: "Brock", 415: "Misty", 416: "Lt. Surge", 417: "Erika", 418: "Koga", 420: "Sabrina", 419: "Blaine", 350: "Giovanni"}
BADGES = ["Brock", "Misty", "Lt. Surge", "Erika", "Koga", "Sabrina", "Blaine", "Giovanni"]  # in the order of the badge flags
ELITE = {410: "Lorelei", 411: "Bruno", 412: "Agatha", 413: "Lance"}
CHAMPION = {438, 439, 440}

_ORDERS = "GAEM GAME GEAM GEMA GMAE GMEA AGEM AGME AEGM AEMG AMGE AMEG EGAM EGMA EAGM EAMG EMGA EMAG MGAE MGEA MAGE MAEG MEGA MEAG".split()
_CHARS = {0x00: " ", 0x1B: "é", 0xAB: "!", 0xAC: "?", 0xAD: ".", 0xAE: "-", 0xB0: "…", 0xB1: "“", 0xB2: "”", 0xB3: "‘", 0xB4: "’", 0xB5: "♂", 0xB6: "♀", 0xB8: ",", 0xBA: "/", 0xF0: ":"}
_CHARS |= {0xA1 + i: str(i) for i in range(10)} | {0xBB + i: chr(65 + i) for i in range(26)} | {0xD5 + i: chr(97 + i) for i in range(26)}
_CODES = {c: n for n, c in _CHARS.items()}


def decode(data: bytes) -> str:
    return "".join(_CHARS.get(c, "?") for c in data.split(b"\xff")[0])


def encode(text: str) -> bytes:
    return bytes(_CODES[c] for c in text) + b"\xff"


def nice(name: str) -> str:
    """BULBASAUR -> Bulbasaur, MT. MOON -> Mt. Moon, FARFETCH’D -> Farfetch’d"""
    return " ".join(w[:1] + w[1:].lower() for w in name.split(" "))


@dataclass
class Mon:
    key: str  # never changes, even when it evolves
    species: int
    nickname: str
    level: int
    hp: int
    max_hp: int
    moves: list[tuple[int, int]] = field(default_factory=list)  # move, uses left
    egg: bool = False


def read_mon(raw: bytes) -> Mon | None:
    """One 100-byte party entry, or None if it's empty or half-written."""
    pid, ot = struct.unpack_from("<II", raw)
    data = struct.pack("<12I", *(x ^ pid ^ ot for x in struct.unpack_from("<12I", raw, 32)))
    checksum = struct.unpack_from("<H", raw, 28)[0]
    if sum(struct.unpack("<24H", data)) & 0xFFFF != checksum:
        return None
    part = {name: data[i * 12 : i * 12 + 12] for i, name in enumerate(_ORDERS[pid % 24])}
    species = struct.unpack_from("<H", part["G"])[0]
    if not species:
        return None
    moves = struct.unpack_from("<4H4B", part["A"])
    hp, max_hp = struct.unpack_from("<HH", raw, 86)
    return Mon(
        key=f"{pid:08x}{ot:08x}", species=species, nickname=decode(raw[8:18]), level=raw[84], hp=hp, max_hp=max_hp,
        moves=[(m, moves[4 + i]) for i, m in enumerate(moves[:4]) if m], egg=bool(struct.unpack_from("<I", part["M"], 4)[0] >> 30 & 1),
    )


@dataclass
class View:
    """Everything the player and the referee need, all from the same instant."""

    ready: bool = False  # a game has been started or continued
    party: list[Mon] = field(default_factory=list)
    place: int = 0
    map: tuple[int, int] = (0, 0)
    x: int = 0
    y: int = 0
    busy: bool = False  # a menu, a message or a cutscene has the controls
    badges: int = 0  # one bit each
    money: int = 0
    balls: int = 0
    items: dict[int, int] = field(default_factory=dict)  # item number -> how many. Medicine, berries and the like
    in_battle: bool = False
    battle_flags: int = 0
    outcome: int = 0
    trainer: int = 0
    foes: list[Mon] = field(default_factory=list)
    mine_out: str = ""  # key of our Pokémon on the field, "" when unsure
    foe_out: tuple[int, int, int] | None = None  # species, level, percent of health


class Game:
    def __init__(self, gba: GBA):
        self.gba = gba
        code, title = gba.info()
        if not code.endswith("BPGE"):
            raise BridgeError(f"The game in mGBA is {title or 'unknown'} ({code}), not the US version of Pokémon LeafGreen.")
        self._look_up()

    # --- what's on the cartridge ---

    def _only(self, what: str, found: list[int]) -> int:
        if len(found) != 1:
            raise BridgeError(f"Expected one list of {what} in the cartridge but found {len(found)}. Is this an unmodified dump?")
        return found[0]

    def _look_up(self) -> None:
        find, read = self.gba.find, lambda at, n: self.gba.read(f"{at:x}:{n}")[0]
        names = [x for x in find(encode("BULBASAUR")) if read(x + 11, 8) == encode("IVYSAUR")]
        self._species = read(self._only("Pokémon", names) - 11, 412 * 11)
        names = [x for x in find(encode("POUND")) if read(x + 13, 12) == encode("KARATE CHOP")]
        self._moves = read(self._only("moves", names) - 13, 355 * 13)
        # Bulbasaur's entry: its six stats, then grass and poison
        self._stats = read(self._only("stats", find(bytes([45, 49, 49, 45, 65, 65, 12, 3]))) - 28, 412 * 28)
        # Trainers are 40 bytes each, with the name 4 bytes in. Misty comes right after Brock.
        names = [x for x in find(encode("BROCK")) if read(x + 40, 6) == encode("MISTY")]
        self._trainers = read(self._only("trainers", names) - 4 - 414 * 40, 743 * 40)
        for number, name in (LEADERS | ELITE).items():
            if self.trainer(number).upper() != name.upper():
                raise BridgeError(f"Trainer {number} should be {name} but is {self.trainer(number)}")
        tables = []
        for text in find(encode("PALLET TOWN")):
            for at in find(struct.pack("<I", text)):
                after = struct.unpack("<I", read(at + 4, 4))[0]
                if 0x8000000 <= after < 0x9000000 and read(after, 14) == encode("VIRIDIAN CITY"):
                    tables.append(at)
        pointers = struct.unpack("<109I", read(self._only("places", tables), 109 * 4))
        self._places = [decode(read(p, 24)) if 0x8000000 <= p < 0x9000000 else "" for p in pointers]

    def species(self, n: int) -> str:
        return nice(decode(self._species[n * 11 : n * 11 + 11]))

    def type(self, n: int) -> str:
        return TYPES[self._stats[n * 28 + 6]]

    def move(self, n: int) -> str:
        return nice(decode(self._moves[n * 13 : n * 13 + 13]))

    def trainer(self, n: int) -> str:
        return nice(decode(self._trainers[n * 40 + 4 : n * 40 + 16]))

    def place(self, n: int) -> str:
        i = n - FIRST_PLACE
        return nice(self._places[i]) if 0 <= i < len(self._places) and self._places[i] else f"Place {n}"

    # --- what's happening now ---

    def view(self) -> View:
        save1, save2, main, count, party, foes, flags, outcome, trainer, mons, slots, place, locked, position, money, pockets, badges, secret = self.gba.read(
            "3005008:4", "300500c:4", "3003529:1", "2024029:1", f"{PARTY:x}:600", f"{FOES:x}:600", "2022b4c:4", "2023e8a:1", "20386ae:2",
            "2023be4:176", "2023bce:4", "2036e10:1", "3000f9c:1",
            f"{SAVE1}+0:6", f"{SAVE1}+290:4", f"{SAVE1}+310:744", f"{SAVE1}+fe4:1", f"{SAVE2}+f20:4",
        )  # fmt: skip
        if not all(0x2000000 <= struct.unpack("<I", p)[0] < 0x2040000 for p in (save1, save2)) or not count[0] <= 6:
            return View()
        v = View(ready=True)
        v.x, v.y, group, number = struct.unpack("<hhbb", position)
        v.map, v.place, v.busy, v.badges = (group, number), place[0], bool(locked[0]), badges[0]
        v.party = [m for i in range(count[0]) if (m := read_mon(party[i * 100 : i * 100 + 100]))]
        if len(v.party) != count[0]:
            return View()  # caught it halfway through an update
        key = struct.unpack("<I", secret)[0]
        v.money = struct.unpack("<I", money)[0] ^ key
        # Items at 0x310, key items at 0x3b8, balls at 0x430, TMs at 0x464, berries at 0x54c
        v.balls = sum(self._pocket(pockets, 0x430, 13, key).values())
        v.items = self._pocket(pockets, 0x310, 42, key) | self._pocket(pockets, 0x54C, 43, key)

        v.in_battle = bool(main[0] & 2)
        if v.in_battle:
            v.battle_flags = struct.unpack("<I", flags)[0]
            v.trainer = struct.unpack("<H", trainer)[0] if v.battle_flags & TRAINER else 0
            v.foes = [m for i in range(6) if (m := read_mon(foes[i * 100 : i * 100 + 100]))]
            # Between battles this memory still holds the last one, so check it against the party.
            slot = struct.unpack_from("<H", slots)[0]
            if slot < len(v.party) and self._out(mons, 0)[0] == v.party[slot].key and 0 < v.party[slot].hp == self._out(mons, 0)[3]:
                v.mine_out = v.party[slot].key
            foe = self._out(mons, 1)
            if any(foe[0] == m.key for m in v.foes) and foe[4]:
                v.foe_out = (foe[1], foe[2], max(1, 100 * foe[3] // foe[4]) if foe[3] else 0)
        v.outcome = outcome[0] & 0x7F
        return v

    @staticmethod
    def _pocket(raw: bytes, at: int, slots: int, key: int) -> dict[int, int]:
        out: dict[int, int] = {}
        for i in range(slots):
            item, many = struct.unpack_from("<HH", raw, at - 0x310 + i * 4)
            if item:
                out[item] = out.get(item, 0) + (many ^ key & 0xFFFF)
        return out

    @staticmethod
    def _out(mons: bytes, i: int) -> tuple[str, int, int, int, int]:
        """Key, species, level, health and full health of a Pokémon on the field."""
        m = mons[i * 88 : i * 88 + 88]
        hp, level, _, max_hp = struct.unpack_from("<HBBH", m, 0x28)
        return (f"{struct.unpack_from('<I', m, 0x48)[0]:08x}{struct.unpack_from('<I', m, 0x54)[0]:08x}", struct.unpack_from("<H", m)[0], level, hp, max_hp)

    def ground(self, v: View) -> dict[tuple[int, int], str]:
        """The tiles on screen: "." can be walked on, "#" can't, "N" is a person or an object."""
        layout, tiles, people = self.gba.read("3005040:12", f"{MAP_DATA:x}:20480", "2036e38:576")
        width, height, at = struct.unpack("<iiI", layout)
        if at != MAP_DATA or not 0 < width * height <= 10240:
            return {}

        def tile(x: int, y: int) -> int:
            x, y = x + 7, y + 7  # the map is stored with a border of 7
            return struct.unpack_from("<H", tiles, 2 * (y * width + x))[0] if 0 <= x < width and 0 <= y < height else 0xC00

        here = tile(v.x, v.y) >> 12
        out = {}
        for y in range(v.y - 5, v.y + 5):
            for x in range(v.x - 7, v.x + 8):
                level = tile(x, y) >> 12
                out[x, y] = "#" if tile(x, y) & 0xC00 or (level not in (0, 15, here) and here not in (0, 15)) else "."
        for i in range(1, 16):  # 0 is the player
            person = people[i * 36 : i * 36 + 36]
            px, py = struct.unpack_from("<hh", person, 0x10)
            if person[0] & 1 and not person[1] & 0x20 and (px - 7, py - 7) in out:
                out[px - 7, py - 7] = "N"
        out[v.x, v.y] = "@"
        return out
