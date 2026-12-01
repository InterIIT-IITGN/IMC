"""Does a generated session look like the history? Same statistics as round8/EDA.md on both.

    python -m round8.backtest.check_gen [--seeds 3]
"""
import argparse
import tempfile
from pathlib import Path

import numpy as np

from round8.backtest.gen_session import Fit, read_history, write_session
from round8.backtest.hidden_live import settings


def stats(products, H, rfq_path, fit, horizon_rows=(40, 50, 60, 70, 80)):
    import csv
    L = np.log(H)
    ii = fit.ii
    r = np.diff(L[:, ii], axis=0)
    out = {"row vol bps (median)": 1e4 * np.median(r.std(axis=0)),
           "interval vol bps (median)": 1e4 * np.median(np.diff(L[::10, ii], axis=0).std(axis=0)),
           "row kurtosis (median)": float(np.median(((r - r.mean(0)) ** 4).mean(0) / r.var(0) ** 2)),
           "lag-1 interval autocorr (median)": float(np.median([np.corrcoef(x[1:], x[:-1])[0, 1] for x in np.diff(L[::10, ii], axis=0).T]))}
    col = {p: i for i, p in enumerate(products)}
    gaps = [L[:, col[f]] - np.log(H[:, idx] @ w) for f, (idx, w) in fit.legs.items()]
    out["mean |gap| bps"] = 1e4 * float(np.mean([np.abs(g).mean() for g in gaps]))
    out["gap lag-1 row autocorr (median)"] = float(np.median([np.corrcoef(g[1:], g[:-1])[0, 1] for g in gaps]))
    rows = list(csv.DictReader(open(rfq_path)))
    t = np.array([int(x["interval_id"]) for x in rows]); n_int = t.max()
    out["RFQs per interval (mean)"] = len(rows) / n_int
    j = np.array([col[x["product_id"]] for x in rows]); s = np.where(np.array([x["side"] for x in rows]) == "BUY", 1, -1)
    c = np.array([x["customer_id"] for x in rows]); base = 10 * (t - 1)
    acc = {}
    for h in horizon_rows:
        ok = base + h < len(L)
        ret = L[base[ok] + h, j[ok]] - L[base[ok], j[ok]]
        agree = np.sign(ret) == s[ok]
        acc[h] = {cid: float(agree[c[ok] == cid].mean()) for cid in sorted(set(c))}
    dev = {h: sum(abs(v - .5) for v in a.values() if abs(v - .5) > .03) for h, a in acc.items()}
    out["horizon peak (rows)"] = max(dev, key=dev.get)
    hz = max(dev, key=dev.get)
    ids = sorted(acc[hz], key=acc[hz].get)
    out["smart acc @peak (top 3)"] = " ".join(f"{k}:{acc[hz][k]:.3f}" for k in ids[-3:])
    out["dumb acc @peak (bottom 3)"] = " ".join(f"{k}:{acc[hz][k]:.3f}" for k in ids[:3])
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--seeds", type=int, default=3)
    p.add_argument("--round", default="r9")
    a = p.parse_args()
    fit = Fit(a.round)
    root = Path(__file__).resolve().parents[2]
    res = {"history": stats(fit.products, fit.H, root / a.round / f"{a.round}_rfqs.csv", fit)}
    with tempfile.TemporaryDirectory() as d:
        for s in range(a.seeds):
            o = Path(d) / str(s)
            write_session(o, 1000 + s, 400, settings(rn=a.round), rn=a.round, fit=fit)
            products, H = read_history(o / "data.csv")
            res[f"seed {1000 + s}"] = stats(products, H, o / "rfqs.csv", fit)
    keys = list(res["history"])
    print(f"{'':36}" + "".join(f"{k:>34}" for k in res))
    for k in keys:
        print(f"{k:36}" + "".join(f"{(f'{v[k]:.4g}' if isinstance(v[k], float) else str(v[k])):>34}" for v in res.values()))


if __name__ == "__main__":
    main()
