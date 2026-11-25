"""E15 check: (1) every ideas bot with default options reproduces its parent exactly on paired fast-sim sessions;
(2) every idea option runs without internal errors (the bots count caught exceptions in `failed`).

    docker run --rm -v $PWD:/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/analysis/ideas_check.py [--intervals 40]
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "round8" / "analysis"))
import arena8 as A  # noqa: E402
from round6.sim import run as R  # noqa: E402
from round6.sim.arena_pair import CROWDS, CORES  # noqa: E402
from round6.sim.market6 import synth_session, ROSTER_R8  # noqa: E402

PAIRS = [  # (label, parent file, parent params, ideas file, ideas params)
    ("best_r8", "round8/strategies/best_r8.py", {}, "round8/strategies/best_r8_ideas.py", {}),
    ("harsh_v1", "round8/strategies/harsh_r8_v1.py", {}, "round8/strategies/best_r8_ideas.py", {"q_alpha": 1.0}),
    ("raj_v3", "round8/strategies/raj_r8_v3.py", {}, "round8/strategies/raj_r8_v3_ideas.py", {}),
    ("best_r8_qa3", "round8/strategies/best_r8.py", {"q_alpha": 3.0}, "round8/strategies/best_r8_ideas.py", {"q_alpha": 3.0}),
    ("harsh_r8", "round8/strategies/harsh_r8.py", {}, "round8/strategies/harsh_r8_ideas.py", {}),
]
FULL_OPTS = [{"small_bonus": 6.0}, {"vol_pow": 0.5}, {"hl_lognorm": True}, {"settle_trunc": True},
             {"late_book": True}, {"b2_front": 0.6, "b2_k": 0.4}, {"b3": True, "trace": True}, {"b4": True, "b4_from": 20, "b4_every": 5},
             {"ev_cut": 0.0}, {"room_frac": 0.6}, {"room_frac": 0.6, "b2_k": 0.4}]
R7_OPTS = [{"small_bonus": 6.0}, {"vol_pow": 0.5}, {"hl_lognorm": True}, {"b3": True}]


def play(path, prm, seed, n_int, rivals):
    K, Kt, H, roster = A.setup()
    S = synth_session(Kt, n_int, seed, roster=roster, horizon=A.HOR, rfq_max=K.rfq_max, event_informed=False)
    me = A.load(path, roster, prm)
    bots = [("me", me)] + [("x_" + n, A.load(p, roster, {})) for n, p in rivals.items()]
    bots += [(f"r{j}", R.load_dealer(CORES["r8"], {**q, "roster": roster})) for j, q in enumerate(CROWDS["mixed6"])]
    res = R.run_session(K, S, bots, field=R.Field("war", R.customer_types(ROSTER_R8), seed, 4.0), seed=seed,
                        quote_every="last", horizon=A.HOR, order_mode="random", version_on_trade=True)
    return {k: float(res["me"][k]) for k in A.KEYS}, int(getattr(me, "failed", 0)), getattr(me, "last_error", None), me


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--intervals", type=int, default=40)
    ap.add_argument("--seed", type=int, default=879000)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    rivals = json.loads((ROOT / "round8/fields/rivals_e13.json").read_text())
    ok = True
    for lab, pp, pprm, ip, iprm in PAIRS:
        if a.only and lab not in a.only.split(","):
            continue
        t0 = time.time()
        r0, f0, _, _ = play(pp, pprm, a.seed, a.intervals, rivals)
        r1, f1, e1, _ = play(ip, iprm, a.seed, a.intervals, rivals)
        same = r0 == r1
        ok &= same
        print(f"{lab}: default identical = {same} (pnl {r0['pnl']:.2f} vs {r1['pnl']:.2f}, fills {r0['n_fill']:.0f} vs "
              f"{r1['n_fill']:.0f}, failed {f0}/{f1}) {time.time() - t0:.0f}s", flush=True)
        if not same:
            print("   diff:", {k: (r0[k], r1[k]) for k in r0 if r0[k] != r1[k]})
        opts = FULL_OPTS if "harsh_r8_ideas" not in ip else R7_OPTS
        for o in opts:
            r, f, e, me = play(ip, {**iprm, **o}, a.seed, a.intervals, rivals)
            extra = ""
            if o.get("b4"):
                extra = f" b4_log {me.b4_log[-3:]}"
            if o.get("b3"):
                extra = f" m_ord {me.m_ord:.2f} m_vol {me.m_vol:.2f}"
            print(f"   {o}: pnl {r['pnl']:+.0f} (d {r['pnl'] - r1['pnl']:+.0f}) fills {r['n_fill']:.0f} failed {f}{extra}", flush=True)
            if f:
                ok = False
                print("     ERROR:", (e or "").strip().splitlines()[-3:])
    print("ALL OK" if ok else "PROBLEMS")


if __name__ == "__main__":
    main()
