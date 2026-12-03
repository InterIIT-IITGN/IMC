"""Paired fills per session by notional bucket vs the first bot (diagnostic only, not a ranking tool).

    python3 round9/analysis/large_pair.py out/bt9_h raj_v3,sz_c4s,...
"""
import sys, glob, os
import numpy as np, pandas as pd
import os.path as _p; _R = _p.dirname(_p.dirname(_p.dirname(_p.abspath(__file__)))); sys.path.insert(0, _p.join(_R, "round9", "analysis")); sys.path.insert(0, _R)
from flow_size_diag import one
from round8.backtest.gen_session import Fit
d0, bots = sys.argv[1], sys.argv[2].split(",")
fit = Fit("r9")
rows = []
for d in sorted(glob.glob(os.path.join(d0, "s*"))):
    if not os.path.exists(os.path.join(d, "trades.csv")): continue
    m = one(d, fit, "r9"); m = m[m.dealer_id.notna()]
    for q in range(4):
        x = m[m.bucket == q]
        c = x.dealer_id.value_counts()
        rows.append({"s": d, "q": q, **{b: c.get(b, 0) for b in bots}})
D = pd.DataFrame(rows)
base = bots[0]
for q in range(4):
    x = D[D.q == q]
    out = []
    for b in bots[1:]:
        dd = x[b] - x[base]
        out.append(f"{b} {dd.mean():+.0f} (t {dd.mean()/(dd.std(ddof=1)/np.sqrt(len(dd))):+.1f})")
    print(f"Q{q+1}: {base} {x[base].mean():.0f}/s; " + "; ".join(out))
x = D[D.q >= 2].groupby("s")[bots].sum()
print("Q3+Q4: " + "; ".join(f"{b} {(x[b]-x[base]).mean():+.0f} (t {(x[b]-x[base]).mean()/((x[b]-x[base]).std(ddof=1)/np.sqrt(len(x))):+.1f})" for b in bots[1:]))
