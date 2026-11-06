"""Find a hysteresis rule on the total gap that reproduces a leader's position signs: flip to +1 when g > k, to -1 when g < -k,
g = G (lagged by L rows) in sd units or in price units; agreement with the leader's sign over the session.

    python round5/analysis/hyst_match.py [TEAM]
"""
import sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import leader_book as LB  # noqa: E402
import book_backtest as BB  # noqa: E402
F, NB, W = LB.F, LB.NB, LB.F["W"]


def hyst(g, k):
    s = np.zeros_like(g); cur = np.zeros(g.shape[1])
    for t in range(len(g)):
        cur = np.where(g[t] > k, 1., np.where(g[t] < -k, -1., cur)); s[t] = cur
    return s


def main():
    team = sys.argv[1] if len(sys.argv) > 1 else "7669"
    ss = LB.sessions()[:4]; D = [LB.load(s, team) for s in ss]
    res = {}
    for X, pos, _, _ in D:
        G = ((X[:, :NB] @ W.T + F["c"]) - X)[:, NB:]; P = np.sign(pos[:, NB:])
        for lag in (0, 1, 2):
            Gl = np.vstack([np.zeros((lag, G.shape[1])), G[:len(G) - lag]]) if lag else G
            for unit, scale in (("sd", BB.SD[NB:]), ("px", np.ones(G.shape[1]))):
                for k in ((0, .1, .25, .5, .75, 1., 1.5) if unit == "sd" else (.05, .1, .2, .3, .5, 1.)):
                    S = hyst(Gl / scale, k); m = slice(50, len(X) - 20); ok = P[m] != 0
                    res.setdefault((lag, unit, k), []).append(np.mean(S[m][ok] == P[m][ok]))
    best = sorted(((np.mean(v), k) for k, v in res.items()), reverse=True)
    for a, k in best[:10]:
        print(f"  lag {k[0]} {k[1]} k {k[2]:<5} agreement {a:.3f}")
    print("  (no hysteresis, lag 0, sd:", f"{np.mean(res[(0, 'sd', 0)]):.3f})")


if __name__ == "__main__":
    main()
