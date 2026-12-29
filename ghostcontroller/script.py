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


SPORTS = ("football", "basketball", "baseball", "hockey", "chess", "pokemon")
FOOTBALL, BASKETBALL, BASEBALL, HOCKEY, CHESS, POKEMON = ((s,) for s in SPORTS)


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
    "promote": Set("Our pawn reaches the last row and turns into a queen. `mood: sad` makes it a rival pawn.", 0.14, 1.8, ((0.95, "fanfare"),), sports=CHESS),
    "clock": Set("The rival runs out of time on a giant chess clock. `mood: sad` makes it us.", 0.08, 1.7, ((0.2, "tick"), (0.4, "tick"), (0.6, "tick"), (0.8, "tick"), (1.0, "ding")), sports=CHESS),
    "handshake": Set("Both players shake hands over the board. For a draw.", 0.08, 1.4, sports=CHESS),
    "battle": Set("Two trainers send out their Pokémon, who face off.", 0.12, 1.5, ((0.1, "swish"), (0.5, "pop"), (0.7, "pop")), sports=POKEMON),
    "attack": Set("Our Pokémon blasts the rival's with its type of attack. `mood: sad` makes theirs hit ours.", 0.15, 1.5, ((0.35, "swish"), (0.7, "thud")), sports=POKEMON),
    "faint": Set("Our Pokémon collapses, then floats off past a small grave. Only for a Pokémon lost for good.", 0.0, 2.6, ((0.5, "thud"), (0.9, "womp")), 0.3, POKEMON),
    "wild": Set("A wild Pokémon jumps out of the tall grass.", 0.03, 1.4, ((0.5, "swish"), (0.6, "pop")), sports=POKEMON),
    "caught": Set("The coach throws a ball, it wobbles and clicks shut. `mood: sad` makes the Pokémon break free.", 0.08, 2.0, ((0.1, "swish"), (0.5, "pop"), (0.9, "tick"), (1.2, "tick"), (1.55, "ding")), 0.2, POKEMON),
    "badge": Set("The coach holds up a new gym badge while the leader sulks.", 0.2, 1.5, ((0.05, "fanfare"),), 0.25, POKEMON),
    "evolve": Set("Our Pokémon glows, grows and comes out bigger.", 0.12, 1.8, ((0.2, "tick"), (0.5, "tick"), (0.8, "tick"), (1.0, "fanfare")), 0.2, POKEMON),
    "elite": Set("The Elite Four step out of the dark, one after the other.", 0.02, 1.6, ((0.1, "thud"), (0.4, "thud"), (0.7, "thud"), (1.0, "thud")), 0.2, POKEMON),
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


# The kinds of Pokémon in LeafGreen. Each has its own colour and headgear in stage.js.
TYPES = (
    "normal", "fire", "water", "grass", "electric", "ice", "fighting", "poison", "ground",
    "flying", "psychic", "bug", "rock", "ghost", "dragon", "dark", "steel",
)  # fmt: skip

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
    rival: tuple[str, str] | None = None  # opponent colours from this line on
    type: str = ""  # Pokémon only: what kind our Pokémon in this scene is
    foe: str = ""  # Pokémon only: what kind the other one is

    @property
    def spoken(self) -> str:
        return self.say.replace("*", "")
