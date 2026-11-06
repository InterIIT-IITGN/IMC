"""What do the leaders' BASE positions (and depth-1 products' exposure) follow?

    python round5/analysis/leader_bases.py TEAM ...
"""
import sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import leader_book as LB  # noqa: E402
F, NB, W, A, C0 = LB.F, LB.NB, LB.F["W"], LB.A, LB.C0


def ema(Y, hl):
    lam = .5 ** (1 / hl); out = np.zeros_like(Y); d = np.vstack([np.zeros((1, Y.shape[1])), np.diff(Y, axis=0)])
    for t in range(1, len(Y)): out[t] = lam * out[t - 1] + (1 - lam) * d[t]
    return out


def main():
    for team in sys.argv[1:] or ["7669", "3089"]:
        acc = {}
        for s in LB.sessions()[:8]:
            X, pos, _, _ = LB.load(s, team)
            G = (X[:, :NB] @ W.T + F["c"]) - X
            Pb = pos[50:-20, :NB]; ok = Pb != 0
            c = {f"own EWMA move hl{h}": ema(X[:, :NB], h) for h in (5, 20, 50, 200)}
            c["children's gaps mapped to base (G @ W)"] = G[:, NB:] @ W[NB:]
            c["children's gaps, direct (G @ A)[:, base]"] = (G @ A)[:, :NB]
            c["-(formula positions @ W) (hedge)"] = -(pos[:, NB:] @ W[NB:])
            c["+(formula positions @ W) (same way)"] = pos[:, NB:] @ W[NB:]
            for k, S in c.items():
                acc.setdefault(k, []).append(np.mean(np.sign(Pb[ok]) == np.sign(S[50:-20][ok])))
            acc.setdefault("|base pos| / limit", []).append(np.mean(np.abs(Pb) / LB.SP[LB.IDS[0]]["interval_max_long"]) if hasattr(LB, "SP") else np.abs(Pb).mean())
            acc.setdefault("base flips/base/session", []).append((np.sign(Pb[1:]) != np.sign(Pb[:-1])).sum() / NB)
            # base exposure from formula products vs from base products
            Ef = pos[:, NB:] @ W[NB:]; Eb = pos[:, :NB]
            acc.setdefault("corr(base pos, formula exposure)", []).append(np.corrcoef(Eb.ravel(), Ef.ravel())[0, 1])
        print(f"team {team}")
        for k, v in acc.items():
            print(f"   {k:<44} {np.mean(v):+.3f}")


if __name__ == "__main__":
    main()
