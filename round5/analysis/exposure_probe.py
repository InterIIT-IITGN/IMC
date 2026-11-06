"""Leaders' net base exposure in the official R4 sessions: is it a static (cross-session) drift bet, a history-based bet,
or timed within the session?

    python round5/analysis/exposure_probe.py [TEAM ...]
"""
import csv, glob, os, sys
import numpy as np
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "round5" / "analysis"))
import leader_book as LB  # noqa: E402

F, NB, IDS = LB.F, LB.NB, LB.IDS
W = F["W"]                                   # (products, bases)
H = np.array([[float(r[k]) for k in IDS] for r in csv.DictReader(open(ROOT / "r4" / "r4_data.csv"))])


def main():
    teams = sys.argv[1:] or ["7669", "5709", "2152", "3089"]
    ss = LB.sessions()
    allpx = [s for s in sorted(glob.glob(str(LB.D / "session_*"))) if os.path.exists(f"{s}/exchange_prices.csv")]
    drift = np.array([np.diff(np.array([[float(r[k]) for k in IDS[:NB]] for r in csv.DictReader(open(f"{s}/exchange_prices.csv"))])[[0, -1]], axis=0)[0] for s in allpx])
    hist = H[-1, :NB] - H[0, :NB]; sdh = np.diff(H[:, :NB], axis=0).std(0)
    print(f"{len(allpx)} sessions with prices. Session base drift (end - start) / per-tick sd / sqrt(T):")
    z = drift / (sdh * np.sqrt(1000))
    print(f"  mean z over sessions per base: mean |.| {np.abs(z.mean(0)).mean():.2f}, t-stat of the per-base mean: "
          f"{np.round(z.mean(0) / (z.std(0) / np.sqrt(len(z))), 1)[:12]} ...")
    print(f"  share of bases whose drift sign agrees with the history's drift: {np.mean(np.sign(drift) == np.sign(hist)):.3f}")
    print(f"  share agreeing with the cross-session majority sign (leave one out): "
          f"{np.mean([np.mean(np.sign(drift[i]) == np.sign(np.delete(drift, i, 0).sum(0))) for i in range(len(drift))]):.3f}")
    for team in teams:
        rows = []
        for s in ss:
            X, pos, ev, ver = LB.load(s, team)
            E = pos @ W                              # net base exposure over time (T, NB)
            dB = np.diff(X[:, :NB], axis=0)
            pnl_exp = (E[:-1] * dB).sum()
            T = len(X)
            fut = X[-1, :NB] - X[:, :NB]             # move from t to the end
            past = X[:, :NB] - X[0, :NB]
            m = slice(20, T - 20)
            c_fut = np.corrcoef(E[m].ravel(), fut[m].ravel())[0, 1]
            c_past = np.corrcoef(E[m].ravel(), past[m].ravel())[0, 1]
            c_hist = np.mean(np.sign(E[T // 2]) == np.sign(hist))
            sd = drift.std(0)
            early = np.mean(np.sign(E[100]) == np.sign(X[-1, :NB] - X[100, :NB]))
            # how persistent: share of time exposure has the sign it has at mid-session
            pers = np.mean(np.sign(E[m]) == np.sign(E[T // 2]))
            rows.append((pnl_exp, c_fut, c_past, c_hist, early, pers, np.abs(E[m]).mean(), np.abs(pos[m][:, :NB]).mean()))
        r = np.array(rows)
        print(f"team {team} ({len(r)} sessions): exposure pnl {r[:,0].mean():>9,.0f} | corr(E, move to end) {r[:,1].mean():+.3f}"
              f" | corr(E, move so far) {r[:,2].mean():+.3f} | sign=history drift {r[:,3].mean():.2f} | sign at t100 right {r[:,4].mean():.2f}"
              f" | persistence {r[:,5].mean():.2f} | |E| {r[:,6].mean():.1f} | |base pos| {r[:,7].mean():.1f}")


if __name__ == "__main__":
    main()
