"""Rated chess on Lichess (https://lichess.org), played by the bot in chessbot/."""

from ..report import Event, Season
from ..script import MOODS, SCENES, Line, fits
from . import Beat, Game


class Chess(Game):
    """Each "season" of this series is one milestone, such as the first win."""

    key = "chess"
    name = "Chess"
    link = "https://lichess.org"
    sport = "chess"
    needs_script = True  # the bot writes these reports, and it can't write a story
    tags = ["ai plays chess", "ai learns chess", "chess", "lichess", "chess bot", "ai plays games"]
    event_tags = {
        "first_game": "GAME 1",
        "win": "WIN",
        "draw": "DRAW",
        "upset": "UPSET",
        "rating": "RATING",
        "count": "GAMES PLAYED",
        "lesson": "WHAT IT LEARNED",
    }
    scenes = {"first_game": "rival", "win": "celebrate", "draw": "handshake", "upset": "crush", "rating": "talk", "count": "team", "lesson": "talk"}
    moods = {"win": "happy", "upset": "shocked", "lesson": "smug", "first_game": "bold"}

    win_scenes = {"mate": "checkmate", "outoftime": "clock"}  # how a won game ended -> cartoon scene

    def scene(self, event: Event) -> str:
        ending = self.win_scenes.get(str(event.data.get("ending"))) if event.type == "win" else None
        return ending or super().scene(event)

    def problems(self, season: Season) -> list[str]:
        out = []
        text = season.result.get("text")
        if not isinstance(text, str) or not text.strip():
            out.append('result.text should say what the milestone is, such as "first win"')
        if (end := season.result.get("ending")) is not None:
            if not isinstance(end, dict) or not isinstance(end.get("say"), str) or not end["say"].strip():
                out.append("result.ending needs a say, the last line of the Short")
            elif end.get("scene") not in SCENES or not fits(end["scene"], self.sport):
                out.append("result.ending.scene should be a scene that works for chess")
            elif end.get("mood", "") not in ("", *MOODS):
                out.append(f"result.ending.mood should be one of: {', '.join(MOODS)}")
        return out

    def ending(self, season: Season) -> Line:
        end = season.result.get("ending")
        if not end:
            return super().ending(season)
        return Line(end["scene"], end["say"], label=self.big_text(season), mood=end.get("mood", ""))

    def result_beat(self, season: Season) -> Beat:
        beat = super().result_beat(season)
        if not beat.why and (end := season.result.get("ending")):
            beat.why = end["say"].replace("*", "")
        return beat

    def big_text(self, season: Season) -> str:
        return str(season.result.get("big") or f"PART {season.number}")

    def intro(self, season: Season) -> str:
        return "AI learns chess from nothing"

    def thumb_line(self, season: Season | None) -> str:
        return "AI learns chess"

    def short_title(self, season: Season) -> str:
        text = self.outcome(season)
        return f"AI Learns Chess, Part {season.number}: {text[:1].upper()}{text[1:]}"

    def long_title(self, seasons: list[Season]) -> str:
        return "AI Learns Chess From Nothing (Full Series)"


GAME = Chess()
