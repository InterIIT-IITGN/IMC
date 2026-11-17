"""R7 kit data at short and long windows: tick -> interval -> session.

    python round7/analysis/multiscale.py [prices markout signal stack regime] [--round r6]

prices   variance ratios from 1 tick to ~half a session, tick autocorrelation, where in the interval the variance sits
markout  signed forward return (bps) after an RFQ by customer type, from 1 tick to 30 intervals, and the pre-RFQ return
signal   aggregated weighted RFQ flow vs forward returns at 1..30 intervals, and the increment after the horizon
stack    does flow from older intervals (lags 1..32) add to the newest interval's flow at predicting the next H intervals?
regime   stability over the session: quarters of the session, by customer type (agreement, markout, RFQ counts)
"""
import sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_r6_r7 import load, RPI  # noqa: E402

TYPES = {"r7": {"smart": {"VE4H", "XC0Y", "YW1W"}, "dumb": {"GW3U", "VS9Y", "GN9K"}},
         "r6": {"smart": {"UU9Y", "FR3J", "CJ2K"}, "dumb": {"CE3M", "TJ3G", "TN8B"}}}
HOR = {"r7": 4, "r6": 5}


def ctype(R, c):
    T = TYPES[R["rn"]]
    return "smart" if c in T["smart"] else "dumb" if c in T["dumb"] else "neutral"


def prices(R):
    L = R["L"]; ii = [R["col"][p] for p in R["indep"]]; ff = [R["col"][p] for p in R["form"]]
    for name, cols in (("independent", ii), ("formula", ff)):
        X = L[:, cols]
        v1 = np.var(np.diff(X, axis=0), axis=0)
        print(f"{name} ({len(cols)}): variance ratio var(h-tick ret) / (h x var(1-tick ret)), median [10%, 90%] over products")
        for h in (1, 2, 5, 10, 20, 40, 80, 160, 400, 800, 1500):
            r = X[h:] - X[:-h]
            vr = np.var(r, axis=0) / (h * v1)
            print(f"  h={h:5d} ticks ({h / RPI:6.1f} int): {np.median(vr):.3f} [{np.quantile(vr, .1):.3f}, {np.quantile(vr, .9):.3f}]")
        d1 = np.diff(X, axis=0)
        ac = [np.median([np.corrcoef(d1[:-k, i], d1[k:, i])[0, 1] for i in range(d1.shape[1])]) for k in range(1, 11)]
        print("  tick-return autocorr lags 1..10 (median):", " ".join(f"{a:+.3f}" for a in ac))
        pos = (np.arange(1, len(X)) - 1) % RPI  # tick index within the interval of each 1-tick return (0 = first step)
        share = np.array([np.mean(d1[pos == k] ** 2) for k in range(RPI)]); share /= share.sum()
        print("  share of variance by tick position within the interval:", " ".join(f"{s:.3f}" for s in share))
    # session-level: how big is the drift of each independent product over the whole history vs its interval noise
    li = L[::RPI][:, ii]; tot = li[-1] - li[0]; sd1 = np.std(np.diff(li, axis=0), axis=0)
    z = tot / (sd1 * np.sqrt(len(li) - 1))
    print(f"independent whole-history drift z = total / (sd1 sqrt(n)): mean {z.mean():+.2f}, sd {z.std():.2f} (RW: 0, 1)")
    hf = len(li) // 2
    a = li[hf] - li[0]; b = li[-1] - li[hf]
    print(f"first-half vs second-half return corr across products: {np.corrcoef(a, b)[0, 1]:+.3f} (trend persistence)")


def _rfq(R):
    r, L, col = R["r"], R["L"], R["col"]
    t = r.interval_id.to_numpy(); j = r.product_id.map(col).to_numpy(); s = np.where(r.side == "BUY", 1, -1)
    ty = np.array([ctype(R, c) for c in r.customer_id]); q = r.quantity.to_numpy()
    return r, L, t, j, s, RPI * (t - 1), ty, q


def markout(R):
    r, L, t, j, s, base, ty, q = _rfq(R)
    hs = [1, 2, 3, 5, 10, 15, 20, 30, 40, 50, 60, 80, 100, 150, 200, 300]
    print("signed forward log return after the RFQ (customer side x return, bps); + = moves the customer's way")
    print(f"{'ticks':>6s} {'int':>5s} " + " ".join(f"{k:>16s}" for k in ("smart", "dumb", "neutral")))
    for h in hs:
        ok = base + h < len(L); cells = []
        for k in ("smart", "dumb", "neutral"):
            m = ok & (ty == k)
            x = s[m] * (L[base[m] + h, j[m]] - L[base[m], j[m]]) * 1e4
            cells.append(f"{x.mean():+7.2f} ({x.std() / np.sqrt(len(x)):4.2f})")
        print(f"{h:6d} {h / RPI:5.1f} " + " ".join(f"{c:>16s}" for c in cells))
    print("before the RFQ (return from -h to the interval start, signed by side): do customers chase past moves?")
    for h in (10, 20, 40, 100):
        ok = base - h >= 0; cells = []
        for k in ("smart", "dumb", "neutral"):
            m = ok & (ty == k)
            x = s[m] * (L[base[m], j[m]] - L[base[m] - h, j[m]]) * 1e4
            cells.append(f"{x.mean():+7.2f} ({x.std() / np.sqrt(len(x)):4.2f})")
        print(f"{-h:6d} {-h / RPI:5.1f} " + " ".join(f"{c:>16s}" for c in cells))
    H = HOR[R["rn"]] * RPI
    print(f"by size, markout at the horizon ({H} ticks), bps:")
    for qq in sorted(set(q)):
        ok = (base + H < len(L)) & (q == qq)
        cells = []
        for k in ("smart", "dumb", "neutral"):
            m = ok & (ty == k); x = s[m] * (L[base[m] + H, j[m]] - L[base[m], j[m]]) * 1e4
            cells.append(f"{k} {x.mean():+6.2f}")
        print(f"  q{qq}: " + "  ".join(cells))
    isind = r.product_id.isin(R["indep"]).to_numpy()
    for nm, msk in (("independent", isind), ("formula", ~isind)):
        ok = (base + H < len(L)) & msk
        cells = []
        for k in ("smart", "dumb", "neutral"):
            m = ok & (ty == k); x = s[m] * (L[base[m] + H, j[m]] - L[base[m], j[m]]) * 1e4
            cells.append(f"{k} {x.mean():+6.2f}")
        print(f"  {nm:11s}: " + "  ".join(cells))


def _flow(R):
    r, L, t, j, s, base, ty, q = _rfq(R)
    w = np.where(ty == "smart", 1.0, np.where(ty == "dumb", -1.0, 0.0))
    n = R["d"]["round"].nunique(); NP = len(R["prods"])
    S = np.zeros((n + 2, NP)); np.add.at(S, (t, j), w * s * q)
    return S, L[::RPI], n


def signal(R):
    S, li, n = _flow(R)
    H = HOR[R["rn"]]
    print("weighted flow (smart +1, dumb -1, neutral 0, x size) of interval T vs log return from the start of T to T+h")
    print(f"{'h':>3s} {'corr':>7s} {'slope bps/unit':>15s} {'incr after H':>13s}")
    base_ret = None
    for h in (1, 2, 3, 4, 5, 6, 8, 10, 15, 20, 30):
        T = np.arange(1, n + 1 - h)
        Y = li[T - 1 + h] - li[T - 1]; X = S[T]; m = X != 0
        c = np.corrcoef(X[m], Y[m])[0, 1]; b = (X[m] @ Y[m]) / (X[m] @ X[m]) * 1e4
        inc = ""
        if h > H:
            Yi = li[T - 1 + h] - li[T - 1 + H]
            inc = f"{(X[m] @ Yi[m]) / (X[m] @ X[m]) * 1e4:+.3f}"
        print(f"{h:3d} {c:7.4f} {b:15.3f} {inc:>13s}")


def stack(R):
    """Regress the next-H return of each (interval, product) on flow summed over lag buckets."""
    S, li, n = _flow(R)
    H = HOR[R["rn"]]
    buckets = [(0, 0), (1, 1), (2, 3), (4, 7), (8, 15), (16, 31)]
    T = np.arange(33, n + 1 - H)
    Y = (li[T - 1 + H] - li[T - 1]).ravel() * 1e4
    cols = []
    for a, b in buckets:
        cols.append(sum(S[T - k] for k in range(a, b + 1)).ravel())
    X = np.column_stack([np.ones_like(Y)] + cols)
    beta, *_ = np.linalg.lstsq(X, Y, rcond=None)
    res = Y - X @ beta; s2 = res @ res / (len(Y) - X.shape[1])
    se = np.sqrt(np.diag(s2 * np.linalg.inv(X.T @ X)))
    print(f"next-{H}-interval return (bps) on weighted flow summed over lag buckets (lag 0 = flow of the interval itself)")
    for (a, b), bb, ss in zip(buckets, beta[1:], se[1:]):
        print(f"  lags {a:2d}-{b:2d}: {bb:+.4f} bps/unit (t {bb / ss:+.1f})")
    print("  note: flow at lags 1..H-1 is already partly priced in by the start of T; a negative coefficient = reversal")


def regime(R):
    r, L, t, j, s, base, ty, q = _rfq(R)
    n = t.max(); H = HOR[R["rn"]] * RPI
    print(f"session quarters: agreement at the horizon, markout bps, RFQ share by type")
    for k in range(4):
        m0 = (t > k * n / 4) & (t <= (k + 1) * n / 4) & (base + H < len(L))
        cells = []
        for c in ("smart", "dumb", "neutral"):
            m = m0 & (ty == c); ret = L[base[m] + H, j[m]] - L[base[m], j[m]]; nz = ret != 0
            ag = (np.sign(ret[nz]) == s[m][nz]).mean(); mk = (s[m] * ret).mean() * 1e4
            cells.append(f"{c} agree {ag:.3f} mk {mk:+5.2f} share {m.sum() / m0.sum():.2f}")
        print(f"  Q{k + 1}: " + " | ".join(cells))
    cnt = np.bincount(t, minlength=n + 1)[1:]
    print(f"RFQs per interval: mean {cnt.mean():.0f}, sd {cnt.std():.0f}, lag-1 autocorr {np.corrcoef(cnt[:-1], cnt[1:])[0, 1]:+.3f}, "
          f"corr with interval index {np.corrcoef(cnt, np.arange(n))[0, 1]:+.3f}")
    # per-customer: rolling accuracy over 50-interval windows (do customers switch type within a session?)
    print("per-customer agreement by 75-interval window (smart and dumb only):")
    for c in sorted(set(r.customer_id)):
        if ctype(R, c) == "neutral":
            continue
        row = []
        for a in range(0, n, 75):
            m = (r.customer_id == c).to_numpy() & (t > a) & (t <= a + 75) & (base + H < len(L))
            ret = L[base[m] + H, j[m]] - L[base[m], j[m]]; nz = ret != 0
            row.append(f"{(np.sign(ret[nz]) == s[m][nz]).mean():.3f}")
        print(f"  {c} ({ctype(R, c)}): " + " ".join(row))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    rn = "r6" if "--round" in sys.argv and sys.argv[sys.argv.index("--round") + 1] == "r6" else "r7"
    args = [a for a in args if a not in ("r6", "r7")] or ["prices", "markout", "signal", "stack", "regime"]
    R = load(rn)
    for a in args:
        print(f"\n===== {rn} {a} =====")
        globals()[a](R)
