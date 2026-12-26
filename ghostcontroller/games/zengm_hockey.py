"""ZenGM Hockey (https://hockey.zengm.com)."""

from ..report import Season
from ._zengm import ZenGM, _count


class ZenGMHockey(ZenGM):
    key = "zengm_hockey"
    name = "ZenGM Hockey"
    link = "https://hockey.zengm.com"
    sport = "hockey"
    noun = "Hockey"
    tags = ["zengm hockey", "hockey gm", "ai plays hockey", "ai plays games", "zengm", "nhl", "sports simulation", "gm mode"]
    win_scene = "goal"
    loss_scene = "goal"  # with mood sad: the rival scores
    extra = ("ties", "otl")
    spoken = {
        "LW": "left wing",
        "RW": "right wing",
        "GAA": "goals against average",
        "OTL": "overtime losses",
        "OT": "overtime",
    }

    def problems(self, season: Season) -> list[str]:
        out = super().problems(season)
        if "points" in season.result and not _count(season.result["points"]):
            out.append("result.points should be a whole number")
        return out

    def stats(self, season: Season) -> list[tuple[str, str]]:
        out = super().stats(season)
        if "points" in season.result:
            out.insert(1, ("Points", str(season.result["points"])))
        return out


GAME = ZenGMHockey()
