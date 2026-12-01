"""Live R8: each customer's accuracy by horizon against the kit's, and signal slope by construction. Read-only diagnostic."""
import sys, gc, math
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from live8_deep import IDS, IX, NI, bot, load
d, sess = sys.argv[1], sys.argv[2:]
W, li, var, ro = bot(); A = {}; R = []
for s in sess:
    t = load(d, s); e = t[t.ex]
    last = e.groupby(["product_id", "interval_id"], observed=True).F.last().unstack().reindex(index=IDS, columns=range(1, NI + 1)).ffill(axis=1).bfill(axis=1)
    first = e.groupby(["product_id", "interval_id"], observed=True).F.first().unstack().reindex(index=IDS, columns=range(1, NI + 1)).bfill(axis=1).ffill(axis=1)
    lo, lc = np.log(first.to_numpy()), np.log(last.to_numpy()); del t, e; gc.collect()
    rf = pd.read_csv(f"{d}/sessions__session_{s}__rfq.csv"); p = rf.product_id.map(IX).to_numpy(); k = rf.interval_id.to_numpy() - 1
    sd = np.where(rf.customer_side == "BUY", 1, -1); c = rf.customer_id.to_numpy()
    for h in (3, 4, 5, 6, 7, 8):
        ok = k + h < NI
        mv = lo[p[ok], k[ok] + h] - lo[p[ok], k[ok]]
        for cid in ro:
            j = c[ok] == cid; a = A.setdefault((cid, h), [0, 0]); a[0] += (np.sign(mv[j]) == sd[ok][j]).sum(); a[1] += j.sum()
    # how stale is the close: first fair of the interval vs last of the one before
    R.append((np.std(lo[:, 1:] - lc[:, :-1]) * 1e4, np.std(np.diff(lo, axis=1)) * 1e4))
    print("done", s, flush=True, file=sys.stderr)
print("sd close->next open, sd open->open (bps)", np.mean(R, axis=0).round(1))
df = pd.DataFrame({h: {c: A[(c, h)][0] / A[(c, h)][1] for c in ro} for h in (3, 4, 5, 6, 7, 8)}); df["kit(train)"] = pd.Series(ro); df["n"] = [A[(c, 6)][1] for c in df.index]
print(df.round(4).sort_values("kit(train)").to_string())
q = df.copy(); dv = (q[6] - .5); kv = q["kit(train)"] - .5; print("slope of live on kit deviation:", round(float((dv * kv).sum() / (kv * kv).sum()), 3))
