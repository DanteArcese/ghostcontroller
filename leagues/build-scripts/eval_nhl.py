import json, sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import numpy as np, pandas as pd
from zovr_hockey import team_mov, ovr
d = json.load(open(sys.argv[1])); season = d["startingSeason"]
T = pd.read_csv(sys.argv[2] + "/Teams.csv"); T = T[(T.lgID == "NHL") & (T.year == season - 1)]
names = {t["tid"]: t["region"] + " " + t["name"] for t in d["teams"] if not t.get("disabled")}
ro = {}
for p in d["players"]:
    if p["tid"] >= 0:
        r = [x for x in p["ratings"] if x["season"] == season][-1]
        ro.setdefault(p["tid"], []).append(r)
act = {r["name"]: ((r["GF"] - r["GA"]) / r["G"], r["W"], r["L"], r["T"]) for _, r in T.iterrows()}
xs, ys = [], []
for tid, rl in sorted(ro.items(), key=lambda kv: -team_mov(kv[1])):
    m = team_mov(rl); a = act[names[tid]]
    print(f"{names[tid]:26s} pred {m:+.2f} g/g  actual {a[0]:+.2f} g/g {a[1]}-{a[2]}-{a[3]}  n={len(rl)}")
    xs.append(m); ys.append(a[0])
xs, ys = np.array(xs), np.array(ys)
print("pred mean", xs.mean().round(2), "pred sd", xs.std().round(3), "actual sd", ys.std().round(3), "corr", np.corrcoef(xs, ys)[0, 1].round(3))
