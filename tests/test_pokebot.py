"""The LeafGreen player: it reads the game's memory, keeps the Nuzlocke rules and reports milestones.

There is no game here. A pretend cartridge and memory stand in for mGBA.
"""

import re
import struct
from pathlib import Path

import pytest

pytest.importorskip("PIL")

from pokebot import player as player_module
from pokebot import reports
from pokebot.game import MAP_DATA, PARTY, Game, decode, encode, read_mon
from pokebot.gba import KEYS, BridgeError
from pokebot.player import Player
from pokebot.referee import Referee, Run

BULBASAUR, IVYSAUR, PIDGEY, ONIX = 1, 2, 16, 95
SPECIES = {1: "BULBASAUR", 2: "IVYSAUR", 16: "PIDGEY", 95: "ONIX"}
SAVE1, SAVE2 = 0x2025000, 0x2024800
PALLET, ROUTE_1, PEWTER = 0x58, 0x5A, 0x59
POTION, SECRET = 13, 0x1234ABCD


class FakeGBA:
    """Memory and cartridge with just enough in them, plus save states."""

    def __init__(self):
        self.mem = {0x2: bytearray(0x40000), 0x3: bytearray(0x8000), 0x8: bytearray(0x20000)}
        self.states = {}
        self.on_press = lambda button: None
        self.pressed = []
        rom = self.mem[0x8]
        for n, name in SPECIES.items():
            self.put(0x8001000 + n * 11, encode(name))
            self.put(0x8003000 + n * 28, bytes([45, 49, 49, 45, 65, 65, 12, 3]) if n == 1 else bytes([40, 45, 40, 56, 35, 35, 0, 2]))
        self.put(0x8006000 + 13, encode("POUND"))
        self.put(0x8006000 + 26, encode("KARATE CHOP"))
        names = {414: "BROCK", 415: "MISTY", 416: "LT. SURGE", 417: "ERIKA", 418: "KOGA", 420: "SABRINA", 419: "BLAINE", 350: "GIOVANNI"}
        names |= {410: "LORELEI", 411: "BRUNO", 412: "AGATHA", 413: "LANCE", 100: "RICK", 326: "TERRY"}
        for n, name in names.items():
            self.put(0x8008000 + n * 40 + 4, encode(name))
        for i, name in enumerate(["PALLET TOWN", "VIRIDIAN CITY", "ROUTE 1"]):
            self.put(0x8010000 + i * 32, encode(name))
            self.put(0x8010800 + i * 4, struct.pack("<I", 0x8010000 + i * 32))
        assert len(rom) == 0x20000
        self.put(0x3005008, struct.pack("<II", SAVE1, SAVE2))
        self.put(SAVE2 + 0xF20, struct.pack("<I", SECRET))
        self.bag(potions=5, balls=0)
        self.at(3, 4, PALLET)

    def put(self, at, data):
        block = self.mem[at >> 24]
        block[at & 0xFFFFFF : (at & 0xFFFFFF) + len(data)] = data

    def info(self):
        return "AGB-BPGE", "POKEMON LEAF"

    def read(self, *spans):
        out = []
        for s in spans:
            star, at, plus, n = re.fullmatch(r"(\*?)([0-9a-f]+)(?:\+([0-9a-f]+))?:(\d+)", s).groups()
            at = int(at, 16)
            if star:
                at = struct.unpack("<I", self.read(f"{at:x}:4")[0])[0]
            at += int(plus or "0", 16)
            out.append(bytes(self.mem[at >> 24][at & 0xFFFFFF : (at & 0xFFFFFF) + int(n)]))
        return out

    def find(self, data, start=0x8000000, length=0):
        return [0x8000000 + m.start() for m in re.finditer(re.escape(data), bytes(self.mem[8]))]

    def press(self, button, hold=8, gap=16):
        assert button in KEYS
        self.pressed.append(button)
        self.on_press(button)

    def wait(self, frames):
        pass

    def shot(self, path):
        from PIL import Image

        Image.new("RGB", (240, 160), "#336699").save(path)

    def save(self, path):
        Path(path).write_bytes(b"state")
        self.states[Path(path).name.replace(".tmp", ".ss")] = {k: bytearray(v) for k, v in self.mem.items()}

    def load(self, path):
        self.mem = {k: bytearray(v) for k, v in self.states[Path(path).name].items()}

    # --- staging a scene ---

    def at(self, x, y, place):
        self.put(SAVE1, struct.pack("<hhbb", x, y, 3, place - PALLET))
        self.put(0x2036E10, bytes([place]))

    def bag(self, potions, balls):
        hide = SECRET & 0xFFFF
        self.put(SAVE1 + 0x310, struct.pack("<HH", POTION, potions ^ hide))
        self.put(SAVE1 + 0x430, struct.pack("<HH", 4 if balls else 0, balls ^ hide))

    def party(self, *mons):
        self.put(0x2024029, bytes([len(mons)]))
        self.put(PARTY, b"".join(mons).ljust(600, b"\0"))

    def battle(self, foe, trainer=0, mine=None):
        self.put(0x202402C, foe.ljust(600, b"\0"))
        self.put(0x2022B4C, struct.pack("<I", 8 if trainer else 0))
        self.put(0x20386AE, struct.pack("<H", trainer))
        self.put(0x3003529, b"\x02")
        self.put(0x2023BE4, b"".join(out(m) for m in (mine or self.read(f"{PARTY:x}:100")[0], foe)))

    def end(self, outcome):
        self.put(0x2023E8A, bytes([outcome]))
        self.put(0x3003529, b"\x00")

    def badge(self, bits):
        self.put(SAVE1 + 0xFE4, bytes([bits]))


def mon(pid, species=BULBASAUR, name="BULBASAUR", level=5, hp=20, max_hp=20, ot=777):
    """A 100-byte party entry, scrambled the way the game does it."""
    from pokebot.game import _ORDERS

    parts = {"G": struct.pack("<HHI4x", species, 0, 100), "A": struct.pack("<4H4B", 1, 2, 0, 0, 35, 10, 0, 0), "E": bytes(12), "M": bytes(12)}
    data = b"".join(parts[c] for c in _ORDERS[pid % 24])
    raw = bytearray(100)
    struct.pack_into("<II", raw, 0, pid, ot)
    raw[8:18] = encode(name).ljust(10, b"\xff")[:10]
    struct.pack_into("<H", raw, 28, sum(struct.unpack("<24H", data)) & 0xFFFF)
    struct.pack_into("<12I", raw, 32, *(x ^ pid ^ ot for x in struct.unpack("<12I", data)))
    raw[84] = level
    struct.pack_into("<HH", raw, 86, hp, max_hp)
    return bytes(raw)


def out(raw):
    """The same Pokémon as it looks on the field."""
    m = read_mon(raw)
    b = bytearray(88)
    struct.pack_into("<H", b, 0, m.species)
    struct.pack_into("<HBBH", b, 0x28, m.hp, m.level, 0, m.max_hp)
    b[0x48:0x4C], b[0x54:0x58] = raw[0:4], raw[4:8]
    return bytes(b)


@pytest.fixture
def gba():
    return FakeGBA()


@pytest.fixture
def play(gba, tmp_path):
    return Player(tmp_path / "home", tmp_path / "inbox", gba, Game(gba))


def does(gba, **moves):
    """What each button does to the pretend game."""
    gba.on_press = lambda button: moves.get(button, lambda: None)()


def begin(gba, play, balls=5):
    """A run with a starter, on Route 1, with the first report out of the way."""
    gba.party(mon(1))
    play.press(["a"], "It looks sturdy.")
    play.tell("I picked the plant one.", "")
    gba.at(5, 5, ROUTE_1)
    gba.bag(potions=5, balls=balls)
    play.press(["b"], "Nothing to do.")


# --- reading the game ---


@pytest.mark.parametrize("pid", range(24))  # the parts of a Pokémon come in 24 orders
def test_it_unscrambles_pokemon(pid):
    m = read_mon(mon(pid + 24000, PIDGEY, "Beaky", level=7, hp=3, max_hp=22))
    assert (m.species, m.nickname, m.level, m.hp, m.max_hp, m.egg) == (PIDGEY, "Beaky", 7, 3, 22, False)
    assert m.moves == [(1, 35), (2, 10)]


def test_a_half_written_pokemon_is_ignored():
    raw = bytearray(mon(5))
    raw[40] ^= 1
    assert read_mon(bytes(raw)) is None


def test_names_come_from_the_cartridge(gba):
    game = Game(gba)
    assert game.species(PIDGEY) == "Pidgey" and game.type(BULBASAUR) == "grass"
    assert game.move(2) == "Karate Chop" and game.place(ROUTE_1) == "Route 1"
    assert game.trainer(416) == "Lt. Surge"
    assert decode(encode("Mr. X!")) == "Mr. X!"


def test_another_game_is_refused(gba):
    gba.info = lambda: ("AGB-BPRE", "POKEMON FIRE")
    with pytest.raises(BridgeError, match="not the US version of Pokémon LeafGreen"):
        Game(gba)


def test_the_view(gba):
    gba.party(mon(1), mon(2, PIDGEY, "Beaky", hp=0))
    gba.bag(potions=3, balls=7)
    gba.badge(0b11)
    v = Game(gba).view()
    assert v.ready and [m.nickname for m in v.party] == ["BULBASAUR", "Beaky"]
    assert (v.x, v.y, v.place, v.balls, v.items[POTION], v.badges.bit_count()) == (3, 4, PALLET, 7, 3, 2)
    assert not v.in_battle


def test_ground_and_routes(gba, play):
    width, height = 30, 30
    tiles = [0x3000] * (width * height)
    for y in range(-7, 12):  # a wall to the right of the player
        tiles[(y + 7) * width + 5 + 7] = 0x3400
    tiles[(4 + 7) * width + 1 + 7] = 0x1000  # water
    gba.put(0x3005040, struct.pack("<iiI", width, height, MAP_DATA))
    gba.put(MAP_DATA, struct.pack(f"<{len(tiles)}H", *tiles))
    person = bytearray(36)
    person[0] = 1
    struct.pack_into("<hh", person, 0x10, 3 + 7, 3 + 7)
    gba.put(0x2036E38 + 36, bytes(person))
    ground = play.game.ground(play.game.view())
    assert (ground[3, 4], ground[4, 4], ground[5, 4], ground[1, 4], ground[3, 3]) == ("@", ".", "#", "#", "N")
    assert len(play.route(3, 2)) == 4  # around the person
    assert play.route(6, 4) is None  # the way round is off the screen
    assert play.route(5, 4) == ["right", "right"]  # blocked tiles can be doors, so they can be a target


# --- the rules ---


def test_the_first_partner_is_a_milestone(gba, play):
    gba.party(mon(1))
    said = play.press(["a"], "It looks sturdy.")
    assert "Choose Bulbasaur" in said and "milestone" in said
    play.tell("I picked the plant one.", "Plants are friendly.")
    assert play.run.roster and not play.run.pending


def test_only_the_first_pokemon_in_an_area_may_be_caught(gba, play):
    begin(gba, play)
    pidgey = mon(50, PIDGEY, "PIDGEY", level=3)
    gba.battle(pidgey)
    play.press(["wait"], "")
    assert "You may catch this one" in play.status()

    def catch():
        gba.bag(potions=5, balls=4)
        gba.party(mon(1), mon(50, PIDGEY, "Beaky", level=3))
        gba.end(7)

    does(gba, a=catch)
    assert "Catch Beaky the Pidgey" in play.press(["a"], "It's the first one here.")
    assert play.run.areas["Route 1"]["result"] == "caught"

    gba.battle(mon(51, PIDGEY, "PIDGEY", level=4))
    play.press(["wait"], "")
    assert "No more catching here" in play.status()
    does(gba, a=lambda: gba.bag(potions=5, balls=3))
    for _ in range(8):  # it never gives in, however often it's tried
        assert "NOT ALLOWED" in play.press(["a"], "One more.")
    assert play.game.view().balls == 4 and not play.run.fouls


def test_areas_do_not_count_before_the_first_ball(gba, play):
    begin(gba, play, balls=0)
    gba.battle(mon(50, PIDGEY, "PIDGEY"))
    play.press(["wait"], "")
    assert not play.run.areas


def test_no_items_in_battle(gba, play):
    begin(gba, play)
    gba.battle(mon(50, PIDGEY, "PIDGEY"))
    play.press(["wait"], "")
    does(gba, a=lambda: gba.bag(potions=4, balls=5))
    said = play.press(["b", "a", "a"], "Heal up.")
    assert "No items in battle" in said and gba.pressed[-1] == "a" and gba.pressed[-2] == "b"
    assert play.game.view().items[POTION] == 5
    gba.end(4)
    play.press(["b"], "")
    assert "NOT ALLOWED" not in play.press(["a"], "Between battles it's fine.")


def test_a_fainted_pokemon_is_gone_for_good(gba, play):
    begin(gba, play)
    gba.party(mon(1), mon(2, PIDGEY, "Beaky"))
    play.press(["b"], "")
    gba.battle(mon(50, ONIX, "ONIX", level=12), trainer=100)
    play.press(["wait"], "")

    does(gba, a=lambda: gba.party(mon(1, hp=0), mon(2, PIDGEY, "Beaky")))
    assert "Lose BULBASAUR to Rick’s Onix" in play.press(["a"], "I thought it would hold.")
    assert not play.run.pending  # the battle is still on
    does(gba, a=lambda: gba.end(1))
    assert "milestone" in play.press(["a"], "")
    play.tell("I got greedy.", "Rocks hit hard.")
    assert len(play.run.lost()) == 1 and len(play.run.alive()) == 1

    # Healed at a Pokémon Center and still in front when the next battle starts
    gba.party(mon(1), mon(2, PIDGEY, "Beaky"))
    does(gba)
    play.press(["b"], "")
    play._mark("free")  # it walks out of the building
    does(gba, a=lambda: gba.battle(mon(60, PIDGEY, "PIDGEY")))
    for _ in range(8):
        assert "before the battle" in play.press(["a"], "")
        assert not play.game.view().in_battle and not play.run.battle
    gba.party(mon(2, PIDGEY, "Beaky"), mon(1))
    assert "NOT ALLOWED" not in play.press(["a"], "")

    # Sending it out later only takes back the choice, not the battle
    def swap():
        gba.put(0x2023BCE, struct.pack("<H", 1))
        gba.put(0x2023BE4, out(mon(1)))

    does(gba, a=swap)
    said = play.press(["a"], "")
    assert "before that button" in said and play.game.view().in_battle


def test_the_level_cap_is_checked_at_the_gym(gba, play):
    begin(gba, play)
    gba.party(mon(1, level=15))
    play.press(["b"], "")
    does(gba, a=lambda: gba.battle(mon(70, ONIX, "ONIX", level=14), trainer=414))
    assert "level cap for Brock is 14" in play.press(["a"], "Time for the gym.")
    assert not play.game.view().in_battle
    gba.party(mon(1, level=14))
    assert "NOT ALLOWED" not in play.press(["a"], "Now I'm ready.")


def test_the_run_ends_when_everyone_faints(gba, play):
    begin(gba, play)
    gba.battle(mon(70, ONIX, "ONIX", level=14), trainer=414)
    play.press(["wait"], "")
    does(gba, a=lambda: gba.party(mon(1, hp=0)))
    assert "whole team" in play.press(["a"], "")
    assert play.run.over == "wiped_out" and "run is over" in play.closed()
    path = play.tell("Brock flattened me.", "Bring more friends.")
    assert "Stop here" in path


def test_evolving_keeps_it_the_same_pokemon(gba, play):
    begin(gba, play)
    gba.party(mon(1, IVYSAUR, "Leafy", level=16))
    assert "Leafy evolves into Ivysaur" in play.press(["b"], "")
    assert len(play.run.roster) == 1 and next(iter(play.run.roster.values()))["name"] == "Ivysaur"


# --- reports, notes and carrying on ---


def test_reports_are_ones_the_pipeline_can_read(gba, play, tmp_path):
    from ghostcontroller import report

    begin(gba, play)
    gba.battle(mon(70, ONIX, "ONIX", level=14), trainer=414)
    play.press(["wait"], "")
    gba.end(1)
    play.press(["b"], "")
    gba.badge(1)
    play.press(["a"], "Leaves seemed to hurt it, so I kept using them.")
    play.tell("I leafed him to death.", "Leaves beat rocks.")
    first, gym = (report.load(tmp_path / "inbox" / reports.SERIES / f"season-0{n}" / "season.json") for n in (1, 2))
    assert first.result["milestone"] == "other" and first.events[0].type == "start"
    assert gym.game == "pokemon_leafgreen" and gym.result["milestone"] == "gym" and gym.result["badges"] == 1 and not gym.final
    win = gym.events[0]
    assert win.type == "gym_win" and win.data == {"leader": "Brock", "badge": 1, "level_cap": 14}
    assert win.why.startswith("Leaves seemed") and win.media.path.exists()
    assert gym.events[-1].type == "lesson" and gym.summary == "I leafed him to death."


def test_a_report_goes_out_even_without_the_players_words(gba, play, tmp_path):
    gba.party(mon(1))
    play.press(["a"], "It looks sturdy.")
    for _ in range(player_module.WORDS_WAIT):
        play.press(["b"], "")
    assert (tmp_path / "inbox" / reports.SERIES / "season-01" / "season.json").exists()


def test_notes_are_kept_by_topic(play):
    play.note("Now", "In the lab.\n# not a topic")
    play.note("Team", "Just Leafy.")
    play.note("Now", "On Route 1.")
    assert player_module.read_notes(play.home) == {"Team": "Just Leafy.", "Now": "On Route 1."}
    assert "Not saved" in play.note("Big", "x" * 20000)
    play.note("Team", "")
    assert list(player_module.read_notes(play.home)) == ["Now"]


def test_it_carries_on_after_a_restart(gba, play, tmp_path):
    begin(gba, play)
    actions = play.run.actions
    gba.party()  # mGBA was reopened, and is back at the title screen
    again = Player(tmp_path / "home", tmp_path / "inbox", gba, Game(gba))
    assert again.run.actions == actions and [m.nickname for m in again.game.view().party] == ["BULBASAUR"]


def test_the_elite_four_is_one_report(gba):
    game = Game(gba)
    referee = Referee(game, Run())
    gba.party(mon(1, level=60))
    referee.judge(game.view())
    referee.run.events.clear()
    for i, trainer in enumerate((410, 411, 412, 413)):
        assert referee.milestone() is None
        gba.battle(mon(80 + i, ONIX, "ONIX", level=54), trainer=trainer)
        referee.judge(game.view())
        gba.end(1)
        referee.judge(game.view())
    assert referee.milestone() == "elite_four"
    referee.run.events.clear()
    gba.battle(mon(90, ONIX, "ONIX", level=63), trainer=439)
    referee.judge(game.view())
    gba.end(1)
    referee.judge(game.view())
    assert referee.run.over == "champion" and referee.milestone() == "champion"
