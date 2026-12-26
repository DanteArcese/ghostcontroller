"""ZenGM Baseball (https://baseball.zengm.com)."""

from ._zengm import ZenGM


class ZenGMBaseball(ZenGM):
    key = "zengm_baseball"
    name = "ZenGM Baseball"
    link = "https://baseball.zengm.com"
    sport = "baseball"
    noun = "Baseball"
    tags = ["zengm baseball", "baseball gm", "ai plays baseball", "ai plays games", "zengm", "mlb", "sports simulation", "gm mode"]
    win_scene = "homer"
    loss_scene = "strikeout"
    extra = ("ties",)
    spoken = {
        "SP": "starting pitcher",
        "RP": "relief pitcher",
        "SPs": "starting pitchers",
        "1B": "first baseman",
        "2B": "second baseman",
        "3B": "third baseman",
        "SS": "shortstop",
        "LF": "left fielder",
        "CF": "center fielder",
        "RF": "right fielder",
        "DH": "designated hitter",
        "ERA": "E R A",
        "RBI": "R B I",
        "RBIs": "R B Is",
        "HR": "home runs",
    }


GAME = ZenGMBaseball()
