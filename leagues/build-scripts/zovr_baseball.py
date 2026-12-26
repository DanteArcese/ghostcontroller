"""Python port of ZenGM baseball player ovr and team ovr (approximate depth)."""
CW = {
    "powerPitcher": (["ppw"], [1]),
    "finessePitcher": (["ctl", "mov"], [1, 1]),
    "workhorsePitcher": (["endu"], [1]),
    "outfieldRange": (["spd", "fly", "hgt"], [1, 0.2, 0.1]),
    "infieldRange": (["spd", "gnd", "hgt"], [1, 0.2, 0.2]),
    "firstBaseDefense": (["hgt", "gnd"], [2, 1]),
    "catcherDefense": (["cat"], [1]),
    "groundBallDefense": (["gnd", "spd"], [1, 0.2]),
    "flyBallDefense": (["fly", "spd"], [1, 0.2]),
    "arm": (["thr"], [1]),
    "powerHitter": (["hpw"], [1]),
    "contactHitter": (["con", "hpw"], [1, 0.2]),
    "eye": (["eye"], [1]),
    "speed": (["spd"], [1]),
}
DEF = {
    "SP": {"powerPitcher": 1, "finessePitcher": 2, "workhorsePitcher": 1},
    "RP": {"powerPitcher": 1, "finessePitcher": 2},
    "C": {"catcherDefense": 2, "arm": 1},
    "1B": {"firstBaseDefense": 2, "infieldRange": 0.5, "groundBallDefense": 1, "arm": 0.5},
    "2B": {"infieldRange": 1, "groundBallDefense": 2, "arm": 1},
    "3B": {"infieldRange": 0.5, "groundBallDefense": 2, "arm": 2},
    "SS": {"infieldRange": 2, "groundBallDefense": 2, "arm": 2},
    "LF": {"outfieldRange": 2, "flyBallDefense": 2, "arm": 1},
    "CF": {"outfieldRange": 4, "flyBallDefense": 3, "arm": 1},
    "RF": {"outfieldRange": 2, "flyBallDefense": 2, "arm": 2},
    "DH": {},
}
OFF = {"powerHitter": 1, "contactHitter": 1, "eye": 1, "speed": 0.2}


def comp(r, key):
    ks, ws = CW[key]
    num = sum(r[k] * w for k, w in zip(ks, ws))
    den = sum(100 * w for w in ws)
    return max(0.0, min(1.0, num / den))


def score(r, info):
    if not info:
        return 0.0
    s = sum(c * comp(r, k) for k, c in info.items())
    return s / sum(info.values())


def ovr(r, pos):
    off = 0 if pos in ("SP", "RP") else score(r, OFF)
    de = score(r, DEF[pos])
    if pos == "RP":
        x = 0.9 * de
    elif pos == "SP":
        x = de
    elif pos == "DH":
        x = 0.7 * off
    elif pos == "SS":
        x = 0.7 * off + 0.315 * de
    elif pos == "C":
        x = 0.7 * off + 0.375 * de
    elif pos in ("CF", "3B", "2B"):
        x = 0.7 * off + 0.05 + 0.2 * de
    elif pos == "1B":
        x = 0.7 * off + 0.04 + 0.2 * de
    elif pos == "LF":
        x = 0.7 * off + 0.0975 + 0.1 * de
    else:
        x = 0.7 * off + 0.1 + 0.1 * de
    x *= 100
    if pos in ("SP", "RP"):
        x = -10 + x * 100 / 80
    else:
        x = -20 + x * 100 / 60
    if pos in ("LF", "RF") and x < 50:
        x -= 2
    return max(0, min(100, round(x)))


S2 = 0.005
W = {"SP": [1, 1, 1, .9, .8], "RP": [.8, .8, .7, .7, .6], "C": [1], "1B": [1], "2B": [1], "3B": [1],
     "SS": [1], "LF": [1], "CF": [1], "RF": [1], "DH": [1]}
FIELD = ["C", "SS", "2B", "CF", "3B", "RF", "LF", "1B"]


def team_mov(ratings_list, dh=False):
    """ratings_list: list of rating dicts (with 'pos'). Greedy depth. Returns predicted MOV (runs/game)."""
    pitchers = [r for r in ratings_list if r["pos"] in ("SP", "RP")]
    hitters = [r for r in ratings_list if r["pos"] not in ("SP", "RP")]
    tot = 0.0
    sp = sorted(pitchers, key=lambda r: -ovr(r, "SP"))
    tot += sum(w * ovr(r, "SP") for w, r in zip(W["SP"], sp[:5]))
    rest = sorted(sp[5:], key=lambda r: -ovr(r, "RP"))
    tot += sum(w * ovr(r, "RP") for w, r in zip(W["RP"], rest[:5]))
    used = set()
    for pos in FIELD:
        cands = [(ovr(r, pos) + (3 if r["pos"] == pos else -8), i) for i, r in enumerate(hitters) if i not in used]
        if not cands:
            continue
        _, i = max(cands)
        used.add(i)
        tot += ovr(hitters[i], pos)
    if dh:
        cands = [(ovr(r, "DH"), i) for i, r in enumerate(hitters) if i not in used]
        if cands:
            tot += max(cands)[0]
    else:
        tot += 0  # no DH slot
    return -4.7 + S2 * tot


def team_rating(mov):
    return round(mov * 100 / 1.8 + 50)
