"""Game modules. Each file here defines GAME, an instance of Game, and is picked up by name.

A module does not play anything. It knows how to read one game's season reports: which
event types exist, how to word results, and what the titles should say.
"""

import importlib
import pkgutil
import re
from dataclasses import dataclass, field

from ..config import GhostError
from ..report import Event, Media, Season
from ..script import SCENES, Line, fits


@dataclass
class Beat:
    """One on-screen moment."""

    tag: str
    headline: str
    why: str = ""
    options: list[tuple[str, bool]] = field(default_factory=list)
    media: Media | None = None
    # Drawn when there is no media: ("score", [(name, points), (name, points)]),
    # ("stats", [(label, value), ...]) or None for the options or headline.
    card: tuple[str, list] | None = None
    importance: int = 5
    say: str = ""  # what the voice says, when it should differ from the headline and reason

    @property
    def script(self) -> str:
        return self.say or " ".join(sentence(t) for t in (self.headline, self.why) if t)


def sentence(text: str) -> str:
    """End with a full stop so the voice pauses."""
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else text + "."


class Game:
    key = ""  # must match "game" in the reports
    name = ""
    link = ""  # shown in descriptions
    sport = "football"  # picks the cartoon's venue and which scenes fit; see script.SPORTS
    tags: list[str] = []
    event_tags: dict[str, str] = {}  # event type -> on-screen label
    scenes: dict[str, str] = {}  # event type -> cartoon scene, for reports without a script
    moods: dict[str, str] = {}  # event type -> how the coach reacts
    needs_script = False  # True: a report without a script waits for one, instead of using the standard story
    spoken: dict[str, str] = {}  # abbreviation -> how the voice says it

    def problems(self, season: Season) -> list[str]:
        """Anything in the report that would make a wrong or empty video."""
        return []

    def scene_problems(self, season: Season) -> list[str]:
        """Script lines whose scene belongs to another sport."""
        return [
            f"script line {i}: scene {x.scene} is for {' and '.join(SCENES[x.scene].sports)}, not {self.sport}"
            for i, x in enumerate(season.script, 1)
            if not fits(x.scene, self.sport)
        ]

    def outcome(self, season: Season) -> str:
        """How the season ended, in a few words."""
        return str(season.result.get("text", ""))

    def spoken_outcome(self, season: Season) -> str:
        """The outcome as the voice says it."""
        return self.outcome(season)

    def big_text(self, season: Season) -> str:
        """One or two words for a thumbnail."""
        return f"SEASON {season.number}"

    def intro(self, season: Season) -> str:
        """The opening line of a video."""
        return f"AI plays {self.name}"

    def thumb_line(self, season: Season | None) -> str:
        """Smaller thumbnail text. There is no season for a full series."""
        return f"AI plays {self.name}"

    def beat(self, event: Event) -> Beat:
        return Beat(
            tag=self.event_tags.get(event.type, event.type.replace("_", " ").upper()),
            headline=event.headline,
            why=event.why,
            options=event.options,
            media=event.media,
            card=self.card(event),
            importance=event.importance,
        )

    def card(self, event: Event) -> tuple[str, list] | None:
        return None

    def mood(self, event: Event) -> str:
        return event.mood or self.moods.get(event.type, "smile")

    def scene(self, event: Event) -> str:
        return self.scenes.get(event.type, "talk")

    def ending(self, season: Season) -> Line:
        """The last line of a Short. Its scene is also the thumbnail."""
        beat = self.result_beat(season)
        return Line("talk", beat.script, label=self.big_text(season), mood="happy")

    def event_lines(self, event: Event) -> list[Line]:
        """A plain telling of one event, for reports without a script."""
        tag = self.event_tags.get(event.type, event.type.replace("_", " "))
        mood = self.mood(event)
        lines = [Line(self.scene(event), sentence(event.headline), label=tag, mood=mood)]
        for i, part in enumerate(re.split(r"(?<=[.!?])\s+", event.why) if event.why else []):
            if i == 0 and event.options:
                lines.append(Line("think", part, options=event.options))
            else:
                lines.append(Line("talk", part, mood=mood))
        return lines

    def result_beat(self, season: Season) -> Beat:
        return Beat("SEASON RESULT", self.outcome(season), season.summary, importance=10)

    def short_title(self, season: Season) -> str:
        return f"AI Plays {self.name}, Season {season.number}: {self.outcome(season)}"

    def long_title(self, seasons: list[Season]) -> str:
        n = len(seasons)
        return f"AI Plays {self.name} for {n} Season{'s' if n != 1 else ''} (Full Series)"


def get(key: str) -> Game:
    games = {g.key: g for g in all_games()}
    if key not in games:
        raise GhostError(f'No game module for "{key}". Available: {", ".join(sorted(games))}.')
    return games[key]


def all_games() -> list[Game]:
    return [
        importlib.import_module(f"{__name__}.{m.name}").GAME
        for m in pkgutil.iter_modules(__path__)
        if not m.name.startswith("_")
    ]
