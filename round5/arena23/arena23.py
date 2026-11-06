"""23-bot arena for Round 5: every team is a real bot in the SAME sessions (no statistical field).

    python round5/arena23/arena23.py --source synth --sessions 16
    python round5/arena23/arena23.py --source replay --rows 1900,2400 --intervals 45 --sessions 16

Roster: our two R5 bots, every R5 bot on the team branches (r5_kalp, bhavay_r5, raj_r5; copied into bots/ from the
branch tips of 2026-11-06), and 15 archetype bots that stand in for the other teams (labelled ARCH: R4-style gap
arbitrageurs, an order farmer, a volume sniper, a flow-war bot, pure-PnL flow-alpha books, the organisers' starter and
example dealers, and parameter variants of team bots). Points: PS quadratic rule, N = 23, P = 1,000, computed from the
simulated mean PnL and summed orders / notional over all sessions (as the organisers rank a round).
Engine: round5/sim/engine.py (cross-checked against the organisers' engine); sessions: round5/harsh/evalr5.session.
"""
import argparse
import json
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round5.sim import engine as E, points as PT  # noqa: E402
from round5.sim.run import load_bot  # noqa: E402
from round5.harsh.evalr5 import session, TYPES  # noqa: E402

BOTS = "round5/arena23/bots/"
H = "round5/harsh/"
A, B = "round5/strategies/harsh_r5_v2.py", "round5/strategies/strategy_r5_v2.py"
ROSTER = [
    # ours
    ("B strategy_r5_v2", B, {}),
    ("A harsh_r5_v2", A, {}),
    # team branches
    ("kalp_final (r5_kalp)", BOTS + "kalp_final.py", {}),
    ("kalp_r5_v1 (r5_kalp)", BOTS + "kalp_r5_v1.py", {}),
    ("bhavay_final (bhavay_r5)", BOTS + "bhavay_r5_v1.py", {}),
    ("raj_r5_v1 (raj_r5)", BOTS + "raj_r5_v1.py", {}),
    ("raj_r5_v2 (raj_r5)", BOTS + "raj_r5_v2.py", {}),
    ("raj_r5_v2_fixed (r5_kalp)", BOTS + "raj_r5_v2_fixed.py", {}),
    # archetypes for the rest of the field
    ("ARCH bhavay th1.0 spend.25", BOTS + "bhavay_r5_v1.py", {"th": 1.0, "spend_frac": 0.25}),
    ("ARCH kalp c_o20 beta20", BOTS + "kalp_final.py", {"c_o": 20.0, "beta_bps": 20.0}),
    ("ARCH raj_v1 sub_order20", BOTS + "raj_r5_v1.py", {"subsidy_order": 20.0}),
    ("ARCH flow-alpha pure PnL", H + "ref_alpha.py", {"quote_on": False}),
    ("ARCH flow-alpha 20t + flow", A, {"impact_ticks": 20, "prior_slow": 1e9, "prior_n": 15.0, "lam_o": 40.0,
                                       "lam_v_bps": 10.0, "spend_frac": 0.15}),
    ("ARCH flow-war", B, {"lam_o": 150.0, "lam_v_bps": 60.0, "spend_frac": 0.5}),
    ("ARCH gap arb", A, {"k_flow": 0.0, "quote_on": False}),
    ("ARCH gap arb wide", A, {"k_flow": 0.0, "quote_on": False, "th_fee": 3.0, "th_gap": 0.5}),
    ("ARCH gap arb + flow (5709)", A, {"k_flow": 0.0, "lam_o": 40.0, "lam_v_bps": 10.0, "spend_frac": 0.3}),
    ("ARCH order farmer (2792)", A, {"k_flow": 0.0, "lam_o": 40.0, "lam_v_bps": 0.0, "spend_frac": 0.4}),
    ("ARCH volume sniper (2259)", A, {"k_flow": 0.0, "lam_o": 0.0, "lam_v_bps": 40.0, "spend_frac": 0.4}),
    ("ARCH starter r5_participant", "r5/r5_participant.py", {}),
    ("ARCH starter edge .03", "r5/r5_participant.py", {"base_edge": 0.03}),
    ("ARCH example dealer .02", BOTS + "example_dealer.py", {"edge": 0.02}),
    ("ARCH example dealer .20", BOTS + "example_dealer.py", {"edge": 0.20}),
]
# Optional candidate (Hem, 2026-11-06): ARENA23_CAND="LABEL|path|{json}" replaces the duplicate starter slot ("ARCH starter edge .03"),
# so the rest of the 23-team field is unchanged. An environment variable, because Pool workers re-import this module.
if os.environ.get("ARENA23_CAND"):
    _lab, _path, _js = (os.environ["ARENA23_CAND"].split("|", 2) + ["{}"])[:3]
    _k = [j for j, r in enumerate(ROSTER) if r[0] == "ARCH starter edge .03"][0]
    ROSTER[_k] = ("OURS " + _lab, _path, json.loads(_js or "{}"))
assert len(ROSTER) == 23


def spec(path, params):
    return path + (":" + json.dumps(params) if params else "")


def one(job):
    src, seed, a = job
    K, X, R = session(src, seed, a)
    bots = [(f"t{j}", load_bot(spec(p, prm))) for j, (_, p, prm) in enumerate(ROSTER)]
    t0 = time.perf_counter()
    res = E.run_session(K, X, R, bots, field=None, n_int=a["n_int"], seed=seed, quote_every="tick", types=TYPES)
    out = {}
    for lab, _ in bots:
        d = res["dealers"][lab]; d.pop("final_pos", None)
        out[lab] = d
    return src, seed, out, time.perf_counter() - t0


def table(S, title):
    labs = [f"t{j}" for j in range(len(ROSTER))]
    teams = {lab: (float(np.mean([s[lab]["pnl"] for s in S])), float(sum(s[lab]["cust_trades"] for s in S)),
                   float(sum(s[lab]["cust_notional"] for s in S))) for lab in labs}
    sc = PT.score(teams)
    elig = [l for l in labs if teams[l][0] > 0]
    rk = {}
    for c in range(3):
        pool = elig if c == 0 else [l for l in elig if teams[l][1] > 0]
        r = dict(zip(pool, PT.ranks([teams[l][c] for l in pool])))
        rk[c] = r
    order = sorted(labs, key=lambda l: -sc[l][0])
    print(f"\n{title}")
    print(f"{'#':>2s} {'team':32s} {'points':>7s} {'pnl/vol/ord pts':>17s} {'rank p/v/o':>11s} {'PnL/session':>12s} {'sd':>9s} "
          f"{'orders':>7s} {'notional':>9s} {'giveaway':>9s} {'pen':>6s} {'maxms':>6s} err")
    for n, l in enumerate(order, 1):
        j = int(l[1:]); d = [s[l] for s in S]
        rr = lambda c: (str(rk[c][l] + 1) if l in rk[c] else "-")
        print(f"{n:2d} {ROSTER[j][0]:32s} {sc[l][0]:7.0f} {sc[l][1]:5.0f}/{sc[l][2]:4.0f}/{sc[l][3]:4.0f} "
              f"{rr(0):>3s}/{rr(2):>3s}/{rr(1):>3s} {teams[l][0]:12,.0f} {np.std([x['pnl'] for x in d]):9,.0f} "
              f"{teams[l][1] / len(S):7.0f} {teams[l][2] / len(S) / 1e6:8.1f}M {-np.mean([x['edge_ref'] for x in d]):9,.0f} "
              f"{np.mean([x['penalties'] for x in d]):6.0f} {max(x['max_call'] for x in d) * 1000:6.0f} "
              f"{sum(len(x['errors']) for x in d)}" + (f" {d[0]['errors'][:1]}" if d[0]['errors'] else ""))
    return {ROSTER[int(l[1:])][0]: sc[l][0] for l in labs}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="synth")
    ap.add_argument("--sessions", type=int, default=16)
    ap.add_argument("--intervals", type=int, default=100)
    ap.add_argument("--per", type=int, default=150)
    ap.add_argument("--strength", type=float, default=1.0)
    ap.add_argument("--rows", default="1900,2400")
    ap.add_argument("--seed0", type=int, default=101)
    ap.add_argument("--jobs", type=int, default=None)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    args = {"n_int": a.intervals, "per": a.per, "strength": a.strength, "perm": False, "gap_mult": 1.0,
            "rows": tuple(int(x) for x in a.rows.split(",")), "life": 20}
    jobs = [(a.source, a.seed0 + s, args) for s in range(a.sessions)]
    t = time.time()
    with Pool(a.jobs or min(16, os.cpu_count())) as p:
        res = p.map(one, jobs, chunksize=1)
    S = [o for _, _, o, _ in res]
    head = f"== {a.source} ({'rows ' + a.rows if a.source == 'replay' else f'{a.per} RFQs/interval'}), {a.intervals} intervals, "
    allp = table(S, head + f"{len(S)} sessions, 23 bots, no field")
    if len(S) >= 8:
        h = len(S) // 2
        p1 = table(S[:h], head + f"first half ({h} sessions)")
        p2 = table(S[h:], head + f"second half ({len(S) - h} sessions)")
    print(f"\n{len(S)} sessions in {time.time() - t:.0f}s (mean session {np.mean([r[3] for r in res]):.0f}s)")
    if a.json:
        Path(a.json).write_text(json.dumps({"all": allp}))


if __name__ == "__main__":
    main()
