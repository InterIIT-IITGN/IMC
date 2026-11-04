"""Reverse-engineer a team's R4 book from the official trades: positions over time vs candidate gap signals.

    python round5/analysis/leader_book.py [TEAM] [--sessions 3]
"""
import collections, csv, glob, os, sys
import numpy as np
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "round5")); sys.path.insert(0, str(ROOT))
from formulas import compile_rules  # noqa: E402
from r4.r4_exchange import PRODUCT_SPECS as SP  # noqa: E402

F = compile_rules(rnd="r4"); IDS = F["ids"]; NB = len(F["roots"]); IDX = {k: i for i, k in enumerate(IDS)}
A = np.zeros((len(IDS), len(IDS))); C0 = np.zeros(len(IDS))
for i, k in enumerate(IDS[NB:], NB):
    for j, v in F["local"][k].items():
        if j in IDS: A[i, IDS.index(j)] = v
        elif j == "constant": C0[i] = v
D = ROOT / "r4" / "official" / "sessions"


def sessions():
    return [os.path.dirname(x) for x in sorted(glob.glob(str(D / "session_*" / "trades.csv")))
            if os.path.exists(os.path.dirname(x) + "/exchange_prices.csv")]


def load(s, team):
    px = list(csv.DictReader(open(f"{s}/exchange_prices.csv")))
    X = np.array([[float(r[k]) for k in IDS] for r in px])
    ver = [int(r["price_version"]) for r in px]
    ev = collections.defaultdict(list)
    for t in csv.DictReader(open(f"{s}/trades.csv")):
        if t["team"] == team:
            ev[int(t["price_version"])].append((IDX[t["product_id"]], (1 if t["side"] == "BUY" else -1) * float(t["quantity"]),
                                                t["counterparty"]))
    pos = np.zeros_like(X); cur = np.zeros(len(IDS))
    for r, v in enumerate(ver):
        for i, q, _ in ev.get(v, []): cur[i] += q
        pos[r] = cur
    return X, pos, ev, ver


def main():
    team = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else "7669"
    out = collections.defaultdict(list)
    for s in sessions()[:3]:
        X, pos, ev, ver = load(s, team)
        T = len(X); m = slice(50, T - 20)
        G = (X[:, :NB] @ F["W"].T + F["c"]) - X           # total gap (+ = exchange below fair)
        L = (X @ A.T + C0) - X; L[:, :NB] = 0             # local gap
        sd_g = G[:, NB:].std(0); sd_l = L[:, NB:].std(0) + 1e-9
        P = pos[m][:, NB:]
        cand = {"total gap": G[:, NB:], "local gap": L[:, NB:]}
        for lag in (1, 3, 10):
            cand[f"total gap lag {lag}"] = np.vstack([np.zeros((lag, G.shape[1] - NB)), G[:-lag, NB:]])
        for name, S in cand.items():
            S = S[m]; ok = np.abs(S) > 0
            out[name].append(np.mean(np.sign(P)[ok] == np.sign(S)[ok]))
        # flips: gap (in sd units) at the rows where the position changes sign
        dP = np.sign(P[1:]) != np.sign(P[:-1])
        rr, cc = np.nonzero(dP)
        out["flip |total gap|/sd"].extend(np.abs(G[m][1:, NB:][rr, cc]) / sd_g[cc])
        out["flip |local gap|/sd"].extend(np.abs(L[m][1:, NB:][rr, cc]) / sd_l[cc])
        out["flip total gap has new sign"].extend(np.sign(G[m][1:, NB:][rr, cc]) == np.sign(P[1:][rr, cc]))
        out["flip local gap has new sign"].extend(np.sign(L[m][1:, NB:][rr, cc]) == np.sign(P[1:][rr, cc]))
        out["flips/product/session"].append(dP.sum() / P.shape[1])
        n_c = sum(1 for v in ev.values() for x in v if x[2] == "customer")
        out["customer fills"].append(n_c)
    print(f"team {team}")
    for k, v in out.items():
        v = np.array(v, dtype=float)
        print(f"  {k:<32} mean {v.mean():.3f}" + (f"  median {np.median(v):.3f}  p10 {np.percentile(v, 10):.3f}  p90 {np.percentile(v, 90):.3f}" if len(v) > 10 else ""))


if __name__ == "__main__":
    main()
