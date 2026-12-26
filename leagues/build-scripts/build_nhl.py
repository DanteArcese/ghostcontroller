"""Build a ZenGM Hockey league file that starts in the 1967-68 preseason (ZenGM season
1968) with the real 12 NHL teams, real 1967-68 rosters, real past stats, real future
players as draft prospects (through the 2017-18 debut class), and scheduled events for
real expansions, relocations, renames, the 1979 WHA merger, the Barons/North Stars
merger, realignments and rule changes through 2025-26.

Data: Hockey Databank (Open Data Commons license with attribution; see report).
Usage: python3 -I build_nhl.py <hdb_dir> <out.json> [params.json]
"""
import json
import math
import sys

import numpy as np
import pandas as pd

D = sys.argv[1].rstrip("/") + "/"
OUT = sys.argv[2]
PARAMS = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else {}

START_Y = 1967  # databank year (1967 = 1967-68)
LAST_DATA_Y = 2017
LAST_SEASON = 2026  # ZenGM season label of 2025-26
Z = lambda y: y + 1  # databank year -> ZenGM season

P = {
    "k": 10.0,  # rating points per z
    "glk": [74, 7.0],  # goalie mean and points per z
    "shrink_k": 1.0,
    "prospect_k": 3.0,
    "quick": 0,
    "max_roster": 26,
    "team_w": 0.0,  # z added per z of the team's goal difference per game
    "base_shift": 0.0,
}
P.update(PARAMS)
K = P["k"]

M = pd.read_csv(D + "Master.csv")
S = pd.read_csv(D + "Scoring.csv")
G = pd.read_csv(D + "Goalies.csv")
T = pd.read_csv(D + "Teams.csv")
M = M[M.playerID.notna()]
S = S[S.lgID == "NHL"].copy()
G = G[G.lgID == "NHL"].copy()
T = T[T.lgID == "NHL"].copy()
for c in ["GP", "G", "A", "Pts", "PIM", "+/-", "PPG", "PPA", "SHG", "SHA", "GWG", "SOG"]:
    S[c] = pd.to_numeric(S[c], errors="coerce")
for c in ["GP", "Min", "W", "L", "T/OL", "SHO", "GA", "SA"]:
    G[c] = pd.to_numeric(G[c], errors="coerce")

# ---------------------------------------------------------------- franchises
mod = T[T.year >= START_Y]
first_y = mod.groupby("franchID").year.min().to_dict()
first_y["SEA"] = 2021  # Seattle Kraken, 2021-22
FR = sorted(first_y)
active0 = [f for f in FR if first_y[f] <= START_Y]
FULLNAME = {}
for r in mod.itertuples():
    FULLNAME[(r.franchID, r.year)] = r.name


def fullname(f, y):
    if f == "SEA":
        return "Seattle Kraken"
    if f == "ARI" and y >= 2025:
        return "Utah Mammoth"
    if f == "ARI" and y == 2024:
        return "Utah Hockey Club"
    if (f, y) in FULLNAME:
        return FULLNAME[(f, y)]
    ys = [yy for (ff, yy) in FULLNAME if ff == f and yy <= y]
    return FULLNAME[(f, max(ys))]


SPLIT = {
    "Mighty Ducks of Anaheim": ("Anaheim", "Mighty Ducks"),
    "Utah Hockey Club": ("Utah", "Hockey Club"),
    "Vegas Golden Knights": ("Vegas", "Golden Knights"),
    "California Golden Seals": ("California", "Golden Seals"),
}
MULTI_NAME = ["Red Wings", "Maple Leafs", "Black Hawks", "North Stars", "Blue Jackets"]
MULTI_REGION = ["New York", "Los Angeles", "St. Louis", "New Jersey", "San Jose", "Tampa Bay", "Kansas City"]
ABBR = {"Utah Hockey Club": "UTA", "Utah Mammoth": "UTA", "Seattle Kraken": "SEA"}


def team_name(f, y, tmid=None):
    full = fullname(f, y)
    if full in SPLIT:
        region, name = SPLIT[full]
    else:
        region = name = None
        for m in MULTI_NAME:
            if full.endswith(" " + m):
                region, name = full[: -len(m) - 1], m
        if region is None:
            for m in MULTI_REGION:
                if full.startswith(m + " "):
                    region, name = m, full[len(m) + 1:]
        if region is None:
            parts = full.split(" ")
            region, name = " ".join(parts[:-1]), parts[-1]
    if tmid is None:
        rows = mod[(mod.franchID == f) & (mod.year == y)]
        tmid = rows.tmID.iloc[0] if len(rows) else None
    ab = ABBR.get(full, tmid or f)
    ab = {"CLF": "CGS", "ATF": "AFL", "CBS": "CBJ", "AND": "ANA", "FLO": "FLA", "NAS": "NSH",
          "WAS": "WSH", "CAL": "CGY", "LAK": "LAK", "VEG": "VGK", "SJS": "SJS", "TBL": "TBL",
          "PHO": "PHX", "COR": "CLR", "ATL": "ATL"}.get(ab, ab)
    return region, name, ab


FR.sort(key=lambda f: (first_y[f] > START_Y, first_y[f], team_name(f, max(first_y[f], START_Y))[0]))
TID = {f: i for i, f in enumerate(FR)}

COLORS = {
    "BOS": ["#000000", "#FFB81C", "#FFFFFF"], "CHI": ["#CF0A2C", "#000000", "#FFFFFF"],
    "DET": ["#CE1126", "#FFFFFF", "#000000"], "MTL": ["#AF1E2D", "#192168", "#FFFFFF"],
    "NYR": ["#0038A8", "#CE1126", "#FFFFFF"], "TOR": ["#00205B", "#FFFFFF", "#000000"],
    "LAK": ["#572A84", "#FFB81C", "#FFFFFF"], "DAL": ["#006847", "#FFFFFF", "#000000"],
    "CLE": ["#00754A", "#FFC72C", "#FFFFFF"], "PHI": ["#F74902", "#000000", "#FFFFFF"],
    "PIT": ["#000000", "#FCB514", "#FFFFFF"], "STL": ["#002F87", "#FCB514", "#FFFFFF"],
    "BUF": ["#003087", "#FFB81C", "#FFFFFF"], "VAN": ["#00205B", "#00843D", "#FFFFFF"],
    "CAL": ["#C8102E", "#F1BE48", "#FFFFFF"], "NYI": ["#00539B", "#F47D30", "#FFFFFF"],
    "NJD": ["#CE1126", "#000000", "#FFFFFF"], "WAS": ["#C8102E", "#041E42", "#FFFFFF"],
    "ARI": ["#8C2633", "#E2D6B5", "#000000"], "EDM": ["#041E42", "#FF4C00", "#FFFFFF"],
    "CAR": ["#CE1126", "#000000", "#FFFFFF"], "COL": ["#6F263D", "#236192", "#FFFFFF"],
    "SJS": ["#006D75", "#000000", "#FFFFFF"], "OTT": ["#C52032", "#000000", "#C2912C"],
    "TBL": ["#002868", "#FFFFFF", "#000000"], "AND": ["#F47A38", "#B9975B", "#000000"],
    "FLO": ["#041E42", "#C8102E", "#B9975B"], "NAS": ["#FFB81C", "#041E42", "#FFFFFF"],
    "WPG": ["#041E42", "#004C97", "#FFFFFF"], "CBS": ["#002654", "#CE1126", "#FFFFFF"],
    "MIN": ["#154734", "#A6192E", "#FFFFFF"], "VEG": ["#B4975A", "#333F42", "#FFFFFF"],
    "SEA": ["#001628", "#99D9D9", "#FFFFFF"],
}
POP = {"NYR": 20.1, "NYI": 20.1, "NJD": 20.1, "LAK": 13.2, "AND": 13.2, "CHI": 9.5, "TOR": 6.4,
       "DAL": 7.6, "PHI": 6.2, "WAS": 6.3, "FLO": 6.1, "BOS": 4.9, "SJS": 2.0, "DET": 4.3,
       "MTL": 4.3, "MIN": 3.7, "TBL": 3.2, "COL": 3.0, "STL": 2.8, "PIT": 2.4, "CBS": 2.1,
       "VAN": 2.6, "CAL": 1.5, "EDM": 1.4, "OTT": 1.4, "WPG": 0.8, "BUF": 1.1, "NAS": 2.0,
       "CAR": 1.4, "ARI": 4.9, "CLE": 4.7, "VEG": 2.3, "SEA": 4.0}

CONFNAME = {"CC": "Campbell Conference", "WA": "Wales Conference", "EC": "Eastern Conference",
            "WC": "Western Conference"}
DIVNAME = {"ED": "East Division", "WD": "West Division", "AD": "Adams Division", "NO": "Norris Division",
           "PT": "Patrick Division", "SM": "Smythe Division", "AT": "Atlantic Division",
           "ME": "Metropolitan Division", "NE": "Northeast Division", "SE": "Southeast Division",
           "CE": "Central Division", "NW": "Northwest Division", "PC": "Pacific Division"}

# divisions after the databank ends (2018-19 onward), by franchise
POST = {
    2018: None,  # same as 2017-18
    2019: None,
    2020: {"conf": [("EC", "East (2020-21)", ["BOS", "BUF", "NJD", "NYI", "NYR", "PHI", "PIT", "WAS"]),
                    ("EC", "Central (2020-21)", ["CAR", "CHI", "CBS", "DAL", "DET", "FLO", "NAS", "TBL"]),
                    ("WC", "West (2020-21)", ["AND", "ARI", "COL", "LAK", "MIN", "SJS", "STL", "VEG"]),
                    ("WC", "North (2020-21)", ["CAL", "EDM", "MTL", "OTT", "TOR", "VAN", "WPG"])]},
    2021: {"conf": [("EC", "Atlantic Division", ["BOS", "BUF", "DET", "FLO", "MTL", "OTT", "TBL", "TOR"]),
                    ("EC", "Metropolitan Division", ["CAR", "CBS", "NJD", "NYI", "NYR", "PHI", "PIT", "WAS"]),
                    ("WC", "Central Division", ["ARI", "CHI", "COL", "DAL", "MIN", "NAS", "STL", "WPG"]),
                    ("WC", "Pacific Division", ["AND", "CAL", "EDM", "LAK", "SJS", "SEA", "VAN", "VEG"])]},
}


def structure(y):
    """confs, divs, team->did for databank year y (works past the databank too)."""
    if y > LAST_DATA_Y:
        key = max(k for k in POST if k <= y and POST[k] is not None) if any(POST[k] for k in POST if k <= y) else None
        if key is not None:
            spec = POST[key]["conf"]
            confs_order = []
            for c, _, _ in spec:
                if c not in confs_order:
                    confs_order.append(c)
            confs = [{"cid": i, "name": CONFNAME[c]} for i, c in enumerate(confs_order)]
            divs, tdid = [], {}
            for i, (c, dn, fs) in enumerate(spec):
                divs.append({"did": i, "cid": confs_order.index(c), "name": dn})
                for f in fs:
                    tdid[f] = i
            return confs, divs, tdid
        y = LAST_DATA_Y
    while y not in set(mod.year):
        y -= 1
    rows = mod[mod.year == y]
    pairs = []
    for r in rows.itertuples():
        c = None if pd.isna(r.confID) else r.confID
        pairs.append((r.franchID, c, r.divID))
    if all(c is None for _, c, _ in pairs):
        # 1967-74: two divisions, treated as two conferences of one division each
        dl = sorted({d for _, _, d in pairs})
        confs = [{"cid": i, "name": DIVNAME[d]} for i, d in enumerate(dl)]
        divs = [{"did": i, "cid": i, "name": DIVNAME[d]} for i, d in enumerate(dl)]
        return confs, divs, {f: dl.index(d) for f, _, d in pairs}
    corder = sorted({c for _, c, _ in pairs}, key=lambda c: ["WA", "CC", "EC", "WC"].index(c))
    dl = sorted({(c, d) for _, c, d in pairs}, key=lambda x: (corder.index(x[0]), x[1]))
    confs = [{"cid": i, "name": CONFNAME[c]} for i, c in enumerate(corder)]
    divs = [{"did": i, "cid": corder.index(c), "name": DIVNAME[d]} for i, (c, d) in enumerate(dl)]
    return confs, divs, {f: dl.index((c, d)) for f, c, d in pairs}


def members(y):
    """franchises active in databank year y."""
    if y <= LAST_DATA_Y:
        while y not in set(mod.year):
            y -= 1  # 2004-05 lockout: no databank rows
        return mod[mod.year == y].franchID.tolist()
    out = mod[mod.year == LAST_DATA_Y].franchID.tolist()
    if y >= 2021:
        out.append("SEA")
    return out


# ---------------------------------------------------------- per-season z-scores
tg = {(r.year, r.tmID): (r.GF - r.GA) / max(1, r.G) for r in T.itertuples()}
tgsd = {y: float(((g.GF - g.GA) / g.G).std() or 1) for y, g in T.groupby("year")}
tgz = {k: v / tgsd[k[0]] for k, v in tg.items()}
S["isD"] = S.pos.astype(str).str.startswith("D")
S["gpn"] = S.GP.fillna(0)
S["pmr"] = S["+/-"] - S.apply(lambda r: 0.4 * tg.get((r.year, r.tmID), 0) * r.gpn, axis=1)
S["tz"] = S.apply(lambda r: tgz.get((r.year, r.tmID), 0) * r.gpn, axis=1)
sk = S.groupby(["playerID", "year", "isD"]).agg(TZ=("tz", "sum"), GP=("gpn", "sum"), G=("G", "sum"), A=("A", "sum"), PIM=("PIM", "sum"),
                                                 PM=("pmr", "sum"), SOG=("SOG", "sum"), PPG=("PPG", "sum"),
                                                 SOGn=("SOG", "count")).reset_index()
sk = sk[sk.GP > 0]
sk["gpg"] = sk.G / sk.GP
sk["apg"] = sk.A / sk.GP
sk["ppg"] = (sk.G + sk.A) / sk.GP
sk["pimg"] = sk.PIM / sk.GP
sk["pmg"] = sk.PM / sk.GP
sk["sog"] = np.where(sk.SOGn > 0, sk.SOG / sk.GP, np.nan)
sk["shp"] = np.where((sk.SOGn > 0) & (sk.SOG > 0), sk.G / sk.SOG.replace(0, np.nan), np.nan)
season_len = T.groupby("year").G.max().to_dict()
ZS = {}
for (y, isd), g in sk.groupby(["year", "isD"]):
    mn = 0.5 * season_len.get(y, 70)
    reg = g[g.GP >= mn]
    if len(reg) < 8:
        reg = g[g.GP >= 10]
    ZS[(y, isd)] = {k: (float(reg[k].mean()), float(reg[k].std() or 1e-6)) for k in ["gpg", "apg", "ppg", "pimg", "pmg", "sog", "shp"]}
skidx = {}
for r in sk.to_dict("records"):
    skidx.setdefault((r["playerID"], int(r["year"])), []).append(r)

G["Minn"] = G.Min.fillna(0)
G["tz"] = G.apply(lambda r: tgz.get((r.year, r.tmID), 0) * (0 if pd.isna(r.Min) else r.Min), axis=1)
gl = G.groupby(["playerID", "year"]).agg(TZ=("tz", "sum"), GP=("GP", "sum"), Min=("Minn", "sum"), GA=("GA", "sum"), SA=("SA", "sum"),
                                          SAn=("SA", "count"), W=("W", "sum")).reset_index()
gl = gl[gl.Min > 0]
gl["gaa"] = gl.GA * 60 / gl.Min
gl["svp"] = np.where(gl.SAn > 0, 1 - gl.GA / gl.SA.replace(0, np.nan), np.nan)
ZG = {}
for y, g in gl.groupby("year"):
    reg = g[g.Min >= 1200]
    if len(reg) < 5:
        reg = g[g.Min >= 300]
    ZG[y] = {k: (float(reg[k].mean()), float(reg[k].std() or 1e-6)) for k in ["gaa", "svp"]}
glidx = {(r["playerID"], int(r["year"])): r for r in gl.to_dict("records")}


def shrink(v, n, m, prior):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return m
    return (v * n + m * prior) / (n + prior)


def skater_z(r):
    st = ZS[(int(r["year"]), bool(r["isD"]))]
    n = r["GP"]
    z = {}
    for k, prior in [("gpg", 20), ("apg", 20), ("ppg", 15), ("pimg", 15), ("pmg", 40), ("sog", 15), ("shp", 60)]:
        m, s = st[k]
        if math.isnan(m):
            z[k] = 0.0
            continue
        nn = n if k != "shp" else (r["SOG"] if r["SOGn"] else 0)
        if k == "shp":
            prior = 60
        v = shrink(r[k], nn, m, prior * P["shrink_k"])
        z[k] = (v - m) / s
    tz = r["TZ"] / max(1, n)
    for k in z:
        z[k] += P["team_w"] * tz
    return z


def goalie_z(r):
    st = ZG[int(r["year"])]
    mins = r["Min"]
    m, s = st["gaa"]
    zg = -(shrink(r["gaa"], mins, m, 1500 * P["shrink_k"]) - m) / s
    if not math.isnan(st["svp"][0]) and not (isinstance(r["svp"], float) and math.isnan(r["svp"])):
        m2, s2 = st["svp"]
        zs = (shrink(r["svp"], mins, m2, 1500 * P["shrink_k"]) - m2) / s2
        return 0.75 * zs + 0.25 * zg + P["team_w"] * r["TZ"] / max(1, mins)
    return 0.8 * zg + P["team_w"] * r["TZ"] / max(1, mins)


Mi = M.set_index("playerID")


def clamp(x, lo=0, hi=100):
    return int(round(max(lo, min(hi, x))))


def hgt_rating(pid):
    h = Mi.at[pid, "height"] if pid in Mi.index else None
    h = 72 if h is None or pd.isna(h) else float(h)
    return clamp(100 * (h - 62) / 20)


def mpos(pid):
    p = str(Mi.at[pid, "pos"]) if pid in Mi.index else "C"
    p = p.split("/")[0]
    return {"L": "W", "R": "W", "F": "W", "W": "W"}.get(p, p if p in ("C", "D", "G") else "W")


# mean levels so a typical regular has ovr in the mid 50s (ZenGM's average-team level)
BASE = {
    "C": dict(stre=48, spd=55, endu=55, pss=55, wst=50, sst=50, stk=55, oiq=55, chk=45, blk=40, fcf=60, diq=48),
    "W": dict(stre=48, spd=55, endu=55, pss=48, wst=55, sst=55, stk=52, oiq=55, chk=45, blk=40, fcf=30, diq=45),
    "D": dict(stre=58, spd=48, endu=58, pss=48, wst=42, sst=52, stk=42, oiq=45, chk=58, blk=58, fcf=25, diq=58),
}


def skater_ratings(z, pos):
    b = BASE[pos]
    zP, zG, zA, zPIM, zPM, zS, zSh = z["ppg"], z["gpg"], z["apg"], z["pimg"], z["pmg"], z["sog"], z["shp"]
    if pos == "D":
        f = {
            "stre": 0.4 * zPIM + 0.3 * zPM, "spd": 0.3 * zP + 0.1 * zPM, "endu": 0.2 * zP + 0.2 * zPM,
            "pss": 0.7 * zA + 0.2 * zP, "wst": 0.5 * zG + 0.2 * zSh, "sst": 0.5 * zG + 0.3 * zS + 0.2 * zP,
            "stk": 0.5 * zP, "oiq": 0.6 * zP + 0.2 * zPM, "chk": 0.5 * zPIM + 0.3 * zPM,
            "blk": 0.7 * zPM + 0.1 * zP, "fcf": 0.0, "diq": 0.8 * zPM + 0.2 * zP,
        }
    else:
        f = {
            "stre": 0.4 * zPIM + 0.1 * zP, "spd": 0.5 * zP + 0.1 * zPM, "endu": 0.3 * zP,
            "pss": 0.8 * zA + 0.2 * zP, "wst": 0.6 * zG + 0.3 * zSh + 0.1 * zP, "sst": 0.6 * zG + 0.4 * zS,
            "stk": 0.6 * zP + 0.3 * zG, "oiq": 0.7 * zP + 0.2 * zPM, "chk": 0.5 * zPIM + 0.1 * zPM,
            "blk": 0.5 * zPM, "fcf": 0.4 * zP if pos == "C" else 0.1 * zP, "diq": 0.7 * zPM + 0.2 * zP,
        }
    return {k: clamp(b[k] - P["base_shift"] + K * f[k]) for k in b}


def ratings_for(pid, y, pos):
    """Ratings for one databank season, smoothed with y-1 and y+1."""
    r = {"hgt": hgt_rating(pid), "pos": pos}
    if pos == "G":
        acc, wt = 0.0, 0.0
        for yy, w in ((y - 1, 1.0), (y, 3.0), (y + 1, 1.0)):
            g = glidx.get((pid, yy))
            if g is not None and yy in ZG:
                ww = w * min(1.0, g["Min"] / 2000 + 0.05)
                acc += ww * goalie_z(g)
                wt += ww
        zz = acc / wt if wt else -1.0
        base = {"stre": 40, "spd": 40, "endu": 60, "pss": 30, "wst": 20, "sst": 20, "stk": 25, "oiq": 30,
                "chk": 25, "blk": 30, "fcf": 10, "diq": 40}
        r.update(base)
        r["glk"] = clamp(P["glk"][0] - P["base_shift"] + P["glk"][1] * zz)
        return r
    zacc, wt = {}, 0.0
    for yy, w in ((y - 1, 1.0), (y, 3.0), (y + 1, 1.0)):
        for row in skidx.get((pid, yy), []):
            if (int(row["year"]), bool(row["isD"])) not in ZS:
                continue
            ww = w * min(1.0, row["GP"] / 60 + 0.05)
            for k, v in skater_z(row).items():
                zacc[k] = zacc.get(k, 0.0) + ww * v
            wt += ww
    z = {k: v / wt for k, v in zacc.items()} if wt else {k: -1.0 for k in ["ppg", "gpg", "apg", "pimg", "pmg", "sog", "shp"]}
    for k in ["ppg", "gpg", "apg", "pimg", "pmg", "sog", "shp"]:
        z.setdefault(k, 0.0)
    r.update(skater_ratings(z, pos))
    r["glk"] = 10
    return r


# ------------------------------------------------------------------ players
played = {}
for r in sk.itertuples():
    played.setdefault(r.playerID, set()).add(int(r.year))
for r in gl.itertuples():
    played.setdefault(r.playerID, set()).add(int(r.year))

# 1967-68 team = first stint
st_s = S[S.year == START_Y][["playerID", "stint", "tmID", "GP"]]
st_g = G[G.year == START_Y][["playerID", "stint", "tmID", "GP"]]
st = pd.concat([st_s, st_g]).sort_values(["playerID", "stint"])
gp67 = st.groupby("playerID").GP.sum().to_dict()
first = st.drop_duplicates("playerID")
tm2f = {(int(r.year), r.tmID): r.franchID for r in T.itertuples()}
start_team = {r.playerID: TID[tm2f[(START_Y, r.tmID)]] for r in first.itertuples()}
# keep the biggest roles on each team, others become free agents
byteam = {}
for pid, tid in start_team.items():
    byteam.setdefault(tid, []).append(pid)
for tid, pids in byteam.items():
    pids.sort(key=lambda p: -(gp67.get(p, 0) or 0))
    for p in pids[P["max_roster"]:]:
        del start_team[p]

hofset = set(M[M.hofID.notna()].playerID)

stats_by = {}
for r in S.to_dict("records"):
    stats_by.setdefault(r["playerID"], []).append(("s", r))
for r in G.to_dict("records"):
    stats_by.setdefault(r["playerID"], []).append(("g", r))


def i0(v):
    return 0 if v is None or (isinstance(v, float) and math.isnan(v)) else int(v)


def stat_rows(pid):
    rows = {}
    for kind, r in stats_by.get(pid, []):
        y = int(r["year"])
        if y >= START_Y:
            continue
        f = tm2f.get((y, r["tmID"]))
        if f not in TID:
            continue
        key = (y, int(r["stint"]))
        d = rows.setdefault(key, {"season": Z(y), "tid": TID[f], "playoffs": False})
        if kind == "s":
            gp = i0(r["GP"])
            g, a = i0(r["G"]), i0(r["A"])
            ppg, shg, ppa, sha = i0(r["PPG"]), i0(r["SHG"]), i0(r["PPA"]), i0(r["SHA"])
            d.update({"gp": max(d.get("gp", 0), gp), "gpSkater": gp, "evG": g - ppg - shg, "ppG": ppg, "shG": shg,
                      "gwG": i0(r["GWG"]), "evA": a - ppa - sha, "ppA": ppa, "shA": sha, "pim": i0(r["PIM"]),
                      "pm": i0(r["+/-"]), "s": i0(r["SOG"])})
        else:
            gp = i0(r["GP"])
            ga, sa = i0(r["GA"]), i0(r["SA"])
            d.update({"gp": max(d.get("gp", 0), gp), "gpGoalie": gp, "gMin": i0(r["Min"]), "min": i0(r["Min"]),
                      "ga": ga, "gW": i0(r["W"]), "gL": i0(r["L"]), "gT": i0(r["T/OL"])})
            if sa:
                d["sv"] = sa - ga
    return [rows[k] for k in sorted(rows)]


def born(pid):
    r = Mi.loc[pid]
    loc = [x for x in [r.birthCity, r.birthState if r.birthCountry in ("USA", "Canada") else r.birthCountry] if isinstance(x, str) and x]
    by = int(r.birthYear) if not pd.isna(r.birthYear) else int(r.firstNHL) - 21
    return {"year": by, "loc": ", ".join(loc)}


def base_player(pid):
    r = Mi.loc[pid]
    h = 71 if pd.isna(r.height) else int(r.height)
    w = 185 if pd.isna(r.weight) else int(r.weight)
    return {"firstName": str(r.firstName) if isinstance(r.firstName, str) else "", "lastName": str(r.lastName),
            "born": born(pid), "hgt": h, "weight": w, "college": ""}


sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from zovr_hockey import ovr as zovr  # noqa: E402

players = []
n = {"cur": 0, "fa": 0, "ret": 0, "pros": 0}
for pid in Mi.index:
    r = Mi.loc[pid]
    if pd.isna(r.firstNHL):
        continue
    years = sorted(played.get(pid, []))
    if not years:
        continue
    fy, ly = int(r.firstNHL), int(r.lastNHL)
    if P["quick"] and pid not in start_team:
        continue
    pos = mpos(pid)
    p = base_player(pid)
    if fy <= START_Y:
        ry = [y for y in years if y <= START_Y] if ly >= START_Y else [max(y for y in years if y <= START_Y)]
        if ly >= START_Y and START_Y not in ry:
            ry.append(START_Y)
        rl = []
        for y in ry:
            rt = ratings_for(pid, y, pos)
            rt["season"] = Z(y)
            rl.append(rt)
        for rt in rl[:-1]:
            o = zovr(rt, pos)
            rt["ovr"] = o
            rt["pot"] = o
        p["ratings"] = rl
        p["pos"] = pos
        p["stats"] = stat_rows(pid)
        p["draft"] = {"year": Z(fy) - 1, "round": 0, "pick": 0, "tid": -1, "originalTid": -1}
        if ly < START_Y:
            p["tid"] = -3
            p["retiredYear"] = Z(ly)
            if pid in hofset:
                p["hof"] = True
            n["ret"] += 1
        elif pid in start_team:
            p["tid"] = start_team[pid]
            n["cur"] += 1
        else:
            p["tid"] = -1
            n["fa"] += 1
    else:
        allr = [ratings_for(pid, y, pos) for y in years]
        allr.sort(key=lambda t: -zovr(t, pos))
        top = allr[:3]
        peak = {k: float(np.mean([t[k] for t in top])) for k in top[0] if k != "pos"}
        dy = Z(fy) - 1  # drafted the June before the debut season
        age = dy - p["born"]["year"]
        gap = max(0, 26 - age)
        rt = {}
        for k, v in peak.items():
            if k in ("hgt",):
                rt[k] = clamp(v)
            elif k == "endu":
                rt[k] = clamp(v - 1.5 * gap)
            elif k == "glk" and pos != "G":
                rt[k] = clamp(v)
            else:
                m0 = P["glk"][0] - P["base_shift"] if k == "glk" else BASE.get(pos if pos != "G" else "W", {}).get(k, 50) - P["base_shift"]
                rt[k] = clamp(m0 + P.get("prospect_f", 0.6) * (v - m0) - P["prospect_k"] * gap)
        rt["pos"] = pos
        rt["season"] = dy
        p["ratings"] = [rt]
        p["pos"] = pos
        p["tid"] = -2
        p["draft"] = {"year": dy, "round": 0, "pick": 0, "tid": -1, "originalTid": -1}
        n["pros"] += 1
    players.append(p)
print("players", n, file=sys.stderr)

# ------------------------------------------------------------------ teams
FROM_END = {"SC": 0, "F": 1, "SF": 2, "CF": 2, "SCSF": 2, "QF": 3, "DF": 3, "CSF": 3, "C2": 3,
            "PRE": 4, "DSF": 4, "CQF": 4, "C1": 4}
rounds_by_year = {}
for y, g in T.groupby("year"):
    vals = [FROM_END.get(str(v), None) for v in g.playoff if isinstance(v, str)]
    vals = [v for v in vals if v is not None]
    rounds_by_year[y] = max(vals) if vals else 0


def prw(code, y):
    if not isinstance(code, str):
        return -1
    fe = FROM_END.get(code)
    if fe is None:
        return 0
    return rounds_by_year[y] - fe


confs, divs, tdid = structure(START_Y)
team_objs = []
for f in FR:
    y0 = max(first_y[f], START_Y)
    region, name, ab = team_name(f, y0)
    t = {"tid": TID[f], "cid": 0, "did": 0, "region": region, "name": name, "abbrev": ab,
         "pop": POP.get(f, 2.0), "colors": COLORS.get(f, ["#000000", "#cccccc", "#ffffff"]), "imgURL": "",
         "stadiumCapacity": 17000}
    if f in tdid:
        t["did"] = tdid[f]
        t["cid"] = divs[tdid[f]]["cid"]
    else:
        t["disabled"] = True
    hist = T[(T.franchID == f) & (T.year < START_Y)].sort_values("year")
    seasons = []
    for h in hist.itertuples():
        hreg, hname, hab = team_name(f, START_Y)
        full = str(h.name)
        if full != fullname(f, START_Y):
            parts = full.split(" ")
            hreg, hname = " ".join(parts[:-1]), parts[-1]
            for m in MULTI_NAME:
                if full.endswith(" " + m):
                    hreg, hname = full[: -len(m) - 1], m
        seasons.append({"season": Z(int(h.year)), "won": i0(h.W), "lost": i0(h.L), "tied": i0(h.T), "otl": 0,
                        "playoffRoundsWon": prw(h.playoff, h.year), "region": hreg, "name": hname, "abbrev": h.tmID,
                        "cid": t["cid"], "did": t["did"]})
    if seasons:
        seasons.append({"season": Z(START_Y), "won": 0, "lost": 0, "tied": 0, "otl": 0, "playoffRoundsWon": -1,
                        "region": region, "name": name, "abbrev": ab, "cid": t["cid"], "did": t["did"]})
        t["seasons"] = seasons
    team_objs.append(t)

# ------------------------------------------------------- scheduled events
PRESEASON, DRAFT_LOTTERY = 0, 4
events = []
prev_names = {f: team_name(f, max(first_y[f], START_Y)) for f in FR}
prev_struct = (json.dumps([confs, divs]), dict(tdid))
prev_members = set(members(START_Y))
for y in range(START_Y + 1, LAST_SEASON):
    z = Z(y)
    mem = members(y)
    new_f = [f for f in mem if f not in prev_members]
    gone = [f for f in prev_members if f not in mem]
    c2, d2, td2 = structure(y)
    changed = json.dumps([c2, d2]) != prev_struct[0] or any(prev_struct[1].get(f) != td2.get(f) for f in mem)
    for f in gone:
        events.append({"type": "contraction", "season": z - 1, "phase": DRAFT_LOTTERY, "info": {"tid": TID[f]}})
    if changed or new_f:
        events.append({"type": "confsDivs", "season": z - 1, "phase": DRAFT_LOTTERY,
                       "info": {"confs": c2, "divs": d2, "teams": [{"tid": TID[f], "did": td2[f]} for f in mem]}})
    if new_f:
        exp = []
        for f in new_f:
            region, name, ab = team_name(f, y)
            exp.append({"tid": TID[f], "abbrev": ab, "region": region, "name": name, "imgURL": "",
                        "colors": COLORS.get(f), "pop": POP.get(f, 2.0), "stadiumCapacity": 17000, "did": td2[f]})
            prev_names[f] = (region, name, ab)
        events.append({"type": "expansionDraft", "season": z - 1, "phase": DRAFT_LOTTERY,
                       "info": {"teams": exp, "numProtectedPlayers": 14}})
    for f in mem:
        if f in new_f:
            continue
        nm = team_name(f, y)
        if prev_names.get(f) != nm:
            events.append({"type": "teamInfo", "season": z, "phase": PRESEASON,
                           "info": {"tid": TID[f], "region": nm[0], "name": nm[1], "abbrev": nm[2]}})
            prev_names[f] = nm
    prev_struct = (json.dumps([c2, d2]), dict(td2))
    prev_members = set(mem)


def ga(z, info):
    events.append({"type": "gameAttributes", "season": z, "phase": PRESEASON, "info": info})


# season length (ZenGM season = year the season ends)
for z, ng in [(1969, 76), (1971, 78), (1975, 80), (1993, 84), (1995, 48), (1996, 82), (2013, 48), (2014, 82),
              (2020, 70), (2021, 56), (2022, 82)]:
    ga(z, {"numGames": ng})
# playoff formats
ga(1975, {"numGamesPlayoffSeries": [3, 7, 7, 7], "numPlayoffByes": 4, "playoffsByConf": False, "playoffsNumTeamsDiv": 1})
ga(1980, {"numGamesPlayoffSeries": [5, 7, 7, 7], "numPlayoffByes": 0, "playoffsByConf": False, "playoffsNumTeamsDiv": 0})
ga(1983, {"playoffsByConf": True, "playoffsNumTeamsDiv": 4})
ga(1987, {"numGamesPlayoffSeries": [7, 7, 7, 7]})
ga(1994, {"playoffsNumTeamsDiv": 1})
ga(2014, {"playoffsNumTeamsDiv": 3})
ga(2020, {"numGamesPlayoffSeries": [5, 7, 7, 7, 7], "numPlayoffByes": 8, "playoffsNumTeamsDiv": 0})
ga(2021, {"numGamesPlayoffSeries": [7, 7, 7, 7], "numPlayoffByes": 0, "playoffsByConf": False, "playoffsNumTeamsDiv": 4})
ga(2022, {"playoffsByConf": True, "playoffsNumTeamsDiv": 3})
# overtime and points
ga(1984, {"maxOvertimes": 1})
ga(2000, {"otl": True, "pointsFormula": "2*W+OTL+T"})
ga(2006, {"shootoutRounds": 3, "salaryCapType": "hard", "minPayroll": 60000})
# draft
ga(1995, {"draftType": "nhl2017"})
ga(2021, {"draftType": "nhl2021"})

ORDER = ["contraction", "confsDivs", "expansionDraft", "teamInfo", "gameAttributes"]
events.sort(key=lambda e: (e["season"], e["phase"], ORDER.index(e["type"])))

league = {
    "version": 75,
    "startingSeason": Z(START_Y),
    "gameAttributes": {
        "phase": 0,
        "confs": confs, "divs": divs,
        "numGames": 74, "numGamesDiv": None, "numGamesConf": None,
        "numGamesPlayoffSeries": [7, 7, 7], "numPlayoffByes": 0,
        "playoffsByConf": True, "playoffsNumTeamsDiv": 0,
        "maxOvertimes": 0, "shootoutRounds": 0, "otl": False, "pointsFormula": "2*W+T",
        "draftType": "noLottery", "numDraftRounds": 4,
        "salaryCapType": "none", "minPayroll": 30000,
    },
    "teams": team_objs,
    "players": players,
    "scheduledEvents": events,
    "meta": {"name": "NHL 1967-68 (real history)"},
}
with open(OUT, "w") as fh:
    json.dump(league, fh, separators=(",", ":"), default=lambda o: o.item() if hasattr(o, "item") else str(o))
print(f"teams {len(team_objs)}, events {len(events)}", file=sys.stderr)
