"""Is the simulator's informed-customer model as strong as the history? Same statistics on real and synthetic data.

For a history-sized sample (30 session-length windows, 20 RFQs per interval) report, for the informed set:
  lead  = t of the pooled flow on the next-h-tick factor move (h = 50), per-interval regression, Newey-West
  lag   = t of the flow on the PAST 30-tick move (positive = the informed side follows the trend already visible)
  joint = t of the flow controlling for momentum (EWMA hl 20) on the next 10-tick move
Synthetic: 20 replications, each a fresh 30-session sample; mean and sd of each t across replications.

    python round3/analysis/calib_flow.py
"""
import math
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round3.sim import r3sim as S  # noqa: E402

TOUCH = {"A": ("A", "C"), "B": ("B", "C")}


def nw(x, y, lag):
    x = np.asarray(x, float); y = np.asarray(y, float)
    if x.ndim == 1:
        x = x[:, None]
    xtx = np.linalg.inv(x.T @ x)
    b = xtx @ x.T @ y
    u = x * (y - x @ b)[:, None]
    s = u.T @ u
    for L in range(1, lag + 1):
        g = u[L:].T @ u[:-L]
        s += (1 - L / (lag + 1)) * (g + g.T)
    return b, b / np.sqrt(np.diag(xtx @ s @ xtx))


def stats(sessions, ids):
    """sessions: list of (prices {A,B: array}, rfqs [(interval 1-based, cid, pid, side, qty)])."""
    lead_x, lead_y, lag_x, lag_y, jx, jy = [], [], [], [], [], []
    l = 0.5 ** (1 / 20)
    for px, rfqs in sessions:
        sd = {x: np.std(np.diff(px[x])) for x in "AB"}
        fl = {x: np.zeros(S.INTERVALS + 1) for x in "AB"}
        for iv, cid, pid, side, q in rfqs:
            if cid in ids:
                for x in "AB":
                    if pid in TOUCH[x]:
                        fl[x][iv] += 1 if side == "BUY" else -1
        for x in "AB":
            p = px[x]
            m = 0.0
            mom = np.zeros(len(p))
            for t in range(1, len(p)):
                m = l * m + (1 - l) * (p[t] - p[t - 1]); mom[t] = m / sd[x]
            f = 0.0
            for iv in range(1, S.INTERVALS + 1):
                r0, rm = 10 * (iv - 1), 10 * iv - 1
                f = 0.9 * f + fl[x][iv]
                if rm + 50 < len(p):
                    lead_x.append(fl[x][iv]); lead_y.append(p[rm + 50] - p[rm])
                if r0 >= 30:
                    lag_x.append(fl[x][iv]); lag_y.append(p[r0] - p[r0 - 30])
                if r0 + 10 < len(p):
                    jx.append((mom[r0], f)); jy.append(p[r0 + 10] - p[r0])
    return (nw(lead_x, lead_y, 5)[1][0], nw(lag_x, lag_y, 3)[1][0], nw(jx, jy, 1)[1][1])


def history():
    import csv
    D = list(csv.DictReader(open(ROOT / "r3" / "r3_data.csv")))
    P = {k: np.array([float(r[k]) for r in D]) for k in "AB"}
    R = list(csv.DictReader(open(ROOT / "r3" / "r3_rfqs.csv")))
    out = []
    for s in range(0, 2900, 100):
        iv0 = s // 10
        rf = [(int(r["interval_id"]) - iv0, r["customer_id"], r["product_id"], r["side"], 1)
              for r in R if iv0 < int(r["interval_id"]) <= iv0 + 10]
        out.append(({x: P[x][s:s + S.SETTLE_ROW + 1] for x in "AB"}, rf))
    return out


def synth(rep, n=29, rfqs=20, drift_share=None, **ckw):
    """n synthetic sessions; RFQs are generated interval by interval before that interval's ticks (as in the engine)."""
    out = []
    impact = ckw.get("mode") == "impact"
    if drift_share is None:
        drift_share = S.IMPACT_DRIFT_SHARE if impact else 1.0
    for i in range(n):
        seed = 50_000 + rep * 1000 + i
        rows = S.LazyPath(seed, drift_share=drift_share)
        rows[0]
        cust = S.RosterCustomers(rows, seed=seed, orders_per_interval=rfqs, **ckw)
        rf = []
        for iv in range(1, S.INTERVALS + 1):
            _, orders = cust.generate(iv, None, None, None)
            rf += [(iv, o.customer_id, o.product_id, o.side, o.quantity) for o in orders]
            rows[S.TICKS * iv]
        out.append(({x: np.array([rows[j][x] for j in range(len(rows))]) for x in "AB"}, rf))
    return out


def vr100(sessions):
    """variance ratio at 100 ticks of the log factor moves (all A and B session moves vs 100 x the tick variance)."""
    v1, v100 = [], []
    for px, _ in sessions:
        for x in "AB":
            lp = np.log(px[x][:101])
            v1 += list(np.diff(lp)); v100.append(lp[100] - lp[0])
    return np.mean(np.square(v100)) / (100 * np.var(v1))


def main():
    fit = set(S.FITTED_INFORMED)
    h = stats(history(), fit)
    print(f"history (29 windows): lead t {h[0]:+.1f}  lag t {h[1]:+.1f}  joint t {h[2]:+.1f}")
    hv = vr100(history())
    print(f"           VR100 {hv:.2f}")
    cases = [("lookahead acc .58", {}), ("lookahead acc .54", {"accuracy": 0.54})]
    cases += [(f"impact {k} share {sh}", {"mode": "impact", "impact": k, "drift_share": sh})
              for k, sh in ((0.022, 0.77), (0.03, 0.6), (0.015, 0.9))]
    for name, ckw in cases:
        samples = [synth(k, **ckw) for k in range(12)]
        r = np.array([stats(sm, fit) for sm in samples])
        v = np.mean([vr100(sm) for sm in samples])
        print(f"synth {name:<24} lead t {r[:,0].mean():+.1f} ({r[:,0].std():.1f})  lag t {r[:,1].mean():+.1f} ({r[:,1].std():.1f})"
              f"  joint t {r[:,2].mean():+.1f} ({r[:,2].std():.1f})  VR100 {v:.2f}")


if __name__ == "__main__":
    main()
