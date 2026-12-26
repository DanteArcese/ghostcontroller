"""Python port of ZenGM hockey player ovr and team ovr (approximate depth)."""
INFO = {
    "C": dict(hgt=1, stre=2, spd=4, endu=1, pss=4, wst=2, sst=2, stk=4, oiq=4, chk=2, blk=2, fcf=4, diq=2),
    "W": dict(hgt=1, stre=1, spd=1, endu=1, pss=1, wst=4, sst=4, stk=1, oiq=2, chk=1, blk=1, diq=1),
    "D": dict(hgt=1.5, stre=4, spd=1, endu=1, pss=1, wst=2, sst=4, stk=1, oiq=1, chk=4, blk=4, diq=4),
    "G": dict(glk=1),
}


def ovr(r, pos):
    info = INFO[pos]
    x = sum(c * r[k] for k, c in info.items()) / sum(info.values())
    if pos == "C":
        x += 5
    elif pos == "W":
        x += 2
    elif pos == "G":
        x += -0.2 * r["glk"]
    x = -10 + x * 100 / 80
    return max(0, min(100, round(x)))


W = {"C": [0.01062436, 0.0118963, 0.01141282, 0.00359347],
     "W": [0.00802799, 0.00832277, 0.00866636, 0.01008319, 0.00829227, 0.00416982, 0.00298089, 0.00208876],
     "D": [0.00724259, 0.0083376, 0.00655347, 0.0074967, 0.0069662, 0.0031725],
     "G": [0.02535527, 0.0062926]}


def team_mov(rl):
    tot = 0.0
    used = set()
    # each player counted once, at his best-fitting slot: fill G, D, C, W in turn
    for pos in ["G", "D", "C", "W"]:
        cands = sorted(((ovr(r, pos) - (0 if r["pos"] == pos else 15), i) for i, r in enumerate(rl) if i not in used), reverse=True)
        for w, (o, i) in zip(W[pos], cands):
            used.add(i)
            tot += w * ovr(rl[i], pos)
    return -9.269895772377641 + tot
