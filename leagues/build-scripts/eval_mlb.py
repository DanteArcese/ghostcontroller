import json, sys, re
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import pandas as pd
from zovr_baseball import team_mov, team_rating
d = json.load(open(sys.argv[1]))
season = d["startingSeason"]
pdir = sys.argv[2]
T = pd.read_parquet(pdir + "/Teams.parquet")
T = T[T.yearID == season]
byname = {}
for t in d["teams"]:
    if t.get("disabled"):
        continue
    byname[t["tid"]] = t["region"] + " " + t["name"]
roster = {}
for p in d["players"]:
    if p["tid"] >= 0:
        r = [x for x in p["ratings"] if x["season"] == season][-1]
        roster.setdefault(p["tid"], []).append(r)
rows = []
dh = d["gameAttributes"].get("dh", "none") == "all"
for tid, rl in roster.items():
    mov = team_mov(rl, dh)
    rows.append((tid, byname[tid], mov, team_rating(mov)))
# actual
T = T.assign(rdg=(T.R - T.RA) / T.G, wp=T.W / (T.W + T.L))
act = {}
for _, r in T.iterrows():
    act[r["name"]] = (r.rdg, r.W, r.L)
import numpy as np
xs, ys = [], []
for tid, nm, mov, tr in sorted(rows, key=lambda x: -x[2]):
    a = None
    norm = lambda x: re.sub(r"[^a-z]", "", x.lower().replace("colt .45's", "colt45s").replace("colt .45s","colt45s"))
    for k, v in act.items():
        if norm(k) == norm(nm):
            a = v
    print(f"{nm:28s} pred {mov:+.2f} r/g rating {tr:4d}   actual {a[0]:+.2f} r/g {a[1]}-{a[2]}")
    xs.append(mov); ys.append(a[0])
xs, ys = np.array(xs), np.array(ys)
xs_c = xs - xs.mean()
slope = (xs_c * (ys - ys.mean())).sum() / (xs_c ** 2).sum()
print("pred sd", xs.std().round(3), "actual sd", ys.std().round(3), "corr", np.corrcoef(xs, ys)[0, 1].round(3), "slope act~pred", round(slope, 2))
