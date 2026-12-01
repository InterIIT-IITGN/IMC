"""R8 customer horizon at row (0.5 s) resolution, and per-customer accuracy at the peak.

    python round8/analysis/horizon_r8.py [r8|r7]
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round9.analysis.compare_rounds import load, _rfq_arrays, RPI

rn = sys.argv[1] if len(sys.argv) > 1 else "r9"
R = load(rn)
r, L, t, j, s, base = _rfq_arrays(R)
cust = r.customer_id.to_numpy()


def agree(rows_, m):
    ok = (base + rows_ < len(L)) & m
    ret = L[base[ok] + rows_, j[ok]] - L[base[ok], j[ok]]
    nz = ret != 0
    return (np.sign(ret[nz]) == s[ok][nz]).mean(), int(nz.sum())


ids = sorted(set(cust))
grid = list(range(10, 121, 2))
tab = pd.DataFrame({c: [agree(k, cust == c)[0] for k in grid] for c in ids}, index=grid)
dev = (tab - .5).abs()
inf = [c for c in ids if dev[c].max() > 0.03]
score = dev[inf].sum(axis=1)
print(f"{rn}: informed {inf}")
print("sum |agree-0.5| by rows ahead:\n" + " ".join(f"{k}:{v:.3f}" for k, v in score.items()))
pk = int(score.idxmax())
print(f"peak at {pk} rows = {pk / RPI:.1f} intervals")
out = []
for c in ids:
    a, n = agree(pk, cust == c)
    h1 = (t <= t.max() / 2)
    a1, _ = agree(pk, (cust == c) & h1); a2, _ = agree(pk, (cust == c) & ~h1)
    out.append(dict(cust=c, n=n, acc=round(a, 3), z=round((a - .5) / (.5 / np.sqrt(n)), 1), half1=round(a1, 3), half2=round(a2, 3),
                    peak_rows=int(dev[c].idxmax())))
print(pd.DataFrame(out).sort_values("acc").to_string(index=False))
# does the edge depend on |move|? (pure sign model check): agreement by tercile of |ret| for informed
ok = base + pk < len(L)
ret = np.where(ok, L[np.minimum(base + pk, len(L) - 1), j] - L[base, j], np.nan)
a = np.abs(ret)
qs = np.nanquantile(a, [1 / 3, 2 / 3])
for c in inf:
    m = (cust == c) & ok & (ret != 0)
    sgn = np.sign(tab[c].loc[pk] - .5)
    accs = [((np.sign(ret[m & b]) == s[m & b]).mean() - .5) * sgn for b in (a < qs[0], (a >= qs[0]) & (a < qs[1]), a >= qs[1])]
    print(f"  {c} edge by |move| tercile small/mid/large: " + " / ".join(f"{x:+.3f}" for x in accs))
