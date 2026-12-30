"""Minecraft Java Edition, hardcore, played by the bot in minecraftbot/."""

from ..report import Season
from . import Game


class Minecraft(Game):
    """Each "season" of this series is one milestone, such as the first night survived."""

    key = "minecraft"
    name = "Minecraft"
    link = "https://www.minecraft.net"
    sport = "minecraft"
    needs_script = True  # the bot's own reports only say what happened, so they all sound the same
    tags = ["ai plays minecraft", "ai learns minecraft", "minecraft", "minecraft hardcore", "minecraft bot", "ai plays games"]
    event_tags = {
        "death": "DEAD",
        "night": "NIGHT SURVIVED",
        "ender_eye": "ENDER EYE",
        "the_end": "THE END",
        "record": "NEW RECORD",
        "count": "DEATHS",
        "lesson": "WHAT IT LEARNED",
    }
    scenes = {
        "death": "respawn",
        "night": "hideout",
        "stone": "mine",
        "iron": "craft",
        "diamonds": "mine",
        "nether": "portal",
        "ender_eye": "celebrate",
        "stronghold": "portal",
        "the_end": "portal",
        "dragon": "dragon",
        "record": "celebrate",
        "count": "respawn",
        "lesson": "talk",
    }
    moods = {"death": "shocked", "night": "bold", "diamonds": "shocked", "dragon": "happy", "lesson": "worried"}

    def problems(self, season: Season) -> list[str]:
        text = season.result.get("text")
        return [] if isinstance(text, str) and text.strip() else ['result.text should say what the milestone is, such as "found diamonds"']

    def big_text(self, season: Season) -> str:
        return str(season.result.get("big") or f"PART {season.number}")

    def intro(self, season: Season) -> str:
        return "AI learns Minecraft from nothing"

    def thumb_line(self, season: Season | None) -> str:
        return "AI learns Minecraft"

    def short_title(self, season: Season) -> str:
        text = self.outcome(season)
        return f"AI Learns Minecraft, Part {season.number}: {text[:1].upper()}{text[1:]}"

    def long_title(self, seasons: list[Season]) -> str:
        return "AI Learns Minecraft From Nothing (Full Series)"


GAME = Minecraft()
