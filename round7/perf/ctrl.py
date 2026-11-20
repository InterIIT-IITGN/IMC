"""Control for h2h.py: two copies each of the new and the pre-speed final in the same shared sessions.
Identical bots must tie on average; a gap between a_new/b_new or c_old/d_old measures the noise, a gap between the
pairs would be a real behaviour difference.      python -m round7.perf.ctrl"""
import sys
from pathlib import Path
import numpy as np
from concurrent.futures import ProcessPoolExecutor

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import round7.perf.h2h as H

H.CANDS = {"a_new": "round7/final_submission/3089_round7.py", "b_new": "round7/final_submission/3089_round7.py",
           "c_old": "round7/final_submission/candidates/3089_round7_prev_pre_speed.py",
           "d_old": "round7/final_submission/candidates/3089_round7_prev_pre_speed.py"}

if __name__ == "__main__":
    jobs = [(52000 + s, 150, "mixed6") for s in range(44)]
    with ProcessPoolExecutor(11) as ex:
        out = list(ex.map(H.job, jobs))
    n = len(out)
    P = {l: np.array([r[1][l]["pnl"] for r in out]) for l in H.CANDS}
    for l, v in P.items():
        print(l, round(v.mean()), "se", round(v.std(ddof=1) / np.sqrt(n)))
    for a, b in [("a_new", "b_new"), ("c_old", "d_old"), ("a_new", "c_old"), ("b_new", "d_old"), ("a_new", "d_old"), ("b_new", "c_old")]:
        x = P[a] - P[b]
        print(f"{a}-{b}: {x.mean():7.0f} se {x.std(ddof=1) / np.sqrt(n):6.0f}")
