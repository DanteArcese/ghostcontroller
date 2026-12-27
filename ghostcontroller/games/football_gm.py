"""Football GM (https://football-gm.com)."""

from ..report import Event, Season
from ..script import Line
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


class FootballGM(Game):
    key = "football_gm"
    name = "Football GM"
    link = "https://football-gm.com"
    tags = ["football gm", "ai plays football gm", "ai plays games", "zengm", "sports simulation", "gm mode"]
    event_tags = {
        "plan": "THE PLAN",
        "trade": "TRADE",
        "signing": "FREE AGENCY",
        "release": "CUT",
        "draft_pick": "DRAFT PICK",
        "re_sign": "NEW CONTRACT",
        "game": "GAME DAY",
        "standings": "STANDINGS",
        "fired": "FIRED",
    }

    scenes = {
        "plan": "team",
        "trade": "trade",
        "signing": "signing",
        "release": "goodbye",
        "draft_pick": "draft",
        "draft": "draft",
        "injury": "injury",
        "roster": "team",
        "re_sign": "signing",
        "game": "lineup",
        "standings": "scoreboard",
        "fired": "fired",
    }
    moods = {"plan": "bold", "trade": "smug", "signing": "happy", "release": "worried", "draft_pick": "happy", "fired": "sad"}
    spoken = {
        "QB": "quarterback",
        "RB": "running back",
        "WR": "wide receiver",
        "TE": "tight end",
        "OL": "offensive lineman",
        "DL": "defensive lineman",
        "LB": "linebacker",
        "CB": "cornerback",
        "QBs": "quarterbacks",
        "RBs": "running backs",
        "WRs": "wide receivers",
    }

    def problems(self, season: Season) -> list[str]:
        out = []
        for name in ("wins", "losses"):
            value = season.result.get(name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                out.append(f"result.{name} should be a whole number")
        if not isinstance(season.result.get("ties", 0), int):
            out.append("result.ties should be a whole number")
        if season.result.get("playoffs") not in PLAYOFFS:
            out.append(f"result.playoffs should be one of: {', '.join(PLAYOFFS)}")
        for i, e in enumerate(season.events, 1):
            if e.type == "game" and "score" in e.data and not _score(e):
                out.append(f'event {i}: data.score should look like [["Atlanta", 24], ["Dallas", 17]]')
        return out

    def record(self, season: Season) -> str:
        r = season.result
        return f"{r['wins']}-{r['losses']}" + (f"-{r['ties']}" if r.get("ties") else "")

    def outcome(self, season: Season) -> str:
        return f"{self.record(season)}, {PLAYOFFS[season.result['playoffs']]}"

    def spoken_outcome(self, season: Season) -> str:
        r = season.result
        ties = f", with {r['ties']} tie{'s' if r['ties'] != 1 else ''}" if r.get("ties") else ""
        return f"{r['wins']} and {r['losses']}{ties}, {PLAYOFFS[r['playoffs']]}"

    def big_text(self, season: Season) -> str:
        return "CHAMPIONS" if season.result["playoffs"] == "champion" else self.record(season)

    def intro(self, season: Season) -> str:
        return f"AI runs the {season.team}"

    def thumb_line(self, season: Season | None) -> str:
        return f"AI GM season {season.number}" if season else "AI runs a team"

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
            return {"happy": "celebrate", "sad": "tackle"}.get(self.mood(event), "lineup")
        return super().scene(event)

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

    def result_beat(self, season: Season) -> Beat:
        finish = PLAYOFFS[season.result["playoffs"]]
        return Beat(
            "SEASON RESULT",
            f"{season.team}: {self.record(season)}",
            season.summary or f"The AI {finish}.",
            card=("stats", [("Record", self.record(season)), ("Finish", finish[0].upper() + finish[1:])]),
            importance=10,
            say=f"{season.team} finished {self.spoken_outcome(season)}. {season.summary}".strip(),
        )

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
        return f"AI Ran a Football Team for {years} {end} | {self.name}"


def _score(event: Event) -> list[tuple[str, int]] | None:
    raw = event.data.get("score")
    if not isinstance(raw, list) or len(raw) != 2:
        return None
    out = []
    for side in raw:
        if not (isinstance(side, list) and len(side) == 2 and isinstance(side[0], str) and isinstance(side[1], int)):
            return None
        out.append((side[0], side[1]))
    return out


GAME = FootballGM()
