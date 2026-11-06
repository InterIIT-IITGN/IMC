"""Check that synthetic flow sessions (market.FlowSynth) reproduce the R5 history's customer-flow statistics:
the per-RFQ markout of the product by customer type and size, the type-demand -> base-move regression, and the price statistics.
    python round5/sim/validate_flow.py [--sessions 6]
"""
import argparse, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from round5.sim import market as M  # noqa: E402
from round5.sim.kit import load_history, load_kit  # noqa: E402

TICKS = 10


def markouts(X, iv, prod, side, qty, groups, sd):
    out = {}
    for lab, (a, b) in {"0->9": (0, 9), "10->20": (10, 20)}.items():
        r0 = (iv - 1) * TICKS; ok = r0 + b < len(X)
        mv = (X[(r0 + b)[ok], prod[ok]] - X[(r0 + a)[ok], prod[ok]]) / sd[prod[ok]] * side[ok]
        for g in M.GROUPS:
            m = groups[ok] == g
            out[(lab, g, "all")] = mv[m].mean()
            out[(lab, g, "10")] = mv[m & (qty[ok] == 10)].mean()
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--sessions", type=int, default=6); a = ap.parse_args()
    K = load_kit("r5"); X, q = load_history("r5")
    p = M.load(M.HERE / "synth_r5.json"); F = M.FlowSynth(K, p, p["flow"])
    sd_h = np.diff(X[:1800], axis=0).std(0)
    grp_h = np.array([p["flow"]["types"].get(c, "normal") for c in q["customer"]])
    mh = markouts(X[:1800], q["interval"][q["interval"] <= 175], q["product"][q["interval"] <= 175],
                  q["side"][q["interval"] <= 175], q["qty"][q["interval"] <= 175], grp_h[q["interval"] <= 175], sd_h)
    acc = {}; betas = []; tick = []; gaps = []
    rng = np.random.default_rng(11)
    for s in range(a.sessions):
        n_int = 100; T = n_int * TICKS + 4
        Xs, R = F.path_and_rfqs(T, n_int, rng)
        iv = np.concatenate([[k] * len(R[k][3]) for k in R]); cu = np.concatenate([R[k][0] for k in R])
        pr = np.concatenate([R[k][1] for k in R]); sdd = np.concatenate([R[k][2] for k in R]); qt = np.concatenate([R[k][3] for k in R])
        grp = np.array([p["flow"]["types"][c] for c in cu])
        m = markouts(Xs, iv, pr, sdd, qt, grp, sd_h)
        for k, v in m.items():
            acc.setdefault(k, []).append(v)
        f = M.fit_flow(K, Xs, {"interval": iv, "customer": cu, "product": pr, "side": sdd, "qty": qt}, rows=(0, T - 4))
        betas.append([f["beta"][g] for g in M.GROUPS])
        tick.append(np.median(np.diff(Xs[:, K.base], axis=0).std(0) / sd_h[K.base]))
        g_s = (Xs - K.fair(Xs))[:, K.formula].std(0); g_h = (X[:1800] - K.fair(X[:1800]))[:, K.formula].std(0)
        gaps.append(np.median(g_s / g_h))
    print("per-RFQ markout of the product (tick sd, customer's direction)   history (train)   synthetic flow")
    for k in mh:
        print(f"  {k[0]:7s} {k[1]:6s} size {k[2]:3s}   {mh[k]:+.3f}   {np.mean(acc[k]):+.3f}")
    fh = p["flow"]["beta"]; b = np.mean(betas, 0)
    for gi, g in enumerate(M.GROUPS):
        print(f"  impact beta {g:6s} history {np.round(fh[g], 3)}  recovered from synthetic {np.round(b[gi], 3)}")
    print("  base tick sd synthetic / history (median) %.3f; formula gap sd ratio %.3f" % (np.mean(tick), np.mean(gaps)))


if __name__ == "__main__":
    main()
