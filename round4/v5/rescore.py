"""Rescore matrix outputs: Raj-generator cells (3 seats) on the 23-team squared scale (ranks among the 3 bots, N = 23),
so every cell has the same point scale. Prints per-candidate cell points, mean, sd, min, mean - sd.

    python -m round4.v5.rescore out/v5/fresh_A.json [out/v5/fresh_B.json ...]
"""
import json
import statistics as st
import sys

from round4.sim import points as P


def main(paths):
    cells, order = {}, []
    for path in paths:
        d = json.load(open(path))
        for kind, label, scen, seed, dd in d["sessions"]:
            key = (label, f"{kind}:{scen}")
            cells.setdefault(key, []).append(dd)
            if f"{kind}:{scen}" not in order:
                order.append(f"{kind}:{scen}")
    labels = []
    for (label, _) in cells:
        if label not in labels:
            labels.append(label)
    print(f"{'candidate':10s} " + " ".join(f"{c.split(':')[1][:10]:>10s}" for c in order) + "   mean    sd   min mean-sd    pnl  sess-sd")
    out = {}
    for label in labels:
        pts, pnl, sds = [], [], []
        for c in order:
            rows = cells[(label, c)]
            table = {n: (st.mean(r[n]["pnl"] + r[n].get("extra", 0.) for r in rows), sum(r[n]["cust_notional"] for r in rows),
                         sum(r[n]["cust_trades"] for r in rows)) for n in rows[0]}
            s = P.score_round(table, n=23)
            pts.append(s["cand"]["total"])
            pnl.append(table["cand"][0])
            sds.append(st.pstdev([r["cand"]["pnl"] for r in rows]))
        m, sd = st.mean(pts), st.pstdev(pts)
        out[label] = {"cells": dict(zip(order, pts)), "mean": m, "sd": sd, "min": min(pts), "mean_minus_sd": m - sd,
                      "pnl": st.mean(pnl), "session_sd": st.mean(sds)}
        print(f"{label:10s} " + " ".join(f"{p:10.0f}" for p in pts) + f" {m:6.0f} {sd:5.0f} {min(pts):5.0f} {m - sd:7.0f} {st.mean(pnl):7.0f} {st.mean(sds):7.0f}")
    return out


if __name__ == "__main__":
    main(sys.argv[1:])
