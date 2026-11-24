"""Offline: does conditioning each RFQ's remaining predicted move on the product's observed move since the RFQ (the
"bridge" rule) predict the legs better than the bot's linear decay? (true fair prices, r8train generator, no bots)

Customer model (pure sign): side = sign(X + Y) with probability x, X = move since the RFQ (observed, a intervals),
Y = move still to come (h - a intervals). Then E[Y | side, X] ~= (2x - 1) side 2 sd_Y phi(X / sd_Y), i.e. the bot's
amp x sqrt((h - a) / h) x exp(-X^2 / (2 (h - a) vp)), whose mean over X is the bot's linear amp x (h - a) / h.

Prints, per predictor, the share of the realised leg moves it explains (sum(P R)^2 / (sum P^2 sum R^2)) for the next
1 and the next 3 intervals, and the ratio bridge / linear.
"""
import copy, json, math, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from round6.sim import run as R  # noqa: E402
from round6.sim.market6 import synth_session, TICKS  # noqa: E402
sys.path.insert(0, str(ROOT / "round8" / "agents" / "signal"))
import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location("sb", str(ROOT / "round8/final_submission/3089_round8.py"))
SB = importlib.util.module_from_spec(spec); spec.loader.exec_module(SB)

H = 6


def main(n_sessions=12, n_int=300, seed=72000, acc_mult=1.0, fair_noise_bps=0.0):
    K, _ = R.kit("r8")
    Kt = copy.copy(K); Kt.name = "r8train"
    roster = json.loads((ROOT / "round8" / "constants_r8.json").read_text())["roster_train_h6"]
    legs = K.indep_ids
    W = K.W                                           # products x legs
    leg_var = np.array([(SB.VOL_BPS[p] / 1e4) ** 2 for p in legs])
    acc = {"lin": [0.0, 0.0, 0.0], "br": [0.0, 0.0, 0.0]}
    acc3 = {"lin": [0.0, 0.0, 0.0], "br": [0.0, 0.0, 0.0]}
    rng = np.random.default_rng(seed + 5)
    for s in range(n_sessions):
        S = synth_session(Kt, n_int, seed + s, roster=roster, horizon=H, rfq_max=K.rfq_max, n_events=9,
                          event_mean=(0.5, 1.5), event_window=10, event_informed=False, acc_mult=acc_mult)
        Fo = np.array([S.fair[TICKS * (k - 1)] for k in range(1, n_int + H + 2)])   # Fo[k-1] = fair at open of k
        if fair_noise_bps:
            Fo = Fo * np.exp(rng.normal(0, fair_noise_bps / 1e4, Fo.shape))
        Lo = np.log(Fo[:, K.indep])
        rec = {}                                      # interval -> (pi, contrib rows, vp)
        for k in range(1, n_int + 1):
            F = Fo[k - 1]; Lk = F[K.indep]
            beta = W * Lk[None, :] / F[:, None]
            vp_all = (beta ** 2) @ leg_var
            orders = S.orders.get(k) or []
            if orders:
                pi = np.array([K.idx[o["product_id"]] for o in orders])
                sd = np.array([1.0 if o["side"] == "BUY" else -1.0 for o in orders])
                x = np.array([roster[o["customer_id"]] for o in orders])
                vp = vp_all[pi]
                amp = (2 * x - 1) * sd * math.sqrt(2 / math.pi) * np.sqrt(H * vp)
                rows = beta[pi] * (amp / vp)[:, None] * leg_var[None, :]
                rec[k] = (pi, rows, vp)
            if k + 3 > n_int:
                continue
            P_lin = np.zeros(len(legs)); P_br = np.zeros(len(legs))
            for a in range(H):
                r = rec.get(k - a)
                if r is None:
                    continue
                pi, rows, vp = r
                P_lin += rows.sum(0) * (H - a) / H
                if a == 0:
                    P_br += rows.sum(0)
                else:
                    X = np.log(F[pi] / Fo[k - a - 1][pi])
                    f = math.sqrt((H - a) / H) * np.exp(-X ** 2 / (2 * (H - a) * vp))
                    P_br += (rows * f[:, None]).sum(0)
            R1 = Lo[k] - Lo[k - 1]                    # next interval: open k -> open k+1
            R3 = Lo[k + 2] - Lo[k - 1]
            for nm, P in (("lin", P_lin), ("br", P_br)):
                acc[nm][0] += float(P @ R1); acc[nm][1] += float(P @ P); acc[nm][2] += float(R1 @ R1)
                acc3[nm][0] += float(P @ R3); acc3[nm][1] += float(P @ P); acc3[nm][2] += float(R3 @ R3)
    out = {}
    for lab, A in (("next1", acc), ("next3", acc3)):
        ev = {nm: v[0] ** 2 / (v[1] * v[2]) for nm, v in A.items()}
        slope = {nm: v[0] / v[1] for nm, v in A.items()}
        out[lab] = ev
        print(f"{lab}: explained lin {ev['lin'] * 1e4:.2f}e-4 (slope {slope['lin']:.2f})  bridge {ev['br'] * 1e4:.2f}e-4 "
              f"(slope {slope['br']:.2f})  ratio {ev['br'] / ev['lin']:.3f}")
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--sessions", type=int, default=12)
    ap.add_argument("--noise", type=float, default=0.0); ap.add_argument("--seed", type=int, default=72000)
    a = ap.parse_args()
    main(n_sessions=a.sessions, seed=a.seed, fair_noise_bps=a.noise)
