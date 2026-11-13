"""R6 EDA part 6: hunting for further edges in the history (r6_data.csv, r6_rfqs.csv).

E1  jumps: are there event-sized moves in the history, and did RFQ sides before them predict their direction?
E2  dependence: are a customer's correct/incorrect draws independent across RFQs (same product / same interval)?
E3  accuracy by RFQ position in the interval, interval RFQ count, session time, product depth, size, side
E4  calibration of the aggregated signal: is the realised move linear in the prediction, or does it saturate?
E5  do customers react to the past (momentum / reversal in their sides)?
E6  RFQ composition: products, customers, sizes per interval (uniform?), duplicates
E7  the tick rounding of published prices (bps per tick) and the formula gap at the row level

    python round6/analysis/eda_edges.py
"""
import math
from pathlib import Path

import numpy as np
import pandas as pd

R6 = Path(__file__).resolve().parents[2] / "r6"
d = pd.read_csv(R6 / "r6_data.csv"); r = pd.read_csv(R6 / "r6_rfqs.csv"); rules = pd.read_csv(R6 / "r6_settlement_rules.csv")
prods = [c for c in d.columns if c.startswith("A")]
col = {p: i for i, p in enumerate(prods)}
P = d[prods].to_numpy(); L = np.log(P)
NR = len(L)
indep = [p for p in prods if (rules.loc[rules["product"] == p, "settlement"] == "LAST_PRICE").any()]
iix = {p: k for k, p in enumerate(indep)}
form = {}
for _, row in rules.iterrows():
    if row.settlement == "LAST_PRICE":
        continue
    terms = {}
    for x in row.settlement.split("+"):
        x = x.strip()
        if "*" in x:
            w, q = x.split("*"); terms[q.strip()] = terms.get(q.strip(), 0) + float(w)
        else:
            terms[x] = terms.get(x, 0) + 1.0
    form[row["product"]] = terms
depth = {}


def dep(p):
    if p not in depth:
        depth[p] = 0 if p not in form else 1 + max(dep(q) for q in form[p])
    return depth[p]


for p in prods:
    dep(p)
# W: product -> independent legs (linear weights)
n, m = len(prods), len(indep)
W = np.zeros((n, m))
for p in sorted(prods, key=lambda p: depth[p]):
    i = col[p]
    if p not in form:
        W[i, iix[p]] = 1.0
    else:
        for q, w in form[p].items():
            W[i] += w * W[col[q]]

ROSTER = {"UU9Y": 0.560, "FR3J": 0.556, "CJ2K": 0.537, "AC8U": 0.510, "QH3B": 0.508, "VZ2N": 0.510,
          "SV6O": 0.495, "WC8J": 0.498, "ZB2X": 0.497, "CE3M": 0.434, "TJ3G": 0.435, "TN8B": 0.452}
t = r.interval_id.to_numpy(); j = r.product_id.map(col).to_numpy(); s = np.where(r.side == "BUY", 1, -1)
base = 10 * (t - 1)
ok5 = base + 50 < NR
ret5 = np.full(len(r), np.nan); ret5[ok5] = L[base[ok5] + 50, j[ok5]] - L[base[ok5], j[ok5]]
agree = np.where(ok5, (np.sign(ret5) == s).astype(float), np.nan)
x = r.customer_id.map(ROSTER).to_numpy()
r["agree"] = agree; r["s"] = s; r["ret5"] = ret5; r["x"] = x
r["pos"] = r.order_id.str.split("-").str[1].astype(int)
cnt = r.groupby("interval_id").size()
r["n_int"] = r.interval_id.map(cnt)
r["depth"] = r.product_id.map(depth)
r["type"] = np.where(x > 0.52, "smart", np.where(x < 0.48, "dumb", "neutral"))


def hdr(s_):
    print("\n" + "=" * 100 + "\n" + s_ + "\n" + "=" * 100)


# ------------------------------------------------------------------------------------------------ E1 jumps
hdr("E1 jumps in the independent products (row and interval level)")
Li = L[:, [col[p] for p in indep]]
dr = np.diff(Li, axis=0)
sd_row = dr.std(0)
z = dr / sd_row
big = np.argwhere(np.abs(z) > 4.5)
print(f"row returns: sd {sd_row.mean() * 1e4:.1f} bps; |z|>4.5: {len(big)} (Gaussian expectation {2 * 0.5 * math.erfc(4.5 / math.sqrt(2)) * dr.size:.2f})")
print("kurtosis per product (mean, max):", round(float(((z ** 4).mean(0) - 3).mean()), 3), round(float(((z ** 4).mean(0) - 3).max()), 3))
for rr, jj in big[:20]:
    print(f"  row {rr + 1} (interval {(rr + 1) // 10 + 1}, row-in-int {(rr + 1) % 10}) {indep[jj]} z={z[rr, jj]:.2f}")
# interval-start rows only (events land at an interval start)
st = np.arange(10, NR, 10)
zs = (Li[st] - Li[st - 1]) / sd_row
print("interval-start row returns: sd ratio vs other rows", round(float(zs.std()), 3), " max |z|", round(float(np.abs(zs).max()), 2))
if len(big):
    print("RFQ sides on products exposed to each big move, in the 5 intervals before:")
    for rr, jj in big[:20]:
        k_land = (rr + 1) // 10 + 1
        leg = jj
        win = r[(r.interval_id >= k_land - 5) & (r.interval_id < k_land)]
        jw = win.product_id.map(col).to_numpy()
        expo = W[jw, leg]
        sel = expo != 0
        sc = (win.s.to_numpy() * (2 * win.x.to_numpy() - 1) * np.sign(expo))[sel]
        print(f"   {indep[leg]} int {k_land} move {np.sign(z[rr, jj]):+.0f}: n={sel.sum()} sum (2x-1)s = {sc.sum():+.3f}")

# ------------------------------------------------------------------------------------------------ E2 dependence
hdr("E2 are correctness draws independent? (pairs of RFQs with the same product and interval)")
g = r[ok5].groupby(["interval_id", "product_id"])
rows = []
for (k, p), sub in g:
    if len(sub) < 2:
        continue
    a = sub.agree.to_numpy(); c = sub.customer_id.to_numpy(); xx = sub.x.to_numpy()
    for u in range(len(sub)):
        for v in range(u + 1, len(sub)):
            rows.append((c[u] == c[v], a[u] == a[v], xx[u] * xx[v] + (1 - xx[u]) * (1 - xx[v])))
pr = pd.DataFrame(rows, columns=["same_cust", "both_same", "pred"])
for sc, sub in pr.groupby("same_cust"):
    print(f"same customer={sc}: pairs {len(sub)}, P(same correctness) {sub.both_same.mean():.4f} vs independent {sub.pred.mean():.4f}")
# same customer, same interval, products sharing a leg: sign agreement of their projected sides
print("same customer, same interval, different products: correlation of (agree - x) residuals")
res = []
for (k, c), sub in r[ok5].groupby(["interval_id", "customer_id"]):
    if len(sub) < 2:
        continue
    e = (sub.agree - sub.x).to_numpy()
    res.append(np.outer(e, e)[np.triu_indices(len(e), 1)].mean())
print("  mean pairwise residual product", round(float(np.mean(res)), 5), "(0 if independent; var of a residual ~0.25)")

# ------------------------------------------------------------------------------------------------ E3 accuracy by covariates
hdr("E3 accuracy (agreement with the 5-interval move) by covariates; smart / dumb / neutral")


def tab(key, bins=None):
    sub = r[ok5].copy()
    if bins is not None:
        sub[key] = pd.cut(sub[key], bins)
    out = sub.groupby([key, "type"], observed=True).agree.agg(["mean", "size"]).unstack("type")
    print(out.round(3).to_string())


print("-- by position of the RFQ in its interval (order id index)"); tab("pos", [0, 25, 50, 100, 150, 200, 300])
print("-- by number of RFQs in the interval"); tab("n_int", [0, 50, 100, 150, 200, 250, 301])
print("-- by session time (interval)"); tab("interval_id", [0, 50, 100, 150, 200, 250, 300])
print("-- by product depth"); tab("depth")
print("-- by size"); tab("quantity")
print("-- by side"); tab("side")

# ------------------------------------------------------------------------------------------------ E4 calibration
hdr("E4 calibration of the aggregated signal (projection onto the 50 legs)")
lp = L[:, [col[p] for p in indep]]
var_row = np.diff(lp, axis=0).var(0)
var_int = 10 * var_row
Pt = P  # prices at the RFQ's interval start
K = int(t.max())
pred = np.zeros((K + 6, m))             # expected 5-interval log move per leg, from the RFQs of interval k
npred = np.zeros((K + 6, m))            # number of signals (exposure-weighted)
for k in range(1, K + 1):
    sub = r[r.interval_id == k]
    if not len(sub):
        continue
    b0 = 10 * (k - 1)
    jj = sub.product_id.map(col).to_numpy()
    fi = P[b0, [col[p] for p in indep]]
    beta = W[jj] * fi[None, :] / P[b0, jj][:, None]
    vp = (beta ** 2) @ var_int
    amp = (2 * sub.x.to_numpy() - 1) * sub.s.to_numpy()
    unit = amp * np.sqrt(5 * vp) * math.sqrt(2 / math.pi)
    proj = beta * var_int[None, :] / vp[:, None] * unit[:, None]
    pred[k] = proj.sum(0)
    npred[k] = (np.abs(beta * var_int[None, :] / vp[:, None]) * np.abs(2 * sub.x.to_numpy() - 1)[:, None] > 0).sum(0)
ks = np.arange(1, K + 1)
okk = 10 * (ks - 1) + 50 < NR
real = np.array([lp[10 * (k - 1) + 50] - lp[10 * (k - 1)] for k in ks[okk]])
pr_ = pred[ks[okk]]
xs = pr_.ravel(); ys = real.ravel()
print(f"pooled slope {np.dot(xs, ys) / np.dot(xs, xs):.3f}, corr {np.corrcoef(xs, ys)[0, 1]:.4f}, sd pred {xs.std() * 1e4:.1f} bps, sd real {ys.std() * 1e4:.1f}")
q = pd.qcut(xs, 10, labels=False)
cal = pd.DataFrame({"q": q, "pred": xs * 1e4, "real": ys * 1e4}).groupby("q").mean()
cal["ratio"] = cal.real / cal.pred
print(cal.round(2).to_string())
# nonlinearity: regress real on pred and pred^3 (standardised)
zx = xs / xs.std()
A = np.c_[zx, zx ** 3]
coef = np.linalg.lstsq(A, ys, rcond=None)[0]
print("real ~ a z + b z^3 (z = pred/sd):", np.round(coef * 1e4, 3), "bps")
# conditional on the sign agreement of multiple signals: realised |move| vs |pred|
print("by |pred| decile: mean sign agreement and mean signed realised move")
aq = pd.qcut(np.abs(xs), 10, labels=False)
dd = pd.DataFrame({"aq": aq, "absp": np.abs(xs) * 1e4, "hit": np.sign(xs) == np.sign(ys), "sr": np.sign(xs) * ys * 1e4})
print(dd.groupby("aq").mean().round(3).to_string())

# ------------------------------------------------------------------------------------------------ E5 reaction to the past
hdr("E5 do customer sides depend on the past move? (corr of side with the previous 1 / 5 interval return)")
for lag in (10, 50):
    okp = base - lag >= 0
    past = np.full(len(r), np.nan); past[okp] = L[base[okp], j[okp]] - L[base[okp] - lag, j[okp]]
    for ty in ("smart", "dumb", "neutral"):
        mm = okp & (r.type == ty).to_numpy()
        print(f"  lag {lag // 10} int, {ty}: P(side = sign(past)) {np.mean(np.sign(past[mm]) == s[mm]):.4f}  n={mm.sum()}")

# ------------------------------------------------------------------------------------------------ E6 composition
hdr("E6 RFQ composition")
print("RFQs per interval: mean", round(cnt.mean(), 1), "min", cnt.min(), "max", cnt.max(), " (uniform 0..300 => mean 150, sd 87):", round(cnt.std(), 1))
print("zero-RFQ intervals:", int((cnt == 0).sum()), "of", r.interval_id.max(), " intervals missing:", sorted(set(range(1, r.interval_id.max() + 1)) - set(cnt.index))[:20])
print("customers:", r.customer_id.value_counts().to_dict())
print("sizes:", r.quantity.value_counts().to_dict())
print("share indep products:", round(r.product_id.isin(indep).mean(), 4), "expected 50/300 =", round(50 / 300, 4))
pc = r.product_id.value_counts()
print("per-product count: mean", round(pc.mean(), 1), "sd", round(pc.std(), 1), "(Poisson sd", round(math.sqrt(pc.mean()), 1), ")")
dup = r.groupby(["interval_id", "product_id"]).size()
print("same product twice in an interval:", int((dup > 1).sum()), "pairs")
# does a customer's side relate to the side of other customers in the same interval-product? (herding)
print("side balance per interval: mean share BUY", round((r.side == "BUY").mean(), 4))

# ------------------------------------------------------------------------------------------------ E7 ticks and gaps
hdr("E7 tick size in bps and row-level formula gaps")
tick_bps = 0.01 / P.mean(0) * 1e4
print("tick in bps: indep mean", round(tick_bps[[col[p] for p in indep]].mean(), 2), " formula mean", round(np.delete(tick_bps, [col[p] for p in indep]).mean(), 2),
      " max", round(tick_bps.max(), 2))
print("price level: min", round(P.min(), 2), "max", round(P.max(), 2))
