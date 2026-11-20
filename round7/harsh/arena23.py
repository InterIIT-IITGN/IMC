"""23-team shared arena for Round 7 (fast engine `round6/sim`, R7 rules), scored with the PS points rule.

Every bot plays the SAME sessions together (they compete for the RFQs and share one impact book), as the 23 teams do
live. There is no stand-in rival field (`Field none`): the 23 bots are the whole market.

    python -m round7.harsh.arena23 --field r6like --sessions 36 --intervals 400 --seed 50000 --out round7/harsh/results/a.json
    python -m round7.harsh.arena23 --field r6like --swap harsh=round7/harsh/harsh_r7_v1.py ...   # replace one slot

Fields (`FIELDS`): 4 team slots (harsh, kalp, raj, sayeed) + 19 rivals modelled on the R6 live table (r6/total_pnl.csv):
a big pure exchange trader (8511), a racer (3962), two alpha+flow dealers (7882, 2792), moderate books (7114, 5709,
1960), a heavy flow buyer (7669), careful and careless flow dealers, hedge-everything dealers that pay the book
(9786, 4860), the organisers' starter and example dealers, and two of our own older bots.

Points (`points()`): the PS rule with N = 23, dense ranks, r = 0 for 1st; only teams with a positive average PnL are
ranked; volume / orders only among those with >= 1 customer trade. Weights P = 2,500, P/2, P/2 (Round 7).

Data protocol: `--gen r7train` (default for tuning) draws sessions from the generator fitted on history intervals 1-150
and the customer accuracies estimated there; `--gen r7` (testing) uses the full-history fit and roster.
"""
import argparse
import copy
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from round6.sim import run as R
from round6.sim.market6 import synth_session, replay_session, ROSTER_R7

ROOT = Path(__file__).resolve().parents[2]
CORE = "round7/strategies/kalp_r7_core.py"
KALP = "round7/final_submission/3089_round7.py"
RAJ = "round7/raj/raj_r7_kA_end.py"
SAYEED = "round7/sayeed/sayeed_r7.py"
HARSH = "round7/harsh/harsh_r7_v1.py"
STARTER = "r7/r7_participant.py"
IMPACT = "examples/impact_dealer.py"
PORT = "round7/strategies/kalp_r7_port.py"
R6BOT = "IIT_3089_round6/3089_round6.py"

# train-half roster (history intervals 1-146, round7/analysis/holdout.py estimate_roster): the only accuracies the
# tuning generator uses
ROSTER_TRAIN = None

NOQ = {"min_value_bps": 1e9}                     # kalp core: never quote
RACER = {"book_lambda": None, "book_gamma": 0.75, "book_formula": False, "book_vs_screen": False, "book_frac": 1.0,
         "cap_frac": 0.97, "order_bonus": 3.0}
BAL = {"book_formula": True, "book_vs_screen": False, "cap_frac": 0.97, "book_frac": 1.0, "hedge_frac": 0.99,
       "book_gamma": 1.5, "order_bonus": 6.0, "vol_bonus_bps": 6.0, "bonus_budget": 50.0}
FINAL_LIKE = {**BAL, "fair_mode": "hybrid", "fade": True, "fade_k": 0.5, "share_target": 0.15, "loss_frac": 0.08,
              "bonus_budget": 5.0, "budget_band": 100.0, "profile_prior": 30.0, "bk_from": 40, "bk_w": 1.0, "bk_floor": 0.4}
F2R = {**FINAL_LIKE, "loss_frac": 0.6, "boost_max": 40.0}
F3R = {**FINAL_LIKE, "loss_frac": 1.0, "boost_max": 80.0}

TEAM = [("harsh", HARSH, {}), ("kalp", KALP, {}), ("raj", RAJ, {}), ("sayeed", SAYEED, {})]

F1R = {**FINAL_LIKE, "loss_frac": 0.35, "boost_max": 20.0}
EXBIG = {**NOQ, "book_gamma": 0.75, "book_formula": True, "book_frac": 1.0, "cap_frac": 0.97, "fair_mode": "hybrid",
         "book_vs_screen": False}

# alpha-book teams (trade the public RFQ signal on the exchange)
A_EXBIG = ("x_exbig", CORE, EXBIG)                                                   # 8511: pure exchange, big book
A_FLOW = ("x_flowA", CORE, F2R)                                                      # 7882 / 2792: our engine + flow
A_PORT = ("x_port", PORT, {})                                                        # our R6 final, ported to R7
A_EXRACE = ("x_exrace", CORE, {**NOQ, **RACER})                                      # 3962: exchange racer, legs only
A_RACER = ("x_racer", CORE, RACER)                                                   # 1960: racer that also quotes
A_BAL = ("x_bal", CORE, BAL)                                                         # 7114 / 5709: balanced, own fair
A_FLOWHEAVY = ("x_flowheavy", CORE, F3R)                                             # 7669: heavy flow buyer with a book
A_FINAL6 = ("x_final6", CORE, FINAL_LIKE)
A_RACERF = ("x_racerF", CORE, {**RACER, "book_formula": True})
A_F1 = ("x_f1", CORE, F1R)
A_EXBIG2 = ("x_exbig2", CORE, {**EXBIG, "book_gamma": 1.0})
A_RACERAGG = ("x_racerAgg", CORE, {**RACER, "book_gamma": 0.4})
# exchange loser: trades the book far past its optimum, no limit price (7532 / 6522 / 9309)
X_WILD = ("x_wild", CORE, {**RACER, "book_gamma": 0.25, "book_formula": True, "order_bonus": 0.0})
# flow teams without a book
F_DEALER = ("x_flowdealer", CORE, {"book": False, "order_bonus": 3.0, "vol_bonus_bps": 5.0})        # careful
F_BUY = ("x_flowbuy", CORE, {"book": False, "order_bonus": 15.0, "vol_bonus_bps": 15.0})            # pays, no budget
F_BUYLITE = ("x_flowbuy2", CORE, {"book": False, "order_bonus": 8.0, "vol_bonus_bps": 8.0})
F_HEDGEALL = ("x_hedgeall", CORE, {"book": False, "learner": False, "edge_bps": 1.0, "w_alpha": 0.0,
                                   "hedge_mode": "flatten", "unwind_w": 1.0})                     # 9786 / 4860
F_THRU = ("x_flowthru", CORE, {"book": False, "learner": False, "edge_bps": -4.0, "w_alpha": 0.0})  # 2152: through fair
F_IMPT = ("x_impact_tight", IMPACT, {"edge_bps_range": [0.0, 4.0], "max_slice_bps": 3.0, "seed": 12})
F_IMPM = ("x_impact_mid", IMPACT, {"edge_bps_range": [2.0, 8.0], "max_slice_bps": 5.0, "seed": 13})
F_IMP = ("x_impact", IMPACT, {"seed": 11})                                                          # organisers' example
F_ST = ("x_starter", STARTER, {})                                                                   # organisers' starter
F_STI = ("x_starter_inv", STARTER, {"base_edge_bps": 4.0, "settlement_weight": 1.0, "inventory_fraction": 0.5,
                                    "closing_fraction": 0.5})
F_STT = ("x_starter_tight", STARTER, {"base_edge_bps": 1.0, "settlement_weight": 1.0, "inventory_fraction": 0.3,
                                      "closing_fraction": 0.3})

# R6-like: 7 alpha-book rivals, one exchange loser, 11 flow / naive teams (R6 live: ~5 strong book teams, 11 losers)
RIVALS_R6LIKE = [A_EXBIG, A_FLOW, A_PORT, A_EXRACE, A_RACER, A_BAL, A_FLOWHEAVY, X_WILD,
                 F_DEALER, F_BUY, F_BUYLITE, F_HEDGEALL, F_THRU, F_IMPT, F_IMPM, F_IMP, F_ST, F_STI, F_STT]
# crowded: 12 alpha-book rivals (teams copied the R6 winners), one exchange loser, 6 flow / naive teams
RIVALS_CROWDED = [A_EXBIG, A_FLOW, A_PORT, A_EXRACE, A_RACER, A_BAL, A_FLOWHEAVY, A_FINAL6, A_RACERF, A_F1, A_EXBIG2,
                  A_RACERAGG, X_WILD, F_DEALER, F_BUY, F_HEDGEALL, F_THRU, F_IMPT, F_STT]

# sayclone: the R6-like field where four of the alpha-book rivals run Sayeed's design instead (other teams converged on
# the best idea of the round): the stress test for a screen-priced book and budgeted flow
S_A = ("x_say_a", SAYEED, {"book_gamma": 1.2})
S_B = ("x_say_b", SAYEED, {"loss_frac": 0.6, "boost_max": 40.0})
S_C = ("x_say_c", SAYEED, {"book_gamma": 2.0, "loss_frac": 0.2})
S_D = ("x_say_d", SAYEED, {})
RIVALS_SAYCLONE = [A_EXBIG, A_FLOW, A_EXRACE, S_A, S_B, S_C, S_D, X_WILD,
                   F_DEALER, F_BUY, F_BUYLITE, F_HEDGEALL, F_THRU, F_IMPT, F_IMPM, F_IMP, F_ST, F_STI, F_STT]
# light: few book teams (3 alpha-book rivals), the rest flow / naive (a field like R5's, where flow buyers dominated)
RIVALS_LIGHT = [A_EXBIG, A_FLOW, A_EXRACE, X_WILD, F_DEALER, F_BUY, F_BUYLITE, F_HEDGEALL, F_THRU, F_IMPT, F_IMPM, F_IMP,
                F_ST, F_STI, F_STT,
                ("x_flowdealer2", CORE, {"book": False, "order_bonus": 5.0, "vol_bonus_bps": 3.0}),
                ("x_flowthru2", CORE, {"book": False, "learner": False, "edge_bps": -2.0, "w_alpha": 0.5}),
                ("x_impact2", IMPACT, {"edge_bps_range": [1.0, 6.0], "max_slice_bps": 4.0, "seed": 14}),
                ("x_starter2", STARTER, {"base_edge_bps": 6.0, "settlement_weight": 1.0})]

FIELDS = {"r6like": TEAM + RIVALS_R6LIKE, "crowded": TEAM + RIVALS_CROWDED, "sayclone": TEAM + RIVALS_SAYCLONE,
          "light": TEAM + RIVALS_LIGHT}


def make_session(gen, n_int, seed, opts):
    K, H = R.kit("r7")
    if gen == "holdout":
        # the real second half of the history (intervals 151-300), replayed as one 139-interval session: real fair
        # path, real RFQs (sides, customers, products, sizes); hidden customer limits drawn per seed. TEST ONLY.
        from round7.analysis.holdout import window, SPLIT
        S = replay_session(K, window(H, SPLIT), n_int=min(n_int, SPLIT - 11), seed=seed,
                           limit_bps=tuple(opts.get("limit_bps", (3.0, 25.0))))
        return K, S, ROSTER_R7
    if gen == "r7train":
        Kt = copy.copy(K); Kt.name = "r7train"
        roster = opts.get("roster") or train_roster()
    else:
        Kt = K
        roster = opts.get("roster") or ROSTER_R7
    n_ev = opts.get("n_events", 8)
    S = synth_session(Kt, n_int, seed, roster=roster, horizon=4, rfq_max=K.rfq_max,
                      rfq_mode=opts.get("rfq_mode", "uniform"), n_events=n_ev,
                      event_mean=tuple(opts.get("event_mean", (1.1, 1.5))), event_window=opts.get("event_window", 10),
                      event_informed=False, limit_bps=tuple(opts.get("limit_bps", (3.0, 25.0))),
                      acc_mult=opts.get("acc_mult", 1.0), vol_mult=opts.get("vol_mult", 1.0))
    return K, S, roster


_TR = {}


def train_roster():
    if "r" not in _TR:
        p = ROOT / "round7" / "harsh" / "roster_train.json"
        _TR["r"] = json.loads(p.read_text())
    return _TR["r"]


KEYS = ("pnl", "n_fill", "notional", "edge_fair", "inventory_pnl", "fees", "impact_cost", "ex_units", "ex_notional",
        "breaches", "halted", "n_errors", "pen_int", "pen_end", "pen_mr", "max_call", "end_pos_abs", "cpu")


class FakeClock:
    """Stand-in for a bot module's `time`: the clock is the session's own (0.5 s per price row), not the wall clock,
    so bots that read the clock (Kalp's re-quote throttle, in-flight expiry) behave as live, however slow the sim is."""

    def __init__(self):
        self.t = 1.0e6

    def set(self, row):
        self.t = 1.0e6 + 0.5 * row

    def monotonic(self):
        return self.t

    def time(self):
        return self.t

    def perf_counter(self):
        return time.perf_counter()

    def sleep(self, s):
        pass


class Timed:
    """Wraps a dealer: accumulates its CPU time (real perf_counter) per session."""

    def __init__(self, d):
        self._d = d
        self.cpu = 0.0
        for m in ("quote", "hedge", "on_market", "on_customer_result", "on_ack"):
            f = getattr(d, m, None)
            if f is None:
                if m == "on_customer_result":
                    setattr(self, m, lambda *a, **k: None)
                continue
            setattr(self, m, self._wrap(f))

    def _wrap(self, f):
        def g(*a, **k):
            t = time.perf_counter()
            try:
                return f(*a, **k)
            finally:
                self.cpu += time.perf_counter() - t
        return g


def job(args):
    roster_spec, gen, n_int, seed, opts = args
    import sys
    K, S, roster = make_session(gen, n_int, seed, opts)
    clock = FakeClock()
    dealers = []
    for lab, path, prm in roster_spec:
        d = R.load_dealer(path, prm)
        mod = sys.modules.get(type(d).__module__)
        if mod is not None and getattr(mod, "time", None) is time:
            mod.time = clock
        dealers.append((lab, Timed(d)))
    # order_mode "fixed": dealers trade in list order every interval (the first is always first to the exchange);
    # seat_of / seat move one dealer to that 1-based seat. Default "random": a new random order every row.
    if opts.get("seat_of") is not None:
        j = [lab for lab, _ in dealers].index(opts["seat_of"])
        dealers.insert(int(opts.get("seat", 1)) - 1, dealers.pop(j))
    types = R.customer_types(roster)
    field = R.Field(opts.get("field", "none"), types, seed, opts.get("field_scale", 1.0))
    t0 = time.time()
    res = R.run_session(K, S, dealers, field=field, seed=seed, quote_every="last", cap=(0.003, 0.012),
                        cap_mult=opts.get("cap_mult", 1.0), hl_sigma=0.4, damping=0.01, horizon=4,
                        version_on_trade=opts.get("version_on_trade", True), order_mode=opts.get("order_mode", "random"),
                        latency=opts.get("latency", 0.0), stale=opts.get("stale", 0.0),
                        time_calls=opts.get("time_calls", False),
                        rival_impact=lambda book, S_, row, k, rng: clock.set(row))
    for lab, d in dealers:
        res[lab]["cpu"] = d.cpu
    out = {lab: {k: (float(v[k]) if not isinstance(v[k], (list, dict)) else v[k]) for k in KEYS} for lab, v in res.items()}
    for lab, v in res.items():
        out[lab]["err_sample"] = v["errors"][:2]
        # flow by customer type (true types of the session's roster): fills, notional, edge vs fair, 4-interval markout
        by = {"smart": [0, 0.0, 0.0, 0.0], "dumb": [0, 0.0, 0.0, 0.0], "neutral": [0, 0.0, 0.0, 0.0]}
        for c, x in v["by_cust"].items():
            t = types.get(c, "neutral")
            by[t][0] += x[0]; by[t][1] += x[2]; by[t][2] += x[3]; by[t][3] += x[4]
        out[lab]["by_type"] = by
    return seed, out, time.time() - t0


def points(mean_pnl, notional, fills, P=2500.0, N=23):
    """PS rule. Inputs: dicts team -> per-session means. Returns team -> (pnl pts, vol pts, ord pts, total, ranks)."""
    elig = [t for t in mean_pnl if mean_pnl[t] > 0]

    def dense(vals):
        # dense ranking, r = 0 for the best
        uniq = sorted(set(vals.values()), reverse=True)
        return {t: uniq.index(v) for t, v in vals.items()}

    rp = dense({t: mean_pnl[t] for t in elig})
    flow = [t for t in elig if fills[t] > 0]
    rv = dense({t: notional[t] for t in flow})
    ro = dense({t: fills[t] for t in flow})
    out = {}
    for t in mean_pnl:
        a = P * ((N - rp[t]) / N) ** 2 if t in rp else 0.0
        b = P / 2 * ((N - rv[t]) / N) ** 2 if t in rv else 0.0
        c = P / 2 * ((N - ro[t]) / N) ** 2 if t in ro else 0.0
        out[t] = (a, b, c, a + b + c, rp.get(t), rv.get(t), ro.get(t))
    return out


def summarise(results, labels, boot=400, seed=0):
    seeds = sorted(results)
    M = {lab: {k: np.array([results[s][lab][k] for s in seeds]) for k in KEYS} for lab in labels}
    mean = {lab: {k: float(M[lab][k].mean()) for k in KEYS} for lab in labels}
    pts = points({l: mean[l]["pnl"] for l in labels}, {l: mean[l]["notional"] for l in labels},
                 {l: mean[l]["n_fill"] for l in labels})
    # bootstrap over sessions: distribution of total points (live = mean over 100 sessions)
    rng = np.random.default_rng(seed)
    n = len(seeds)
    bt = {lab: [] for lab in labels}
    brank = {lab: [] for lab in labels}
    for _ in range(boot if n > 1 else 0):
        ix = rng.integers(n, size=n)
        p = points({l: float(M[l]["pnl"][ix].mean()) for l in labels}, {l: float(M[l]["notional"][ix].mean()) for l in labels},
                   {l: float(M[l]["n_fill"][ix].mean()) for l in labels})
        order = sorted(labels, key=lambda l: -p[l][3])
        for l in labels:
            bt[l].append(p[l][3]); brank[l].append(order.index(l) + 1)
    rows = []
    for lab in labels:
        pnl = M[lab]["pnl"]
        rows.append({"bot": lab, **mean[lab], "pnl_se": float(pnl.std(ddof=1) / np.sqrt(n)) if n > 1 else 0.0,
                     "p_loss": float((pnl <= 0).mean()), "pts": pts[lab][:4], "ranks": pts[lab][4:],
                     "pts_boot_mean": float(np.mean(bt[lab])) if bt[lab] else pts[lab][3],
                     "pts_boot_sd": float(np.std(bt[lab])) if bt[lab] else 0.0,
                     "rank_boot_mean": float(np.mean(brank[lab])) if brank[lab] else 0.0,
                     "p_first": float(np.mean(np.array(brank[lab]) == 1)) if brank[lab] else 0.0,
                     "pnls": pnl.tolist()})
    rows.sort(key=lambda r: -r["pts"][3])
    return rows


def print_rows(rows, title=""):
    print(title)
    print(f"{'#':>2s} {'bot':16s} {'pnl':>9s} {'se':>6s} {'ploss':>5s} {'fills':>6s} {'notional':>9s} {'edge':>8s} {'inv':>9s} "
          f"{'fees':>7s} {'impact':>8s} {'pen':>6s} {'brch':>4s} {'P_pnl':>6s} {'P_vol':>6s} {'P_ord':>6s} {'TOTAL':>6s} "
          f"{'boot':>6s} {'sd':>5s} {'rk':>4s} {'p1':>4s}")
    for j, r in enumerate(rows):
        pen = r["pen_int"] + r["pen_end"] + r["pen_mr"]
        a, b, c, t = r["pts"]
        print(f"{j + 1:2d} {r['bot'][:16]:16s} {r['pnl']:9.0f} {r['pnl_se']:6.0f} {r['p_loss']:5.2f} {r['n_fill']:6.0f} "
              f"{r['notional'] / 1e6:8.2f}M {r['edge_fair']:8.0f} {r['inventory_pnl']:9.0f} {r['fees']:7.0f} "
              f"{r['impact_cost']:8.0f} {pen:6.0f} {r['breaches']:4.1f} {a:6.0f} {b:6.0f} {c:6.0f} {t:6.0f} "
              f"{r['pts_boot_mean']:6.0f} {r['pts_boot_sd']:5.0f} {r['rank_boot_mean']:4.1f} {r['p_first']:4.2f}")
    errs = [(r["bot"], r["n_errors"]) for r in rows if r["n_errors"]]
    if errs:
        print("  ERRORS:", errs)
    halts = [(r["bot"], r["halted"]) for r in rows if r["halted"]]
    if halts:
        print("  HALTED (share of sessions):", halts)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--field", default="r6like")
    ap.add_argument("--swap", action="append", default=[], help="label=path[:json params] replaces (or adds) a slot")
    ap.add_argument("--drop", action="append", default=[], help="label to remove")
    ap.add_argument("--sessions", type=int, default=18)
    ap.add_argument("--intervals", type=int, default=400)
    ap.add_argument("--seed", type=int, default=50000)
    ap.add_argument("--gen", default="r7train", choices=["r7train", "r7", "holdout"])
    ap.add_argument("--opts", default="{}")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    opts = json.loads(a.opts)
    spec = [list(x) for x in FIELDS[a.field]]
    for d in a.drop:
        spec = [x for x in spec if x[0] != d]
    for s in a.swap:
        lab, rest = s.split("=", 1)
        path, prm = R.parse_bot(rest)
        hit = [x for x in spec if x[0] == lab]
        if hit:
            hit[0][1], hit[0][2] = path, prm
        else:
            spec.append([lab, path, prm])
    spec = [tuple(x) for x in spec]
    labels = [x[0] for x in spec]
    jobs = [(spec, a.gen, a.intervals, a.seed + s, opts) for s in range(a.sessions)]
    t0 = time.time()
    results = {}
    secs = []
    if a.workers > 1 and len(jobs) > 1:
        with ProcessPoolExecutor(a.workers) as ex:
            for seed, out, dt in ex.map(job, jobs):
                results[seed] = out; secs.append(dt)
    else:
        for j in jobs:
            seed, out, dt = job(j)
            results[seed] = out; secs.append(dt)
    rows = summarise(results, labels)
    title = (f"field={a.field} teams={len(labels)} gen={a.gen} sessions={a.sessions} x {a.intervals} int seed={a.seed} "
             f"opts={json.dumps(opts)} ({time.time() - t0:.0f} s, {np.mean(secs):.0f} s/session)")
    print_rows(rows, title)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps({"spec": spec, "opts": opts, "args": vars(a), "rows": rows,
                                           "per_session": {str(k): v for k, v in results.items()}}, default=float))
    return rows


if __name__ == "__main__":
    main()
