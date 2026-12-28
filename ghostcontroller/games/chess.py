"""Rated chess on Lichess (https://lichess.org), played by the bot in chessbot/."""

from ..report import Season
from . import Game


class Chess(Game):
    """Each "season" of this series is one milestone, such as the first win."""

    key = "chess"
    name = "Chess"
    link = "https://lichess.org"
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
    scenes = {"first_game": "rival", "win": "celebrate", "draw": "talk", "upset": "crush", "rating": "talk", "count": "team", "lesson": "talk"}
    moods = {"win": "happy", "upset": "shocked", "lesson": "smug", "first_game": "bold"}

    def problems(self, season: Season) -> list[str]:
        text = season.result.get("text")
        return [] if isinstance(text, str) and text.strip() else ['result.text should say what the milestone is, such as "first win"']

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
