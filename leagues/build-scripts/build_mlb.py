"""Build a ZenGM Baseball league file that starts in the 1962 preseason with real
MLB teams, real 1962 rosters, real past stats, real future players as draft
prospects, and scheduled events for real expansions, relocations, renames,
realignments and rule changes through 2025.

Data: Lahman Baseball Database (SABR, CC BY-SA 3.0) via the pylahman package.
Usage: python3 -I build_mlb.py <lahman_parquet_dir> <out.json> [params.json]
"""
import json
import math
import sys

import numpy as np
import pandas as pd

D = sys.argv[1].rstrip("/") + "/"
OUT = sys.argv[2]
PARAMS = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else {}

START = 1962
LAST_DATA = 2025
HIST_FROM = 1901

P = {
    # hitter rating scales: mean, sd (applied to z-scores vs MLB regulars)
    "con": [45, 12], "hpw": [42, 14], "eye": [42, 12], "spd": [42, 14],
    # pitcher rating scales
    "ppw": [50, 12], "ctl": [50, 12], "mov": [50, 12],
    "def_z": 8,  # rating points per z of fielding
    "prospect_k": 2.5,  # rating points lost per year younger than 27
    "endu_sp": [72, 9.5],  # starter endurance at 6 IP/start, points per extra IP/start
    "shrink_k": 1.0,  # multiplier on the shrinkage priors
}
P.update(PARAMS)


def rd(name):
    return pd.read_parquet(D + name + ".parquet").convert_dtypes(dtype_backend="numpy_nullable")


people = rd("People")
bat = rd("Batting")
pit = rd("Pitching")
fld = rd("Fielding")
app = rd("Appearances")
teams = rd("Teams")
hof = rd("HallOfFame")

for df in (bat, pit, fld, app):
    df.fillna(0, inplace=True) if False else None

num = lambda s: pd.to_numeric(s, errors="coerce").fillna(0).astype(float)

# ---------------------------------------------------------------- franchises
mod = teams[teams.yearID >= START]
franchises = sorted(mod.franchID.unique().tolist())
# tid order: alphabetical by abbreviation used in 1962 or first year
first_row = mod.sort_values("yearID").drop_duplicates("franchID").set_index("franchID")
franchises.sort(key=lambda f: (int(first_row.loc[f, "yearID"]) > START, str(first_row.loc[f, "name"])))
TID = {f: i for i, f in enumerate(franchises)}
teamid_to_franch = {(int(r.yearID), r.teamID): r.franchID for r in teams.itertuples()}

MULTI = ["Red Sox", "White Sox", "Blue Jays", "Colt .45s", "Devil Rays", "Angels of Anaheim"]


def split_name(full):
    for m in MULTI:
        if full.endswith(" " + m):
            return full[: -len(m) - 1], m
    if full == "Athletics":
        return "", "Athletics"
    parts = full.split(" ")
    return " ".join(parts[:-1]), parts[-1]


def team_name(row):
    if isinstance(row, pd.Series):
        full, y, fr, br = str(row["name"]), int(row["yearID"]), row["franchID"], str(row["teamIDBR"])
    else:
        full, y, fr, br = str(row.name), int(row.yearID), row.franchID, str(row.teamIDBR)
    if fr == "ANA" and y >= 2016:
        full = "Los Angeles Angels"
    if full == "Houston Colt .45's":
        full = "Houston Colt .45s"
    region, name = split_name(full)
    return region, name, br


COLORS = {
    "ANA": ["#BA0021", "#003263", "#C4CED4"], "ARI": ["#A71930", "#E3D4AD", "#000000"],
    "ATL": ["#CE1141", "#13274F", "#EAAA00"], "BAL": ["#DF4601", "#000000", "#FFFFFF"],
    "BOS": ["#BD3039", "#0C2340", "#FFFFFF"], "CHC": ["#0E3386", "#CC3433", "#FFFFFF"],
    "CHW": ["#27251F", "#C4CED4", "#FFFFFF"], "CIN": ["#C6011F", "#000000", "#FFFFFF"],
    "CLE": ["#00385D", "#E50022", "#FFFFFF"], "COL": ["#33006F", "#C4CED4", "#000000"],
    "DET": ["#0C2340", "#FA4616", "#FFFFFF"], "FLA": ["#00A3E0", "#EF3340", "#000000"],
    "HOU": ["#002D62", "#EB6E1F", "#F4911E"], "KCR": ["#004687", "#BD9B60", "#FFFFFF"],
    "LAD": ["#005A9C", "#EF3E42", "#FFFFFF"], "MIL": ["#12284B", "#FFC52F", "#FFFFFF"],
    "MIN": ["#002B5C", "#D31145", "#FFFFFF"], "NYM": ["#002D72", "#FF5910", "#FFFFFF"],
    "NYY": ["#003087", "#E4002C", "#FFFFFF"], "OAK": ["#003831", "#EFB21E", "#FFFFFF"],
    "PHI": ["#E81828", "#002D72", "#FFFFFF"], "PIT": ["#27251F", "#FDB827", "#FFFFFF"],
    "SDP": ["#2F241D", "#FFC425", "#FFFFFF"], "SEA": ["#0C2C56", "#005C5C", "#C4CED4"],
    "SFG": ["#FD5A1E", "#27251F", "#EFD19F"], "STL": ["#C41E3A", "#0C2340", "#FEDB00"],
    "TBD": ["#092C5C", "#8FBCE6", "#F5D130"], "TEX": ["#003278", "#C0111F", "#FFFFFF"],
    "TOR": ["#134A8E", "#1D2D5C", "#E8291C"], "WSN": ["#AB0003", "#14225A", "#FFFFFF"],
}
# rough metro populations (millions) and park capacity
POP = {"NYY": 20.1, "NYM": 20.1, "LAD": 13.2, "ANA": 13.2, "CHC": 9.5, "CHW": 9.5, "TOR": 6.4,
       "TEX": 7.6, "HOU": 7.1, "WSN": 6.3, "PHI": 6.2, "FLA": 6.1, "ATL": 6.1, "BOS": 4.9,
       "SFG": 4.7, "OAK": 4.7, "SEA": 4.0, "DET": 4.3, "SDP": 3.3, "MIN": 3.7, "TBD": 3.2,
       "COL": 3.0, "STL": 2.8, "BAL": 2.8, "PIT": 2.4, "CIN": 2.3, "KCR": 2.2, "CLE": 2.1,
       "MIL": 1.6, "ARI": 4.9}

# ------------------------------------------------------- conferences/divisions
def lgdiv(y):
    rows = mod[mod.yearID == y]
    out = {}
    for r in rows.itertuples():
        out[r.franchID] = (str(r.lgID), None if pd.isna(r.divID) else str(r.divID))
    return out


DIVNAMES = {"E": "East", "C": "Central", "W": "West"}


def structure(y):
    m = lgdiv(y)
    divset = sorted({(lg, dv) for lg, dv in m.values()}, key=lambda x: (x[0] != "AL", "ECW".find(x[1]) if x[1] else 0))
    confs = [{"cid": 0, "name": "American League"}, {"cid": 1, "name": "National League"}]
    divs = []
    didmap = {}
    for i, (lg, dv) in enumerate(divset):
        cid = 0 if lg == "AL" else 1
        nm = ("American League" if lg == "AL" else "National League") if dv is None else f"{lg} {DIVNAMES[dv]}"
        divs.append({"did": i, "cid": cid, "name": nm})
        didmap[(lg, dv)] = i
    tdid = {f: didmap[v] for f, v in m.items()}
    return confs, divs, tdid, m


# ------------------------------------------------------------------- helpers
def safe_div(a, b):
    return np.where(b > 0, a / np.where(b > 0, b, 1), np.nan)


bat_n = bat.copy()
for c in ["G", "AB", "R", "H", "2B", "3B", "HR", "RBI", "SB", "CS", "BB", "SO", "IBB", "HBP", "SH", "SF", "GIDP"]:
    bat_n[c] = num(bat_n[c])
bat_n["PA"] = bat_n.AB + bat_n.BB + bat_n.HBP + bat_n.SH + bat_n.SF
pit_n = pit.copy()
for c in ["W", "L", "G", "GS", "CG", "SHO", "SV", "IPOuts", "H", "ER", "HR", "BB", "SO", "IBB", "WP", "HBP", "BK", "BFP", "GF", "R", "SH", "SF", "GIDP"]:
    pit_n[c] = num(pit_n[c])
# estimate BFP where missing
miss = pit_n.BFP <= 0
pit_n.loc[miss, "BFP"] = pit_n.IPOuts[miss] + pit_n.H[miss] + pit_n.BB[miss] + pit_n.HBP[miss]

# season totals per player (all stints)
bs = bat_n.groupby(["playerID", "yearID"])[["G", "AB", "H", "2B", "3B", "HR", "SB", "CS", "BB", "SO", "IBB", "HBP", "PA"]].sum().reset_index()
ps = pit_n.groupby(["playerID", "yearID"])[["G", "GS", "IPOuts", "H", "ER", "HR", "BB", "SO", "IBB", "HBP", "BFP"]].sum().reset_index()

ap = app.copy()
POSCOLS = {"C": "G_c", "1B": "G_1b", "2B": "G_2b", "3B": "G_3b", "SS": "G_ss", "LF": "G_lf", "CF": "G_cf", "RF": "G_rf", "DH": "G_dh", "P": "G_p"}
for c in list(POSCOLS.values()) + ["G_all", "GS"]:
    ap[c] = num(ap[c])
apg = ap.groupby(["playerID", "yearID"])[list(POSCOLS.values()) + ["G_all"]].sum().reset_index()

# --- hitter z scores per season (vs non-pitchers with PA>=150)
def hitter_rates(df):
    out = pd.DataFrame({"playerID": df.playerID, "yearID": df.yearID, "PA": df.PA})
    ab = df.AB
    out["avg"] = safe_div(df.H, ab)
    out["kr"] = safe_div(df.SO, df.PA)
    out["iso"] = safe_div(df["2B"] + 2 * df["3B"] + 3 * df.HR, ab)
    out["hrr"] = safe_div(df.HR, df.PA)
    out["bbr"] = safe_div(df.BB - df.IBB, df.PA)
    onb = df.H - df["2B"] - df["3B"] - df.HR + df.BB + df.HBP
    out["sbr"] = safe_div(df.SB + df.CS, onb)
    out["tr"] = safe_div(df["3B"], df.H - df.HR)
    return out


hr = hitter_rates(bs)
is_pitcher_season = ps.set_index(["playerID", "yearID"]).G
hr["isP"] = [((p, y) in is_pitcher_season.index) and (is_pitcher_season.get((p, y), 0) >= 5) for p, y in zip(hr.playerID, hr.yearID)]

PRIOR_PA = 150.0
HZ = {}
for y, g in hr.groupby("yearID"):
    reg = g[(~g.isP) & (g.PA >= 150)]
    if len(reg) < 10:
        reg = g[g.PA >= 50]
    st = {}
    for k in ["avg", "kr", "iso", "hrr", "bbr", "sbr", "tr"]:
        v = reg[k].dropna()
        st[k] = (float(v.mean()), float(v.std()) or 1e-6)
    HZ[y] = st


def shrink(val, n, mean, prior):
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return mean
    return (val * n + mean * prior) / (n + prior)


def hitter_z(rowdict):
    y = rowdict["yearID"]
    st = HZ[y]
    n = rowdict["PA"]
    z = {}
    for k, prior in [("avg", 200), ("kr", 100), ("iso", 200), ("hrr", 250), ("bbr", 120), ("sbr", 120), ("tr", 300)]:
        m, s = st[k]
        v = shrink(rowdict[k], n, m, prior * P["shrink_k"])
        z[k] = (v - m) / s
    return z


# --- pitcher rates
pr = pd.DataFrame({"playerID": ps.playerID, "yearID": ps.yearID, "BF": ps.BFP, "G": ps.G, "GS": ps.GS, "IPO": ps.IPOuts})
pr["kr"] = safe_div(ps.SO, ps.BFP)
pr["bbr"] = safe_div(ps.BB - ps.IBB + ps.HBP, ps.BFP)
pr["hrr"] = safe_div(ps.HR, ps.BFP)
bip = ps.BFP - ps.SO - ps.BB - ps.HBP - ps.HR
pr["babip"] = safe_div(ps.H - ps.HR, bip)
PZ = {}
for y, g in pr.groupby("yearID"):
    reg = g[g.BF >= 150]
    if len(reg) < 10:
        reg = g[g.BF >= 50]
    PZ[y] = {k: (float(reg[k].dropna().mean()), float(reg[k].dropna().std()) or 1e-6) for k in ["kr", "bbr", "hrr", "babip"]}


def pitcher_z(rowdict):
    st = PZ[rowdict["yearID"]]
    n = rowdict["BF"]
    z = {}
    for k, prior in [("kr", 120), ("bbr", 150), ("hrr", 300), ("babip", 600)]:
        m, s = st[k]
        v = shrink(rowdict[k], n, m, prior * P["shrink_k"])
        z[k] = (v - m) / s
    return z


# --- fielding quality by primary position
f2 = fld.copy()
for c in ["G", "PO", "A", "E"]:
    f2[c] = num(f2[c])
f2 = f2.groupby(["playerID", "yearID", "POS"])[["G", "PO", "A", "E"]].sum().reset_index()
f2["rf"] = safe_div(f2.PO + f2.A, f2.G)
f2["fp"] = safe_div(f2.PO + f2.A, f2.PO + f2.A + f2.E)
FZ = {}
for (y, pos), g in f2.groupby(["yearID", "POS"]):
    reg = g[g.G >= 40]
    if len(reg) < 4:
        reg = g[g.G >= 5]
    if len(reg) < 2:
        continue
    FZ[(y, pos)] = {k: (float(reg[k].dropna().mean()), float(reg[k].dropna().std() or 1e-6)) for k in ["rf", "fp"]}
fidx = {(r["playerID"], int(r["yearID"]), r["POS"]): r for r in f2.to_dict("records")}


def field_z(pid, y, pos):
    lpos = {"LF": "OF", "CF": "OF", "RF": "OF"}.get(pos, pos)
    key = (pid, y, lpos)
    if key not in fidx or (y, lpos) not in FZ:
        return 0.0
    r = fidx[key]
    st = FZ[(y, lpos)]
    g = float(r["G"])
    z = 0.0
    for k, w, prior in [("rf", 0.6, 60), ("fp", 0.4, 80)]:
        m, s = st[k]
        v = r[k]
        v = m if pd.isna(v) else (float(v) * g + m * prior) / (g + prior)
        z += w * (v - m) / s
    return max(-2.5, min(2.5, z))


apidx = {(r["playerID"], int(r["yearID"])): r for r in apg.to_dict("records")}


def primary_pos(pid, y):
    if (pid, y) not in apidx:
        return None, {}
    r = apidx[(pid, y)]
    games = {k: float(r[v]) for k, v in POSCOLS.items()}
    if games["P"] > 0 and games["P"] >= max(games[k] for k in games if k != "P") * 0.5:
        return "P", games
    best = max((k for k in games if k != "P"), key=lambda k: games[k])
    if games[best] <= 0:
        return "DH", games
    return best, games


DEF_BASE = {
    #       gnd fly thr cat
    "C": (35, 30, 58, 62), "1B": (48, 45, 40, 15), "2B": (62, 48, 52, 15), "3B": (58, 45, 66, 15),
    "SS": (65, 50, 62, 15), "LF": (40, 58, 48, 15), "CF": (45, 68, 55, 15), "RF": (42, 60, 66, 15),
    "DH": (28, 28, 32, 10), "P": (35, 32, 55, 15),
}
SPD_POS = {"C": -12, "1B": -6, "2B": 3, "3B": -2, "SS": 5, "LF": 0, "CF": 8, "RF": 0, "DH": -8, "P": -8}


def clamp(x, lo=0, hi=100):
    return int(round(max(lo, min(hi, x))))


hri = {(r["playerID"], int(r["yearID"])): r for r in hr.to_dict("records")}
pri = {(r["playerID"], int(r["yearID"])): r for r in pr.to_dict("records")}
ppl = people.set_index("playerID")


def hgt_rating(pid):
    h = ppl.at[pid, "height"] if pid in ppl.index else None
    h = 72 if h is None or pd.isna(h) else float(h)
    return clamp(100 * (h - 62) / 20)


def raw_ratings(pid, y):
    """Ratings for one player-season, from that season's stats (smoothed with neighbors)."""
    pos, games = primary_pos(pid, y)
    # smoothing weights over y-1,y,y+1
    hz_acc, hw = {}, 0.0
    pz_acc, pw = {}, 0.0
    ipgs, ipg, gs_share = [], [], []
    for yy, w in ((y - 1, 1.0), (y, 3.0), (y + 1, 1.0)):
        if (pid, yy) in hri:
            rowd = dict(hri[(pid, yy)])
            rowd["yearID"] = yy
            n = float(rowd["PA"])
            if n > 0 and yy in HZ:
                z = hitter_z(rowd)
                ww = w * min(1.0, n / 200 + 0.05)
                for k, v in z.items():
                    hz_acc[k] = hz_acc.get(k, 0) + ww * v
                hw += ww
        if (pid, yy) in pri:
            rowd = dict(pri[(pid, yy)])
            rowd["yearID"] = yy
            n = float(rowd["BF"])
            if n > 0 and yy in PZ:
                z = pitcher_z(rowd)
                ww = w * min(1.0, n / 250 + 0.05)
                for k, v in z.items():
                    pz_acc[k] = pz_acc.get(k, 0) + ww * v
                pw += ww
                if rowd["GS"] > 0:
                    ipgs.append((w, rowd["IPO"] / 3 / rowd["GS"]))
                ipg.append((w, rowd["IPO"] / 3 / max(1, rowd["G"])))
                gs_share.append((w * rowd["G"], rowd["GS"] / max(1, rowd["G"])))
    if pos is None:
        pos = "P" if pw > 0 and hw == 0 else "DH"
    hz = {k: v / hw for k, v in hz_acc.items()} if hw else None
    pz = {k: v / pw for k, v in pz_acc.items()} if pw else None

    r = {"hgt": hgt_rating(pid)}
    isP = pos == "P"
    if hz is not None:
        # pitchers' own hitting compared to hitters gives low ratings naturally
        r["con"] = clamp(P["con"][0] + P["con"][1] * (0.65 * hz["avg"] - 0.35 * hz["kr"]))
        hp = P["hpw"][0] + P["hpw"][1] * (0.5 * hz["iso"] + 0.5 * hz["hrr"])
        if hp > P.get("hpw_soft", 999):
            hp = P["hpw_soft"] + 22 * math.tanh((hp - P["hpw_soft"]) / 22)  # keep 60-homer seasons rare
        r["hpw"] = clamp(hp)
        r["eye"] = clamp(P["eye"][0] + P["eye"][1] * (0.75 * hz["bbr"] - 0.25 * hz["kr"]))
        r["spd"] = clamp(P["spd"][0] + SPD_POS.get(pos, 0) + P["spd"][1] * (0.65 * hz["sbr"] + 0.35 * hz["tr"]))
    else:
        r.update({"con": 8, "hpw": 8, "eye": 8, "spd": 25})
    if isP:
        r["con"] = min(r["con"], 30)
        r["hpw"] = min(r["hpw"], 30)
        r["eye"] = min(r["eye"], 30)
    base = DEF_BASE.get(pos, DEF_BASE["DH"])
    fz = field_z(pid, y, pos) if pos not in ("DH", "P") else 0.0
    dz = P["def_z"] * fz
    gnd, fly, thr, cat = base
    if pos in ("SS", "2B", "3B", "1B"):
        gnd += dz
        thr += dz * 0.5
    elif pos in ("LF", "CF", "RF"):
        fly += dz
        thr += dz * 0.5
    elif pos == "C":
        cat += dz
        thr += dz * 0.5
    r.update({"gnd": clamp(gnd), "fly": clamp(fly), "thr": clamp(thr), "cat": clamp(cat)})
    if pz is not None and (isP or pw > 0.5):
        r["ppw"] = clamp(P["ppw"][0] + P["ppw"][1] * pz["kr"])
        r["ctl"] = clamp(P["ctl"][0] - P["ctl"][1] * pz["bbr"])
        r["mov"] = clamp(P["mov"][0] - P["mov"][1] * (0.55 * pz["hrr"] + 0.45 * pz["babip"]))
        share = sum(w * s for w, s in gs_share) / max(1e-6, sum(w for w, _ in gs_share)) if gs_share else 0
        if share >= 0.5 and ipgs:
            v = sum(w * x for w, x in ipgs) / sum(w for w, _ in ipgs)
            r["endu"] = clamp(P["endu_sp"][0] + P["endu_sp"][1] * (v - 6))
        else:
            v = sum(w * x for w, x in ipg) / sum(w for w, _ in ipg) if ipg else 1
            r["endu"] = clamp(15 + 12 * v)
        zpos = "SP" if share >= 0.5 else "RP"
    else:
        r.update({"ppw": 12, "ctl": 12, "mov": 12, "endu": 12})
        zpos = None
    if isP:
        r["pos"] = zpos or "RP"
    else:
        r["pos"] = pos
    return r


# ------------------------------------------------------------- player lists
people["debutY"] = pd.to_numeric(people.debut.astype(str).str[:4], errors="coerce")
people["finalY"] = pd.to_numeric(people.finalGame.astype(str).str[:4], errors="coerce")
people = people[people.debutY.notna()]
ppl = people.set_index("playerID").astype(object)
ppl = ppl.where(ppl.notna(), None)

played_years = bs.groupby("playerID").yearID.apply(set).to_dict()
for pid, ys in ps.groupby("playerID").yearID.apply(set).to_dict().items():
    played_years.setdefault(pid, set()).update(ys)

# team for each player in START season: first stint
st_bat = bat_n[bat_n.yearID == START][["playerID", "stint", "teamID"]]
st_pit = pit_n[pit_n.yearID == START][["playerID", "stint", "teamID"]]
st = pd.concat([st_bat, st_pit]).sort_values(["playerID", "stint"]).drop_duplicates("playerID")
start_team = {r.playerID: TID[teamid_to_franch[(START, r.teamID)]] for r in st.itertuples()}

hof_ind = hof[(hof.inducted == "Y") & (hof.category == "Player")]
hof_year = hof_ind.groupby("playerID").yearID.min().to_dict()

bat_rows = bat_n[bat_n.yearID < START].groupby("playerID")
pit_rows = pit_n[pit_n.yearID < START].groupby("playerID")
bat_by = {k: v.to_dict("records") for k, v in bat_rows}
pit_by = {k: v.to_dict("records") for k, v in pit_rows}


def stat_rows(pid):
    rows = {}
    b = bat_by.get(pid)
    if b is not None:
        for r in b:
            fr = teamid_to_franch.get((int(r["yearID"]), r["teamID"]))
            if fr not in TID or int(r["yearID"]) < HIST_FROM:
                continue
            key = (int(r["yearID"]), int(r["stint"]))
            rows[key] = {"season": int(r["yearID"]), "tid": TID[fr], "playoffs": False}
            for a, b2 in [("gp","G"),("pa","PA"),("r","R"),("h","H"),("2b","2B"),("3b","3B"),("hr","HR"),("rbi","RBI"),("sb","SB"),("cs","CS"),("bb","BB"),("so","SO"),("gdp","GIDP"),("hbp","HBP"),("sh","SH"),("sf","SF"),("ibb","IBB")]:
                rows[key][a] = int(r[b2])
    p = pit_by.get(pid)
    if p is not None:
        for r in p:
            fr = teamid_to_franch.get((int(r["yearID"]), r["teamID"]))
            if fr not in TID or int(r["yearID"]) < HIST_FROM:
                continue
            key = (int(r["yearID"]), int(r["stint"]))
            d = rows.setdefault(key, {"season": int(r["yearID"]), "tid": TID[fr], "playoffs": False, "gp": int(r["G"])})
            for a, b2 in [("w","W"),("l","L"),("gpPit","G"),("gsPit","GS"),("gf","GF"),("cg","CG"),("sho","SHO"),("sv","SV"),("outs","IPOuts"),("rPit","R"),("er","ER"),("hPit","H"),("hrPit","HR"),("bbPit","BB"),("soPit","SO"),("ibbPit","IBB"),("hbpPit","HBP"),("shPit","SH"),("sfPit","SF"),("bk","BK"),("wp","WP"),("bf","BFP")]:
                d[a] = int(r[b2])
    return [rows[k] for k in sorted(rows)]


def born(pid):
    r = ppl.loc[pid]
    loc_parts = [x for x in [r.birthCity, r.birthState if (r.birthCountry or "") == "USA" else r.birthCountry] if isinstance(x, str) and x]
    return {"year": int(r.birthYear) if not pd.isna(r.birthYear) else int(r.debutY) - 23, "loc": ", ".join(loc_parts)}


def base_player(pid):
    r = ppl.loc[pid]
    h = 72 if pd.isna(r.height) else int(r.height)
    w = 185 if pd.isna(r.weight) else int(r.weight)
    return {
        "firstName": str(r.nameFirst) if isinstance(r.nameFirst, str) else "",
        "lastName": str(r.nameLast),
        "born": born(pid),
        "hgt": h, "weight": w,
        "college": "",
    }


PMEAN = {"con": 45, "hpw": 42, "eye": 42, "ppw": 50, "ctl": 50, "mov": 50, "gnd": 50, "fly": 50, "thr": 55, "cat": 30}
SKILL = ["con", "hpw", "eye", "gnd", "fly", "thr", "cat", "ppw", "ctl", "mov"]


def offense_score(rt):
    if rt["pos"] in ("SP", "RP"):
        return rt["ppw"] + rt["ctl"] + rt["mov"] + 0.3 * rt["endu"]
    return rt["con"] + rt["hpw"] + rt["eye"] + 0.3 * rt["spd"]


players = []
n_cur = n_fa = n_ret = n_pros = 0
for pid in ppl.index:
    r = ppl.loc[pid]
    debut, final = int(r.debutY), int(r.finalY) if not pd.isna(r.finalY) else int(r.debutY)
    years = sorted(played_years.get(pid, []))
    if not years:
        continue
    if final < HIST_FROM:
        continue
    if P.get("quick") and pid not in start_team:
        continue
    p = base_player(pid)
    if debut <= START:
        hist_years = [y for y in years if y <= START]
        ratings = []
        if final < START:
            ry = [hist_years[-1]]
        else:
            ry = [y for y in hist_years if y >= HIST_FROM]
            if START not in ry:
                ry.append(START)  # rating for the starting season from neighbors
        for y in ry:
            rt = raw_ratings(pid, y)
            rt["season"] = y
            ratings.append(rt)
        p["ratings"] = ratings
        p["pos"] = ratings[-1]["pos"]
        p["stats"] = stat_rows(pid)
        p["draft"] = {"year": debut - 1, "round": 0, "pick": 0, "tid": -1, "originalTid": -1}
        if final < START:
            p["tid"] = -3
            p["retiredYear"] = final
            if pid in hof_year and hof_year[pid] < START:
                p["hof"] = True
            n_ret += 1
        elif pid in start_team:
            p["tid"] = start_team[pid]
            n_cur += 1
        else:
            p["tid"] = -1
            n_fa += 1
    else:
        # draft prospect: peak ratings discounted for age at draft
        allr = [raw_ratings(pid, y) for y in years if y <= LAST_DATA]
        allr.sort(key=offense_score, reverse=True)
        top = allr[:3]
        peak = {k: float(np.mean([t[k] for t in top])) for k in top[0] if k != "pos"}
        pos = top[0]["pos"]
        dy = debut - 1
        age = dy - p["born"]["year"]
        gap = max(0, 27 - age)
        rt = {}
        for k, v in peak.items():
            if k in SKILL:
                m0 = PMEAN.get(k, 45)
                rt[k] = clamp(m0 + P.get("prospect_f", 0.6) * (v - m0) - P["prospect_k"] * gap)
            elif k == "endu":
                rt[k] = clamp(v - P.get("prospect_endu_k", 2.5) * gap)
            else:
                rt[k] = clamp(v)
        rt["pos"] = pos
        rt["season"] = dy
        p["ratings"] = [rt]
        p["pos"] = pos
        p["tid"] = -2
        p["draft"] = {"year": dy, "round": 0, "pick": 0, "tid": -1, "originalTid": -1}
        n_pros += 1
    players.append(p)

# ovr/pot on older rating rows (ZenGM fills in only the newest row)
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from zovr_baseball import ovr as zovr
for p in players:
    for rt in p["ratings"][:-1]:
        o = zovr(rt, rt["pos"])
        rt["ovr"] = o
        rt["pot"] = o

print(f"players: current {n_cur}, free agents {n_fa}, retired {n_ret}, prospects {n_pros}", file=sys.stderr)

# ------------------------------------------------------------------ teams
confs, divs, tdid, lg = structure(START)
team_objs = []
for f in franchises:
    rows = mod[mod.franchID == f].sort_values("yearID")
    r0 = rows.iloc[0]
    region, name, abbrev = team_name(r0)
    active = int(r0.yearID) <= START
    t = {
        "tid": TID[f], "cid": 0 if (lg.get(f, (str(r0.lgID), None))[0] == "AL") else 1,
        "did": tdid.get(f, 0 if str(r0.lgID) == "AL" else 1),
        "region": region, "name": name, "abbrev": abbrev, "pop": POP.get(f, 3.0),
        "colors": COLORS.get(f, ["#000000", "#cccccc", "#ffffff"]), "imgURL": "",
        "stadiumCapacity": 45000
    }
    if not active:
        t["disabled"] = True
    # franchise history seasons before START (same franchise, any city)
    seasons = []
    for h in teams[(teams.franchID == f) & (teams.yearID >= HIST_FROM) & (teams.yearID < START)].sort_values("yearID").itertuples():
        hreg, hname, habb = team_name(h)
        prw = -1
        if str(h.LgWin) == "Y":
            prw = 0
        if str(h.WSWin) == "Y":
            prw = 1
        seasons.append({"season": int(h.yearID), "won": int(h.W), "lost": int(h.L), "tied": 0, "playoffRoundsWon": prw,
                        "region": hreg, "name": hname, "abbrev": habb, "cid": 0 if h.lgID == "AL" else 1, "did": 0 if h.lgID == "AL" else 1})
    if seasons:
        if active:
            seasons.append({"season": START, "won": 0, "lost": 0, "tied": 0, "playoffRoundsWon": -1,
                            "region": region, "name": name, "abbrev": abbrev, "cid": t["cid"], "did": t["did"]})
        t["seasons"] = seasons
    team_objs.append(t)

# ------------------------------------------------------- scheduled events
PRESEASON, DRAFT_LOTTERY = 0, 4
events = []
prev = {f: team_name(mod[(mod.franchID == f)].sort_values("yearID").iloc[0]) for f in franchises}
prev_struct = (json.dumps(divs), tdid)
for y in range(START + 1, LAST_DATA + 1):
    rows = mod[mod.yearID == y]
    new_f = [f for f in rows.franchID if int(first_row.loc[f, "yearID"]) == y]
    c2, d2, tdid2, lg2 = structure(y)
    changed_struct = json.dumps(d2) != prev_struct[0] or any(prev_struct[1].get(f) != tdid2[f] for f in tdid2 if f in prev_struct[1])
    if changed_struct or new_f:
        events.append({"type": "confsDivs", "season": y - 1, "phase": DRAFT_LOTTERY,
                       "info": {"confs": c2, "divs": d2, "teams": [{"tid": TID[f], "did": tdid2[f]} for f in tdid2]}})
    if new_f:
        exp = []
        for f in new_f:
            region, name, abbrev = team_name(rows[rows.franchID == f].iloc[0])
            exp.append({"tid": TID[f], "abbrev": abbrev, "region": region, "name": name, "imgURL": "",
                        "colors": COLORS.get(f), "pop": POP.get(f, 3.0), "stadiumCapacity": 45000, "did": tdid2[f]})
            prev[f] = (region, name, abbrev)
        events.append({"type": "expansionDraft", "season": y - 1, "phase": DRAFT_LOTTERY, "info": {"teams": exp, "numProtectedPlayers": 15}})
    for r in rows.itertuples():
        nm = team_name(r)
        if r.franchID in new_f:
            continue
        if prev.get(r.franchID) != nm:
            events.append({"type": "teamInfo", "season": y, "phase": PRESEASON,
                           "info": {"tid": TID[r.franchID], "region": nm[0], "name": nm[1], "abbrev": nm[2]}})
            prev[r.franchID] = nm
    prev_struct = (json.dumps(d2), tdid2)

# rule changes and postseason formats (real history)
def ga(y, info):
    events.append({"type": "gameAttributes", "season": y, "phase": PRESEASON, "info": info})


ga(1969, {"numGamesPlayoffSeries": [5, 7], "numPlayoffByes": 0, "playoffsNumTeamsDiv": 1, "numGamesDiv": 90})
ga(1977, {"numGamesDiv": 78})
ga(1994, {"numGamesDiv": 76})
ga(1997, {"numGamesConf": 147})
ga(2013, {"numGamesConf": 142})
ga(2023, {"numGamesConf": 116, "numGamesDiv": 52})
ga(1973, {"dh": [0]})
ga(1981, {"numGames": 106})
ga(1982, {"numGames": 162})
ga(1985, {"numGamesPlayoffSeries": [7, 7]})
ga(1994, {"numGames": 114})
ga(1995, {"numGames": 144, "numGamesPlayoffSeries": [5, 7, 7], "numPlayoffByes": 0})
ga(1996, {"numGames": 162})
ga(2012, {"numGamesPlayoffSeries": [1, 5, 7, 7], "numPlayoffByes": 6})
ga(2020, {"numGames": 60, "numGamesPlayoffSeries": [3, 5, 7, 7], "numPlayoffByes": 0})
ga(2021, {"numGames": 162, "numGamesPlayoffSeries": [1, 5, 7, 7], "numPlayoffByes": 6})
ga(2022, {"dh": "all", "numGamesPlayoffSeries": [3, 5, 7, 7], "numPlayoffByes": 4})

events.sort(key=lambda e: (e["season"], e["phase"], ["confsDivs", "expansionDraft", "teamInfo", "gameAttributes"].index(e["type"])))

league = {
    "version": 75,
    "startingSeason": START,
    "gameAttributes": {
        "phase": 0,
        "confs": confs, "divs": divs,
        "numGames": 162,
        "numGamesDiv": None, "numGamesConf": 162,
        "numGamesPlayoffSeries": [7], "numPlayoffByes": 0,
        "playoffsByConf": True, "playoffsNumTeamsDiv": 0,
        "dh": "none",
        "draftType": "noLottery",
        "numDraftRounds": 5,
        "minPayroll": 40000,
    },
    "teams": team_objs,
    "players": players,
    "scheduledEvents": events,
    "meta": {"name": "MLB 1962 (real history)"},
}
with open(OUT, "w") as fh:
    json.dump(league, fh, separators=(",", ":"), default=lambda o: o.item() if hasattr(o, "item") else str(o))
print(f"teams {len(team_objs)}, events {len(events)}", file=sys.stderr)
