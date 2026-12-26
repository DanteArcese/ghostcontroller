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


SCENES = {
    "talk": Set("The coach speaks to the viewer. Set `mood`."),
    "think": Set("The coach decides. Set `options` to show the choices.", shortest=1.6),
    "scoreboard": Set("The stadium scoreboard. Set `score` and `note`.", 0.1),
    "lineup": Set("Both teams face off before a play."),
    "run": Set("A runner escapes with the ball.", 0.12),
    "tackle": Set("Our player gets flattened. For when things go badly.", 0.1, 1.3, ((0.45, "thud"),)),
    "crush": Set("Our player flattens a rival. For big wins.", 0.18, 1.3, ((0.45, "thud"),)),
    "catch": Set("A great catch.", 0.14, 1.4),
    "drop": Set("A pass hits our own player in the head.", 0.05, 1.7, ((1.1, "thud"),)),
    "kick": Set("A field goal. `mood: sad` makes it miss.", 0.06, 1.7, ((0.3, "thud"),)),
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
    "practice": Set("A player loses to a tackling dummy.", 0.0, 1.4, ((0.6, "thud"),)),
    "injury": Set("Our player is down, seeing stars.", 0.0),
    "rival_injury": Set("A rival player is down, seeing stars.", 0.0),
    "flag": Set("The referee is not happy.", 0.08, effects=((0.05, "whistle"),)),
    "rivals": Set("Big opponents walk in, stadium goes dark.", 0.03, 1.3),
    "rival": Set("One opponent stares you down.", 0.01, 1.0, ((0.02, "thud"),), 0.25),
    "win": Set("The coach is carried off in confetti.", 0.2, 1.2, beat=0.25),
    "lose": Set("Rain and sadness.", 0.0, 1.4, ((0.3, "thud"), (0.45, "womp")), 0.25),
    "trophy": Set("The coach lifts the trophy. Only for awards and titles we won.", 0.22, 1.5, ((0.05, "fanfare"),), 0.3),
    "rival_trophy": Set("A rival lifts the trophy while the coach watches.", 0.12, 1.5, ((0.05, "fanfare"),), 0.3),
    "warning": Set("The owner is angry: a warning, a bad review or a threat.", 0.0, 1.3, ((0.05, "whistle"),), 0.25),
    "fired": Set("The coach really is fired.", 0.0, 1.3, ((0.3, "womp"),), 0.25),
}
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

    @property
    def spoken(self) -> str:
        return self.say.replace("*", "")
