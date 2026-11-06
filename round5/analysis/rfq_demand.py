"""Does aggregate customer demand predict prices? Per product: net signed RFQ quantity of the interval (all customers, from the
interval's first row), decayed; also propagated to descendants through M (a parent's move moves its children) and to bases.
Corr with future product moves; agreement with leaders; book with gap + c x demand.

    python round5/analysis/rfq_demand.py
"""
import csv, os, sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import book_backtest as BB  # noqa: E402
import leader_book as LB  # noqa: E402
import gap_offset as GO  # noqa: E402
import resid_model as RM  # noqa: E402
F, NB, N, SD, W, M = BB.F, BB.NB, BB.N, BB.SD, BB.F["W"], RM.M
IDX = {k: i for i, k in enumerate(BB.IDS)}


def demand(s, T, signed_by=None):
    imp = np.zeros((T, N))
    for r in csv.DictReader(open(f"{s}/rfq.csv")):
        t = (int(r["interval_id"]) - 1) * 10
        if t < T:
            w = 1. if signed_by is None else signed_by.get(r["customer_id"], 0.)
            imp[t, IDX[r["product_id"]]] += w * (1 if r["customer_side"] == "BUY" else -1) * float(r["quantity"])
    return imp


def decay(imp, tau):
    lam = np.exp(-1 / tau); S = np.zeros_like(imp); acc = np.zeros(imp.shape[1])
    for t in range(len(imp)): acc = lam * acc + imp[t]; S[t] = acc
    return S


def main():
    ss = [s for s in BB.sessions() if os.path.exists(f"{s}/rfq.csv")]
    data = [BB.load(s) for s in ss]
    print(f"{len(ss)} sessions")
    imps = [demand(s, len(X)) for s, (X, _, _) in zip(ss, data)]
    for tau in (10, 50, 200):
        for prop in ("own", "M"):
            cs = {h: [] for h in (10, 50, 100)}
            for (X, _, _), imp in zip(data, imps):
                S = decay(imp, tau); S = S @ M.T if prop == "M" else S
                for h in cs:
                    fut = X[h:] - X[:-h]
                    cs[h].append(np.corrcoef((S[:-h, NB:] / SD[NB:]).ravel(), (fut[:, NB:] / SD[NB:]).ravel())[0, 1])
            print(f"  tau {tau:<4} {prop:<4} corr with future move: " + ", ".join(f"h{h} {np.mean(v):+.4f} (pos in {np.mean(np.array(v) > 0):.0%})" for h, v in cs.items()))
    for team in ("7669", "3089"):
        ag = []
        for s in LB.sessions()[:8]:
            if not os.path.exists(f"{s}/rfq.csv"): continue
            X, pos, _, _ = LB.load(s, team); S = decay(demand(s, len(X)), 50) @ M.T
            P = pos[50:-20, NB:]; a = S[50:-20, NB:]; ok = (P != 0) & (a != 0)
            ag.append(np.mean(np.sign(P[ok]) == np.sign(a[ok])))
        print(f"team {team}: sign(pos)=sign(demand) {np.mean(ag):.3f}")


if __name__ == "__main__":
    main()
