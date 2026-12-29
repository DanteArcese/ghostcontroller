"""Pokémon LeafGreen as a hardcore Nuzlocke, played by an AI in the mGBA emulator."""

from ..report import Event, Season
from ..script import TYPES, Line
from . import Beat, Game
from ._zengm import _count, _score

# result.milestone -> the event a report about it needs, and what that event has to say
MILESTONES = {
    "gym": ("gym_win", "leader"),
    "loss": ("loss", "pokemon"),
    "elite_four": ("elite_four", "leader"),
    "champion": ("champion", None),
    "wiped_out": ("wiped_out", None),
    "other": (None, None),
}


class PokemonLeafGreen(Game):
    """Each "season" of this series is one milestone: a gym, a lost Pokémon, the Elite Four."""

    key = "pokemon_leafgreen"
    name = "Pokémon LeafGreen"
    sport = "pokemon"
    unit = "part"
    tags = ["pokemon leafgreen", "pokemon nuzlocke", "hardcore nuzlocke", "ai plays pokemon", "nuzlocke", "pokemon", "ai plays games"]
    event_tags = {
        "start": "THE RUN BEGINS",
        "catch": "NEW TEAMMATE",
        "evolve": "EVOLVED",
        "gym_win": "GYM BADGE",
        "loss": "GONE FOR GOOD",
        "elite_four": "ELITE FOUR",
        "champion": "CHAMPION",
        "wiped_out": "RUN OVER",
        "battle": "BATTLE",
        "close_call": "CLOSE CALL",
        "plan": "THE PLAN",
        "lesson": "WHAT IT LEARNED",
    }
    scenes = {
        "start": "wild",
        "catch": "caught",
        "evolve": "evolve",
        "gym_win": "badge",
        "loss": "faint",
        "elite_four": "elite",
        "champion": "trophy",
        "wiped_out": "lose",
        "battle": "battle",
        "close_call": "attack",
        "plan": "team",
        "lesson": "talk",
    }
    moods = {
        "start": "bold",
        "catch": "happy",
        "evolve": "happy",
        "gym_win": "happy",
        "loss": "sad",
        "elite_four": "bold",
        "champion": "happy",
        "wiped_out": "sad",
        "close_call": "sad",
        "plan": "bold",
        "lesson": "smug",
    }
    spoken = {"HP": "H P", "PP": "P P"}

    # ---- checks ----

    def problems(self, season: Season) -> list[str]:
        r, out = season.result, []
        if not (isinstance(r.get("text"), str) and r["text"].strip()):
            out.append('result.text should say what the milestone is, such as "beat the first gym leader"')
        for name in ("badges", "alive", "lost"):
            if not _count(r.get(name)):
                out.append(f"result.{name} should be a whole number")
        if _count(r.get("badges")) and r["badges"] > 8:
            out.append("result.badges can't be more than 8")
        milestone = r.get("milestone")
        if not isinstance(milestone, str) or milestone not in MILESTONES:
            out.append(f"result.milestone should be one of: {', '.join(MILESTONES)}")
        else:
            event = MILESTONES[milestone][0]
            if event and not any(e.type == event for e in season.events):
                out.append(f"result.milestone is {milestone}, but there is no {event} event")
            if milestone == "wiped_out" and r.get("alive"):
                out.append("result.alive should be 0 when the run is wiped out")
            if milestone == "loss" and r.get("lost") == 0:
                out.append("result.lost should count the Pokémon that was lost")
        for i, e in enumerate(season.events, 1):
            for event, need in MILESTONES.values():
                if e.type != event or not need:
                    continue
                if need == "leader" and not _text(e.data.get("leader")):
                    out.append(f"event {i}: data.leader should name who was beaten")
                if need == "pokemon" and not _name(e, "pokemon"):
                    out.append(f"event {i}: data.pokemon.name should say who was lost")
            for who in ("pokemon", "foe"):
                kind = (e.data.get(who) or {}).get("type") if isinstance(e.data.get(who), dict) else None
                if kind is not None and kind not in TYPES:
                    out.append(f"event {i}: data.{who}.type should be one of: {', '.join(TYPES)}")
            if "score" in e.data and not _score(e):
                out.append(f'event {i}: data.score should look like [["Ghost", 3], ["Brock", 0]]')
        return out

    # ---- words ----

    def big_text(self, season: Season) -> str:
        r = season.result
        words = {
            "gym": f"Badge {r['badges']}",
            "loss": "R.I.P.",
            "elite_four": "Elite Four",
            "champion": "Champion",
            "wiped_out": "Run over",
        }
        return str(r.get("big") or words.get(r["milestone"]) or f"Part {season.number}")

    def intro(self, season: Season) -> str:
        return "AI plays a hardcore Nuzlocke"

    def thumb_line(self, season: Season | None) -> str:
        return "AI Pokémon Nuzlocke"

    def short_title(self, season: Season) -> str:
        text = self.outcome(season).strip()
        return f"{text[:1].upper()}{text[1:]} | AI Plays a Pokémon Nuzlocke, Part {season.number}"

    def long_title(self, seasons: list[Season]) -> str:
        end = {"champion": "and Won", "wiped_out": "Until Every Pokémon Was Gone"}.get(seasons[-1].result["milestone"], "")
        return f"AI Plays a Hardcore Pokémon LeafGreen Nuzlocke {end}".strip()

    def stats(self, season: Season) -> list[tuple[str, str]]:
        r = season.result
        return [("Badges", f"{r['badges']} of 8"), ("Pokémon alive", str(r["alive"])), ("Lost for good", str(r["lost"]))]

    def result_beat(self, season: Season) -> Beat:
        text = self.outcome(season).strip()
        return Beat("THE RUN SO FAR", text[:1].upper() + text[1:], season.summary, card=("stats", self.stats(season)), importance=10)

    # ---- pictures ----

    def card(self, event: Event):
        score = _score(event)
        return ("score", score) if score else None

    def mood(self, event: Event) -> str:
        if not event.mood and event.type == "battle" and (score := _score(event)):
            ours, theirs = score[0][1], score[1][1]
            return "happy" if ours > theirs else "sad" if ours < theirs else "shocked"
        return super().mood(event)

    def scene(self, event: Event) -> str:
        if event.type == "battle" and _score(event):
            return "battle" if self.mood(event) == "shocked" else "attack"
        return super().scene(event)

    def event_lines(self, event: Event) -> list[Line]:
        lines = super().event_lines(event)
        lines[0].type, lines[0].foe = _type(event, "pokemon"), _type(event, "foe")
        if score := _score(event):
            said = f"{score[0][0]} {score[0][1]}, {score[1][0]} {score[1][1]}."
            lines.insert(1, Line("scoreboard", said, score=score, note="Pokémon left", mood=self.mood(event)))
        return lines

    def ending(self, season: Season) -> Line:
        r = season.result
        event = MILESTONES[r["milestone"]][0]
        about = [e for e in season.events if e.type == event]
        scene = {"gym": "badge", "loss": "faint", "elite_four": "elite", "champion": "trophy", "wiped_out": "lose"}.get(r["milestone"], "team")
        said = f"{r['badges']} badge{'s' if r['badges'] != 1 else ''}, {r['alive']} alive, {r['lost']} gone for good."
        return Line(
            scene,
            said,
            label=self.big_text(season),
            mood="sad" if scene in ("faint", "lose") else "happy",
            type=_type(about[-1], "pokemon") if about else "",
        )


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _name(event: Event, who: str) -> bool:
    mon = event.data.get(who)
    return isinstance(mon, dict) and _text(mon.get("name"))


def _type(event: Event, who: str) -> str:
    mon = event.data.get(who)
    return mon.get("type") or "" if isinstance(mon, dict) else ""


GAME = PokemonLeafGreen()
