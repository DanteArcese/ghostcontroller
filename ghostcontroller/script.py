"""What a Short's script can contain: the scenes, the moods and the lines."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Set:
    """What the script needs to know about a scene in stage.js."""

    about: str
    crowd: float = 0.05
    shortest: float = 0.9  # seconds the action needs
    effects: tuple[tuple[float, str], ...] = ()
    beat: float = 0.0  # extra silence after the line, for a punchline
    sports: tuple[str, ...] = ()  # the only sports it fits; empty means every sport


SPORTS = ("football", "basketball", "baseball", "hockey", "chess", "minecraft")
FOOTBALL, BASKETBALL, BASEBALL, HOCKEY, CHESS, MINECRAFT = ((s,) for s in SPORTS)


SCENES = {
    "talk": Set("The coach speaks to the viewer. Set `mood`."),
    "think": Set("The coach decides. Set `options` to show the choices.", shortest=1.6),
    "scoreboard": Set("The big scoreboard. Set `score` and `note`.", 0.1),
    "lineup": Set("Both teams face off before a play."),
    "run": Set("A runner escapes with the ball.", 0.12),
    "tackle": Set("Our player gets flattened. For when things go badly.", 0.1, 1.3, ((0.45, "thud"),)),
    "crush": Set("Our player flattens a rival. For big wins.", 0.18, 1.3, ((0.45, "thud"),)),
    "catch": Set("A great catch.", 0.14, 1.4, sports=("football", "baseball")),
    "drop": Set("A pass hits our own player in the head.", 0.05, 1.7, ((1.1, "thud"),), sports=("football", "basketball")),
    "kick": Set("A field goal. `mood: sad` makes it miss.", 0.06, 1.7, ((0.3, "thud"),), sports=FOOTBALL),
    "dunk": Set("Our player flies to the rim and slams it. `mood: sad` makes it bounce out.", 0.2, 1.5, ((0.75, "thud"),), 0.2, BASKETBALL),
    "shot": Set("A long jump shot. `mood: sad` makes it miss.", 0.12, 1.8, ((0.35, "swish"),), sports=BASKETBALL),
    "block": Set("Our player swats a rival's shot away.", 0.15, 1.3, ((0.5, "thud"),), sports=BASKETBALL),
    "homer": Set("Our batter hits it out of the park.", 0.2, 1.7, ((0.5, "thud"),), 0.25, BASEBALL),
    "strikeout": Set("Our pitcher strikes out a rival, who spins and falls. `mood: sad` makes our batter strike out.", 0.1, 1.6, ((0.55, "swish"),), sports=BASEBALL),
    "goal": Set("Our player scores past the rival goalie. `mood: sad` makes a rival score on us.", 0.2, 1.6, ((0.5, "swish"), (0.85, "fanfare")), 0.2, HOCKEY),
    "save": Set("Our goalie snatches a rival shot out of the air.", 0.12, 1.4, ((0.6, "thud"),), sports=HOCKEY),
    "capture": Set("Our knight jumps onto a rival piece and knocks it off the board. `mood: sad` makes them take ours.", 0.15, 1.4, ((0.05, "swish"), (0.6, "thud")), sports=CHESS),
    "checkmate": Set("The rival king is trapped and falls over. `mood: sad` makes it our king.", 0.18, 1.9, ((0.45, "ding"), (1.25, "thud")), 0.25, CHESS),
    "moves": Set("Real moves from the game, played out on the board. Set `moves`.", 0.12, 1.6, sports=CHESS),
    "promote": Set("Our pawn reaches the last row and turns into a queen. `mood: sad` makes it a rival pawn.", 0.14, 1.8, ((0.95, "fanfare"),), sports=CHESS),
    "clock": Set("The rival runs out of time on a giant chess clock. `mood: sad` makes it us.", 0.08, 1.7, ((0.2, "tick"), (0.4, "tick"), (0.6, "tick"), (0.8, "tick"), (1.0, "ding")), sports=CHESS),
    "handshake": Set("Both players shake hands over the board. For a draw.", 0.08, 1.4, sports=CHESS),
    "mine": Set("Our ghost smashes a block and a gem pops out. `mood: sad` breaks the pickaxe instead.", 0.0, 1.6, ((0.17, "tick"), (0.5, "tick"), (0.83, "tick"), (1.0, "thud")), sports=MINECRAFT),
    "craft": Set("Our ghost builds a tool at a workbench.", 0.0, 1.4, ((0.2, "tick"), (0.45, "tick"), (0.8, "ding")), sports=MINECRAFT),
    "hideout": Set("A nervous night in a dirt hut, with eyes in the dark outside.", 0.0, 1.4, sports=MINECRAFT),
    "portal": Set("The coach walks into a glowing doorway to another place.", 0.0, 1.5, ((0.5, "swish"),), 0.2, MINECRAFT),
    "dragon": Set("The dragon swoops in and we bring it down. `mood: sad` makes it flatten us.", 0.0, 1.9, ((0.1, "swish"), (0.9, "thud")), 0.25, MINECRAFT),
    "respawn": Set("The coach drops into a brand new world. For starting again after a death.", 0.0, 1.4, ((0.55, "thud"),), sports=MINECRAFT),
    "herd": Set("The whole team charges at the camera.", 0.12),
    "celebrate": Set("A big play worked.", 0.2, 1.1, ((0.05, "thud"),), 0.25),
    "team": Set("The squad lines up and one falls over.", 0.05, 1.5, ((1.1, "thud"),)),
    "player": Set("One goofy player up close. Set `mood`."),
    "veteran": Set("A very old player with a cane.", shortest=1.4),
    "rookie": Set("A tiny, excited new player."),
    "signing": Set("A new player joins and shakes hands.", 0.05, 1.3, ((0.6, "ding"),)),
    "trade": Set("Two players swap teams.", 0.05, 1.5, ((0.35, "swish"),)),
    "goodbye": Set("A player leaves with a suitcase.", 0.02, 1.6),
    "draft": Set("A draft pick walks on stage.", 0.12, 1.4, ((0.7, "ding"),)),
    "money": Set("It rains cash. `mood: sad` makes it one sad bill, for a tiny profit."),
    "broke": Set("The coach has empty pockets and moths. For losing money."),
    "practice": Set("A player loses to a practice dummy.", 0.0, 1.4, ((0.6, "thud"),)),
    "injury": Set("Our player is down, seeing stars.", 0.0),
    "rival_injury": Set("A rival player is down, seeing stars.", 0.0),
    "flag": Set("The referee is not happy: a penalty or a rule against us. Not a pennant.", 0.08, effects=((0.05, "whistle"),)),
    "rivals": Set("Big opponents walk in and the lights go dark.", 0.03, 1.3),
    "rival": Set("One opponent stares you down.", 0.01, 1.0, ((0.02, "thud"),), 0.25),
    "win": Set("The coach is carried off in confetti.", 0.2, 1.2, beat=0.25),
    "lose": Set("Rain and sadness.", 0.0, 1.4, ((0.3, "thud"), (0.45, "womp")), 0.25),
    "trophy": Set("The coach lifts the trophy. Only for awards and titles we won.", 0.22, 1.5, ((0.05, "fanfare"),), 0.3),
    "rival_trophy": Set("A rival lifts the trophy while the coach watches.", 0.12, 1.5, ((0.05, "fanfare"),), 0.3),
    "warning": Set("The owner is angry: a warning, a bad review or a threat.", 0.0, 1.3, ((0.05, "whistle"),), 0.25),
    "fired": Set("The coach really is fired.", 0.0, 1.3, ((0.3, "womp"),), 0.25),
}


def fits(scene: str, sport: str) -> bool:
    return not SCENES[scene].sports or sport in SCENES[scene].sports


@dataclass(frozen=True)
class Moves:
    """Moves to act out on the chessboard."""

    fen: str  # the position before them
    play: tuple[str, ...]  # like "e2e4"
    black: bool = False  # whether we have the black pieces, and so see the board from that side
    mate: bool = False  # the last move is checkmate

    FIRST, EACH, LANDS = 0.4, 0.8, 0.45  # seconds before the first move, between moves, and until a piece lands

    @property
    def at(self) -> list[float]:
        return [self.FIRST + i * self.EACH for i in range(len(self.play))]

    @property
    def seconds(self) -> float:
        return self.at[-1] + self.LANDS + (0.9 if self.mate else 0.4)


# Only drawn in Minecraft: who a scene is about, and things to hold up.
MONSTERS = ("zombie", "drowned", "skeleton", "creeper", "spider", "enderman", "bear", "cow", "guardian")
DYES = ("red", "orange", "yellow", "blue", "purple", "gray", "pink", "magenta", "black", "white", "brown", "green")
ITEMS = (
    *("hoe", "stick", "beef", "mutton", "feather", "flower", "salmon", "boat", "helmet", "boots", "stew", "red_mushroom", "brown_mushroom", "seaweed", "arrow"),
    *("dirt", "grass", "coarse_dirt", "sand", "gravel", "log", "stone", "gold", "copper", "iron", "obsidian", "chest", "lava", "sun"),
    *(f"{c}_{kind}" for c in DYES for kind in ("dye", "carpet")),
)
MOODS = ("smile", "happy", "smug", "worried", "angry", "shocked", "sad", "bold")


@dataclass
class Line:
    """One spoken line and what happens on screen meanwhile."""

    scene: str
    say: str  # *stars* around words make them yellow
    label: str = ""
    mood: str = ""
    score: list[tuple[str, int]] | None = None
    note: str = ""
    options: list[tuple[str, bool]] = field(default_factory=list)
    moves: Moves | None = None
    rival: tuple[str, str] | None = None  # opponent colours from this line on
    monster: str = ""
    items: list[str] = field(default_factory=list)

    @property
    def spoken(self) -> str:
        return self.say.replace("*", "")
