"""Bang-bang unhedged book on a multi-feature move predictor (predict.py features, OLS fitted on the R4 training rows), on the
official R4 sessions; and how often the leaders' positions agree with that predictor.

    python round5/analysis/rich_book.py
"""
import csv, sys
import numpy as np
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import predict as PR  # noqa: E402
import book_backtest as BB  # noqa: E402
import leader_book as LB  # noqa: E402

f, ids, nb, A, c0 = PR.setup("r4")
Xt = np.array([[float(r[k]) for k in ids] for r in list(csv.DictReader(open(ROOT / "r4" / "r4_data.csv")))[:1801]])


def fit(h):
    Z, y, names, scale = PR.design(Xt, h, f, nb, A, c0)
    b = np.linalg.lstsq(np.column_stack([Z, np.ones(len(y))]), y, rcond=None)[0]
    return b, names, scale


def predictor(X, b, names, scale):
    Fe = PR.features(X, f, nb, A, c0)
    Z = np.stack([Fe[k][:, nb:] / scale[k] for k in names], -1)
    return (Z @ b[:-1] + b[-1]) * scale["y"]          # expected move in price units, (T, formula)


def book(X, iv, settle, alpha_f, base_alpha, flip):
    T = len(X); pos = np.zeros(X.shape[1]); sgn = np.zeros(X.shape[1]); cash = 0.; fees = 0.
    closing = iv >= iv.max()
    for t in range(T):
        a = np.concatenate([base_alpha[t], alpha_f[t]])
        thr = flip * BB.FEE
        sgn[a > thr] = 1.; sgn[a < -thr] = -1.
        tgt = sgn * (BB.LIM_E if closing[t] else BB.LIM_I)
        d = tgt - pos
        if d.any():
            cash -= d @ X[t]; fe = np.abs(d) @ BB.FEE; cash -= fe; fees += fe; pos = tgt
    return cash + pos @ settle, fees


def main():
    ss = BB.sessions(); data = [BB.load(s) for s in ss]
    print(f"{len(ss)} sessions")
    for h in (5, 10, 20):
        b, names, scale = fit(h)
        print(f"h={h} coefs:", {k: round(float(v), 2) for k, v in zip(names, b)})
        P = [predictor(X, b, names, scale) for X, _, _ in data]
        for flip in (0., 1., 3., 6.):
            for bw in (0, 1):
                r = []
                for (X, iv, st), pf in zip(data, P):
                    # bases: momentum alpha (EWMA hl 50, beta .1, horizon h) if bw else flat
                    ema = np.zeros((len(X), nb)); lam = .5 ** (1 / 50)
                    for t in range(1, len(X)): ema[t] = lam * ema[t - 1] + (1 - lam) * (X[t, :nb] - X[t - 1, :nb])
                    ba = bw * .1 * h * ema if bw else np.zeros((len(X), nb))
                    r.append(book(X, iv, st, pf, ba, flip) if bw else book(X, iv, st, pf, np.zeros((len(X), nb)) - 1e9 * 0, flip))
                r = np.array(r)
                print(f"   flip {flip:<4} bases {'mom' if bw else 'flat?'}  book {r[:, 0].mean():>9,.0f}  fees {r[:, 1].mean():>7,.0f}  min {r[:, 0].min():>9,.0f}")
    # agreement with leaders
    b, names, scale = fit(10)
    for team in ("7669", "3089"):
        ag = []
        for s in LB.sessions():
            X, pos, _, _ = LB.load(s, team)
            pf = predictor(X, b, names, scale)[50:-20]; Pp = pos[50:-20, nb:]; ok = Pp != 0
            ag.append(np.mean(np.sign(Pp[ok]) == np.sign(pf[ok])))
        print(f"team {team}: sign(pos) = sign(rich predictor h=10) {np.mean(ag):.3f}")


if __name__ == "__main__":
    main()
