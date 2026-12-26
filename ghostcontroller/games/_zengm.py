"""What Basketball GM, ZenGM Baseball and ZenGM Hockey share.

They read reports the same way as Football GM: a record, how far the team got in the
playoffs, and the moments that decided it. Each sport adds its own scenes and words.
Football GM keeps its own module so its videos never change because of these.
"""

from ..report import Event, Season
from ..script import SCENES, Line, fits
from . import Beat, Game

# result.playoffs values -> how to say it
PLAYOFFS = {
    "missed": "missed the playoffs",
    "round_1": "lost in round 1",
    "round_2": "lost in round 2",
    "semifinal": "lost in the semifinals",
    "final": "lost in the final",
    "champion": "won the championship",
}
ORDER = list(PLAYOFFS)

EVENT_TAGS = {
    "plan": "THE PLAN",
    "trade": "TRADE",
    "signing": "FREE AGENCY",
    "release": "RELEASED",
    "draft_pick": "DRAFT PICK",
    "re_sign": "NEW CONTRACT",
    "game": "GAME DAY",
    "standings": "STANDINGS",
    "injury": "INJURY",
    "award": "AWARD",
    "job_offer": "JOB OFFER",
    "warning": "WARNING",
    "fired": "FIRED",
}
SCENE_FOR = {
    "plan": "team",
    "trade": "trade",
    "signing": "signing",
    "release": "goodbye",
    "draft_pick": "draft",
    "re_sign": "signing",
    "game": "lineup",
    "standings": "scoreboard",
    "injury": "injury",
    "award": "trophy",
    "job_offer": "think",
    "warning": "warning",
    "fired": "fired",
}
MOOD_FOR = {
    "plan": "bold",
    "trade": "smug",
    "signing": "happy",
    "release": "worried",
    "draft_pick": "happy",
    "injury": "worried",
    "award": "happy",
    "warning": "worried",
    "fired": "sad",
}


class ZenGM(Game):
    sport = ""
    noun = ""  # "AI Ran a Basketball Team ..."
    win_scene = "celebrate"  # a game we won, without a script
    loss_scene = "tackle"  # a game we lost; it is shown with mood sad
    event_tags = EVENT_TAGS
    scenes = SCENE_FOR
    moods = MOOD_FOR
    counts = ("wins", "losses")  # needed in result
    extra = ("ties",)  # allowed in result, shown when not 0

    # ---- checks ----

    def problems(self, season: Season) -> list[str]:
        out = []
        r = season.result
        for name in self.counts:
            if not _count(r.get(name)):
                out.append(f"result.{name} should be a whole number")
        for name in self.extra:
            if name in r and not _count(r[name]):
                out.append(f"result.{name} should be a whole number")
        if r.get("playoffs") not in PLAYOFFS:
            out.append(f"result.playoffs should be one of: {', '.join(PLAYOFFS)}")
        for i, e in enumerate(season.events, 1):
            if e.type == "game" and "score" in e.data and not _score(e):
                out.append(f'event {i}: data.score should look like [["Washington", 112], ["Boston", 104]]')
        return out

    # ---- words ----

    def record(self, season: Season) -> str:
        r = season.result
        parts = [r["wins"], r["losses"], *(r[x] for x in self.extra if r.get(x))]
        return "-".join(map(str, parts))

    def outcome(self, season: Season) -> str:
        return f"{self.record(season)}, {PLAYOFFS[season.result['playoffs']]}"

    def spoken_record(self, season: Season) -> str:
        r = season.result
        extra = [f"{r[x]} {_plural(x, r[x])}" for x in self.extra if r.get(x)]
        return f"{r['wins']} and {r['losses']}" + (f", with {' and '.join(extra)}" if extra else "")

    def spoken_outcome(self, season: Season) -> str:
        return f"{self.spoken_record(season)}, {PLAYOFFS[season.result['playoffs']]}"

    def big_text(self, season: Season) -> str:
        return "CHAMPIONS" if season.result["playoffs"] == "champion" else self.record(season)

    def intro(self, season: Season) -> str:
        return f"AI runs the {season.team}"

    def thumb_line(self, season: Season | None) -> str:
        return f"AI GM season {season.number}" if season else "AI runs a team"

    def short_title(self, season: Season) -> str:
        rec, end = self.record(season), season.result["playoffs"]
        if end == "champion":
            main = f"AI Went {rec} and Won the Championship"
        elif end == "missed":
            main = f"AI Went {rec} and Missed the Playoffs"
        else:
            main = f"AI Went {rec}, Then {PLAYOFFS[end].title().replace(' In ', ' in ').replace(' The ', ' the ')}"
        return f"{main} | {self.name} Season {season.number}"

    def long_title(self, seasons: list[Season]) -> str:
        n = len(seasons)
        titles = sum(s.result["playoffs"] == "champion" for s in seasons)
        years = f"{n} Season{'s' if n != 1 else ''}"
        if titles:
            end = f"and Won {titles} Championship{'s' if titles > 1 else ''}"
        else:
            best = max(seasons, key=lambda s: (ORDER.index(s.result["playoffs"]), s.result["wins"]))
            end = f"(Best Year: {self.record(best)})"
        return f"AI Ran a {self.noun} Team for {years} {end} | {self.name}"

    # ---- pictures ----

    def card(self, event: Event):
        if event.type == "game" and _score(event):
            return ("score", _score(event))
        return None

    def mood(self, event: Event) -> str:
        if not event.mood and event.type == "game" and (score := _score(event)):
            ours, theirs = score[0][1], score[1][1]
            return "happy" if ours > theirs else "sad" if ours < theirs else "shocked"
        return super().mood(event)

    def scene(self, event: Event) -> str:
        if event.type == "game" and _score(event):
            return {"happy": self.win_scene, "sad": self.loss_scene}.get(self.mood(event), "lineup")
        scene = super().scene(event)
        return scene if fits(scene, self.sport) else "talk"

    def event_lines(self, event: Event) -> list[Line]:
        lines = super().event_lines(event)
        if event.type == "game" and (score := _score(event)):
            said = f"{score[0][0]} {score[0][1]}, {score[1][0]} {score[1][1]}."
            lines.insert(1, Line("scoreboard", said, score=score, note="Final", mood=self.mood(event)))
        return lines

    def ending(self, season: Season) -> Line:
        end = season.result["playoffs"]
        scene = "trophy" if end == "champion" else "win" if end == "final" else "lose"
        return Line(scene, f"{season.team} finished {self.spoken_outcome(season)}.", label=self.record(season))

    def stats(self, season: Season) -> list[tuple[str, str]]:
        finish = PLAYOFFS[season.result["playoffs"]]
        return [("Record", self.record(season)), ("Finish", finish[0].upper() + finish[1:])]

    def result_beat(self, season: Season) -> Beat:
        finish = PLAYOFFS[season.result["playoffs"]]
        return Beat(
            "SEASON RESULT",
            f"{season.team}: {self.record(season)}",
            season.summary or f"The AI {finish}.",
            card=("stats", self.stats(season)),
            importance=10,
            say=f"{season.team} finished {self.spoken_outcome(season)}. {season.summary}".strip(),
        )


def sport_scenes(sport: str) -> list[str]:
    """Scenes made for this sport alone."""
    return [name for name, s in SCENES.items() if s.sports == (sport,)]


def _count(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


PLURALS = {"ties": ("tie", "ties"), "otl": ("overtime loss", "overtime losses")}


def _plural(name: str, n: int) -> str:
    one, many = PLURALS.get(name, (name, name))
    return one if n == 1 else many


def _score(event: Event) -> list[tuple[str, int]] | None:
    raw = event.data.get("score")
    if not isinstance(raw, list) or len(raw) != 2:
        return None
    out = []
    for side in raw:
        if not (isinstance(side, list) and len(side) == 2 and isinstance(side[0], str) and _count(side[1])):
            return None
        out.append((side[0], side[1]))
    return out
