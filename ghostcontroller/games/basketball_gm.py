"""Basketball GM (https://basketball-gm.com)."""

from ._zengm import ZenGM


class BasketballGM(ZenGM):
    key = "basketball_gm"
    name = "Basketball GM"
    link = "https://basketball-gm.com"
    sport = "basketball"
    noun = "Basketball"
    tags = ["basketball gm", "ai plays basketball gm", "ai plays games", "zengm", "nba", "sports simulation", "gm mode"]
    win_scene = "dunk"
    counts = ("wins", "losses")
    extra = ()
    spoken = {
        "PG": "point guard",
        "SG": "shooting guard",
        "SF": "small forward",
        "PF": "power forward",
        "PGs": "point guards",
        "PPG": "points per game",
        "RPG": "rebounds per game",
        "APG": "assists per game",
    }


GAME = BasketballGM()
