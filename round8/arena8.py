"""23-team shared arena for Round 8 (fast engine `round6/sim`, R8 kit, customer horizon 6), PS points rule.

Built on Harsh's R7 arena (`round7/harsh/arena23.py`: points, bootstrap, simulated clock, `winner` in customer results);
every bot and rival engine is the R8 port from `round8/port_r8.py` (R8 rules, train-half vol and roster, horizon 6).

    python -m round8.arena8 --field r6like --sessions 12 --intervals 400 --seed 50000 --gen r8train --out round8/results/a.json
    python -m round8.arena8 --bench '{"base": ["round8/ports/kalp_harsh_r8.py", {}], "v": ["round8/ports/harsh_v2_r8.py", {}]}' ...

--bench: each variant takes the `ours` slot in its own run of the SAME sessions (same seeds, same 22 others), so the
differences between variants are paired. Without --bench one arena is run with the field as listed.

Data protocol (as R7): `--gen r8train` (tuning) = generator fitted on history intervals 1-150 and the train-half roster;
`--gen r8` (testing) = full-history fit and roster, fresh seeds; `--gen holdout` = the real intervals 151-300 replayed
(139 intervals). Hidden settings (impact cap 0.3-1.2 %, half-life sigma 0.4, damping 0.01, customer limits 3-25 bps) are
the kit's demo stand-ins, varied with --opts (cap_mult, limit_bps, acc_mult, vol_mult, ...).
"""
import argparse
import copy
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from round6.sim import run as R  # noqa: E402
from round6.sim.market6 import synth_session, replay_session, ROSTER_R8  # noqa: E402
from round7.harsh.arena23 import FakeClock, Timed, KEYS, points, summarise, print_rows  # noqa: E402

HORIZON = 6
SPLIT = 150
P8 = "round8/ports/"
CORE = P8 + "kalp_core_r8.py"
PORT = P8 + "kalp_port_r8.py"
KALP_HARSH = P8 + "kalp_harsh_r8.py"      # the R7 final, ported
HARSH2 = P8 + "harsh_v2_r8.py"
CLAUDE2 = P8 + "claude_v2_r8.py"
SAYEED = P8 + "sayeed_r8.py"
STARTER = "r8/r8_participant.py"
IMPACT = "examples/impact_dealer.py"

NOQ = {"min_value_bps": 1e9}
RACER = {"book_lambda": None, "book_gamma": 0.75, "book_formula": False, "book_vs_screen": False, "book_frac": 1.0,
         "cap_frac": 0.97, "order_bonus": 3.0}
BAL = {"book_formula": True, "book_vs_screen": False, "cap_frac": 0.97, "book_frac": 1.0, "hedge_frac": 0.99,
       "book_gamma": 1.5, "order_bonus": 6.0, "vol_bonus_bps": 6.0, "bonus_budget": 50.0}
FINAL_LIKE = {**BAL, "fair_mode": "hybrid", "fade": True, "fade_k": 0.5, "share_target": 0.15, "loss_frac": 0.08,
              "bonus_budget": 5.0, "budget_band": 100.0, "profile_prior": 30.0, "bk_from": 40, "bk_w": 1.0, "bk_floor": 0.4}
F2R = {**FINAL_LIKE, "loss_frac": 0.6, "boost_max": 40.0}
F3R = {**FINAL_LIKE, "loss_frac": 1.0, "boost_max": 80.0}
EXBIG = {**NOQ, "book_gamma": 0.75, "book_formula": True, "book_frac": 1.0, "cap_frac": 0.97, "fair_mode": "hybrid",
         "book_vs_screen": False}

A_EXBIG = ("x_exbig", CORE, EXBIG)
A_FLOW = ("x_flowA", CORE, F2R)
A_PORT = ("x_port", PORT, {})
A_EXRACE = ("x_exrace", CORE, {**NOQ, **RACER})
A_RACER = ("x_racer", CORE, RACER)
A_BAL = ("x_bal", CORE, BAL)
A_FLOWHEAVY = ("x_flowheavy", CORE, F3R)
X_WILD = ("x_wild", CORE, {**RACER, "book_gamma": 0.25, "book_formula": True, "order_bonus": 0.0})
F_DEALER = ("x_flowdealer", CORE, {"book": False, "order_bonus": 3.0, "vol_bonus_bps": 5.0})
F_BUY = ("x_flowbuy", CORE, {"book": False, "order_bonus": 15.0, "vol_bonus_bps": 15.0})
F_BUYLITE = ("x_flowbuy2", CORE, {"book": False, "order_bonus": 8.0, "vol_bonus_bps": 8.0})
F_HEDGEALL = ("x_hedgeall", CORE, {"book": False, "learner": False, "edge_bps": 1.0, "w_alpha": 0.0,
                                   "hedge_mode": "flatten", "unwind_w": 1.0})
F_THRU = ("x_flowthru", CORE, {"book": False, "learner": False, "edge_bps": -4.0, "w_alpha": 0.0})
F_IMPT = ("x_impact_tight", IMPACT, {"edge_bps_range": [0.0, 4.0], "max_slice_bps": 3.0, "seed": 12})
F_IMPM = ("x_impact_mid", IMPACT, {"edge_bps_range": [2.0, 8.0], "max_slice_bps": 5.0, "seed": 13})
F_IMP = ("x_impact", IMPACT, {"seed": 11})
F_ST = ("x_starter", STARTER, {})
F_STI = ("x_starter_inv", STARTER, {"base_edge_bps": 4.0, "settlement_weight": 1.0, "inventory_fraction": 0.5,
                                    "closing_fraction": 0.5})
F_STT = ("x_starter_tight", STARTER, {"base_edge_bps": 1.0, "settlement_weight": 1.0, "inventory_fraction": 0.3,
                                      "closing_fraction": 0.3})

# our slot + three other Sayeed-design bots (the team's R7 finals, ported: strong screen-priced book rivals)
TEAM = [("ours", KALP_HARSH, {}), ("t_harsh2", HARSH2, {}), ("t_claude2", CLAUDE2, {}), ("t_sayeed", SAYEED, {})]
RIVALS_R6LIKE = [A_EXBIG, A_FLOW, A_PORT, A_EXRACE, A_RACER, A_BAL, A_FLOWHEAVY, X_WILD,
                 F_DEALER, F_BUY, F_BUYLITE, F_HEDGEALL, F_THRU, F_IMPT, F_IMPM, F_IMP, F_ST, F_STI, F_STT]
# light: one Sayeed-design rival only (others did not converge on the screen-priced book), R6-like Kalp-core rest
RIVALS_LIGHT = [("t_sayeed", SAYEED, {})] + [x for x in RIVALS_R6LIKE]
# sayclone: every alpha-book rival runs a Sayeed-design bot (worst case for us: the whole field has our idea)
RIVALS_SAYCLONE = [("x_say_a", SAYEED, {"book_gamma": 1.2}), ("x_say_b", SAYEED, {"loss_frac": 0.6, "boost_max": 40.0}),
                   ("x_say_c", SAYEED, {"book_gamma": 2.0, "loss_frac": 0.2}), ("x_h1", P8 + "harsh_v1_r8.py", {}),
                   ("x_bh2", P8 + "bhavay_v2_r8.py", {}), ("x_c1", P8 + "claude_v1_r8.py", {}), A_EXBIG, X_WILD,
                   F_DEALER, F_BUY, F_BUYLITE, F_HEDGEALL, F_THRU, F_IMPT, F_IMPM, F_IMP, F_ST, F_STI, F_STT]
FIELDS = {"r6like": TEAM + RIVALS_R6LIKE, "sayclone": TEAM + RIVALS_SAYCLONE}
FIELDS["light"] = [TEAM[0]] + RIVALS_LIGHT + [("x_impact2", IMPACT, {"edge_bps_range": [1.0, 6.0], "max_slice_bps": 4.0,
                                                                     "seed": 14}),
                                               ("x_flowdealer2", CORE, {"book": False, "order_bonus": 5.0,
                                                                        "vol_bonus_bps": 3.0})]

_TR = {}


def train_roster():
    if "r" not in _TR:
        _TR["r"] = json.loads((ROOT / "round8" / "constants_r8.json").read_text())["roster_train_h6"]
    return _TR["r"]


def window(H, start_int):
    class W:
        pass
    w = W()
    w.P = H.P[10 * start_int:]
    if isinstance(H.rfqs, list):            # pandas-free history (kit6 fallback): a list of namedtuples
        w.rfqs = type(H.rfqs)(r._replace(interval_id=r.interval_id - start_int) for r in H.rfqs if r.interval_id > start_int)
        return w
    rf = H.rfqs[H.rfqs.interval_id > start_int].copy()
    rf["interval_id"] = rf["interval_id"] - start_int
    w.rfqs = rf
    return w


def make_session(gen, n_int, seed, opts):
    K, H = R.kit("r8")
    if gen in ("holdout", "trainreplay"):
        # real history replayed (TEST ONLY for holdout): real fair path and RFQs, customer limits drawn per seed
        W = window(H, SPLIT) if gen == "holdout" else H
        S = replay_session(K, W, n_int=min(n_int, SPLIT - 11), seed=seed, limit_bps=tuple(opts.get("limit_bps", (3.0, 25.0))))
        return K, S, ROSTER_R8
    if gen == "r8train":
        Kt = copy.copy(K); Kt.name = "r8train"
        roster = opts.get("roster") or train_roster()
    else:
        Kt = K
        roster = opts.get("roster") or ROSTER_R8
    if opts.get("cust_perm") == "reverse":           # smart become dumb and vice versa (prior is wrong)
        roster = {c: 1.0 - x for c, x in roster.items()}
    S = synth_session(Kt, n_int, seed, roster=roster, horizon=int(opts.get("cust_horizon", HORIZON)), rfq_max=K.rfq_max,
                      rfq_mode=opts.get("rfq_mode", "uniform"), n_events=opts.get("n_events", 9),
                      event_mean=tuple(opts.get("event_mean", (0.5, 1.5))), event_window=opts.get("event_window", 10),
                      event_informed=False, limit_bps=tuple(opts.get("limit_bps", (3.0, 25.0))),
                      acc_mult=opts.get("acc_mult", 1.0), vol_mult=opts.get("vol_mult", 1.0))
    return K, S, roster


def job(args):
    roster_spec, gen, n_int, seed, opts = args
    K, S, roster = make_session(gen, n_int, seed, opts)
    clock = FakeClock()
    dealers = []
    for lab, path, prm in roster_spec:
        d = R.load_dealer(path, prm)
        mod = sys.modules.get(type(d).__module__)
        if mod is not None and getattr(mod, "time", None) is time:
            mod.time = clock
        dealers.append((lab, Timed(d)))
    order_mode = opts.get("order_mode", "random")
    if order_mode == "session":
        # live-like race: the exchange broadcasts to dealers in connection order (random per session), so the order is
        # fixed within a session and reshuffled between sessions (same permutation for every variant of a bench)
        perm = np.random.default_rng(seed + 7770).permutation(len(dealers))
        dealers = [dealers[i] for i in perm]
        order_mode = "fixed"
        # balanced seats: {seed: seat} puts `ours` at that seat (1 = first to the exchange) in that session
        smap = opts.get("seat_map") or {}
        if str(seed) in smap:
            j = [lab for lab, _ in dealers].index("ours")
            dealers.insert(int(smap[str(seed)]) - 1, dealers.pop(j))
    if opts.get("seat_of") is not None:
        j = [lab for lab, _ in dealers].index(opts["seat_of"])
        seat = int(opts.get("seat", 1))
        dealers.insert(seat - 1 if seat > 0 else len(dealers), dealers.pop(j))
    types = R.customer_types(roster)
    field = R.Field(opts.get("field", "none"), types, seed, opts.get("field_scale", 1.0))
    t0 = time.time()
    res = R.run_session(K, S, dealers, field=field, seed=seed, quote_every="last", cap=tuple(opts.get("cap", (0.003, 0.012))),
                        cap_mult=opts.get("cap_mult", 1.0), hl_sigma=opts.get("hl_sigma", 0.4),
                        damping=opts.get("damping", 0.01), horizon=HORIZON,
                        version_on_trade=opts.get("version_on_trade", True), order_mode=order_mode,
                        latency=opts.get("latency", 0.0), stale=opts.get("stale", 0.0),
                        time_calls=opts.get("time_calls", False),
                        rival_impact=lambda book, S_, row, k, rng: clock.set(row))
    for lab, d in dealers:
        res[lab]["cpu"] = d.cpu
    out = {lab: {k: (float(v[k]) if not isinstance(v[k], (list, dict)) else v[k]) for k in KEYS} for lab, v in res.items()}
    for lab, v in res.items():
        out[lab]["err_sample"] = v["errors"][:2]
        by = {"smart": [0, 0.0, 0.0, 0.0], "dumb": [0, 0.0, 0.0, 0.0], "neutral": [0, 0.0, 0.0, 0.0]}
        for c, x in v["by_cust"].items():
            t = types.get(c, "neutral")
            by[t][0] += x[0]; by[t][1] += x[2]; by[t][2] += x[3]; by[t][3] += x[4]
        out[lab]["by_type"] = by
    return seed, out, time.time() - t0


def build_spec(field, swaps=(), drops=()):
    spec = [list(x) for x in FIELDS[field]]
    for d in drops:
        spec = [x for x in spec if x[0] != d]
    for lab, path, prm in swaps:
        hit = [x for x in spec if x[0] == lab]
        if hit:
            hit[0][1], hit[0][2] = path, prm
        else:
            spec.append([lab, path, prm])
    return [tuple(x) for x in spec]


def run_jobs(jobs, workers, done=None, on_done=None):
    """done: {seed: result} already computed (skipped); on_done(seed, out) is called after every finished session, so a
    killed run loses at most the sessions in flight."""
    from concurrent.futures import as_completed
    results, secs = dict(done or {}), []
    todo = [j for j in jobs if j[3] not in results]
    if workers > 1 and len(todo) > 1:
        with ProcessPoolExecutor(workers) as ex:
            for f in as_completed([ex.submit(job, j) for j in todo]):
                seed, out, dt = f.result()
                results[seed] = out; secs.append(dt)
                if on_done:
                    on_done(seed, out)
    else:
        for j in todo:
            seed, out, dt = job(j)
            results[seed] = out; secs.append(dt)
            if on_done:
                on_done(seed, out)
    return results, (secs or [0.0])


def paired(results_by_variant, base, key="pnl"):
    """Paired difference of each variant's `ours` result to the base variant (same seeds)."""
    b = results_by_variant[base]
    out = {}
    for v, res in results_by_variant.items():
        seeds = sorted(set(res) & set(b))
        d = np.array([res[s]["ours"][key] - b[s]["ours"][key] for s in seeds])
        out[v] = (float(d.mean()), float(d.std(ddof=1) / np.sqrt(len(d))) if len(d) > 1 else 0.0,
                  float((d > 0).mean()) if len(d) else 0.0)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--field", default="r6like")
    ap.add_argument("--swap", action="append", default=[], help="label=path[:json params] replaces (or adds) a slot")
    ap.add_argument("--drop", action="append", default=[])
    ap.add_argument("--bench", default=None, help='json {variant: [path, params]} or @file: each takes the "ours" slot')
    ap.add_argument("--sessions", type=int, default=12)
    ap.add_argument("--intervals", type=int, default=400)
    ap.add_argument("--seed", type=int, default=50000)
    ap.add_argument("--gen", default="r8train", choices=["r8train", "r8", "holdout", "trainreplay"])
    ap.add_argument("--opts", default="{}")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2)))
    ap.add_argument("--out", default=None)
    ap.add_argument("--quiet", action="store_true", help="bench: print only the ours rows and the paired table")
    a = ap.parse_args(argv)
    opts = json.loads(a.opts)
    swaps = []
    for s in a.swap:
        lab, rest = s.split("=", 1)
        path, prm = R.parse_bot(rest)
        swaps.append((lab, path, prm))
    t0 = time.time()
    if a.bench:
        txt = Path(a.bench[1:]).read_text() if a.bench.startswith("@") else a.bench
        variants = json.loads(txt)
        res_v, rows_v = {}, {}
        # checkpoint: every finished session is saved to OUT.partial.json and reused when the same run is restarted
        ck_path = Path(a.out + ".partial.json") if a.out else None
        ck = json.loads(ck_path.read_text()) if ck_path and ck_path.exists() else {}
        for v, (path, prm) in variants.items():
            spec = build_spec(a.field, list(swaps) + [("ours", path, prm)], a.drop)
            jobs = [(spec, a.gen, a.intervals, a.seed + s, opts) for s in range(a.sessions)]
            sig = json.dumps([spec, a.gen, a.intervals, opts], sort_keys=True, default=str)
            entry = ck.get(v) if ck.get(v, {}).get("sig") == sig else None
            done = {int(k): x for k, x in entry["res"].items()} if entry else {}
            ck[v] = {"sig": sig, "res": {str(k): x for k, x in done.items()}}

            def save(seed, out, v=v):
                ck[v]["res"][str(seed)] = out
                if ck_path:
                    ck_path.parent.mkdir(parents=True, exist_ok=True)
                    tmp = ck_path.with_suffix(".tmp"); tmp.write_text(json.dumps(ck, default=float)); tmp.replace(ck_path)
            res, secs = run_jobs(jobs, a.workers, done=done, on_done=save)
            res = {k: x for k, x in res.items() if a.seed <= k < a.seed + a.sessions}
            res_v[v] = res
            rows = summarise(res, [x[0] for x in spec])
            rows_v[v] = rows
            if not a.quiet:
                print_rows(rows, f"--- variant {v}: {path} {json.dumps(prm)} ({np.mean(secs):.0f} s/session)")
            else:
                r = [r for r in rows if r["bot"] == "ours"][0]
                print(f"variant {v:22s} pnl {r['pnl']:9.0f} se {r['pnl_se']:6.0f} fills {r['n_fill']:6.0f} "
                      f"notional {r['notional'] / 1e6:6.2f}M pts {r['pts'][3]:5.0f} boot {r['pts_boot_mean']:5.0f} "
                      f"ranks {r['ranks']} ploss {r['p_loss']:.2f} impact {r['impact_cost']:7.0f} pen "
                      f"{r['pen_int'] + r['pen_end'] + r['pen_mr']:5.0f} brch {r['breaches']:.1f} cpu {r['cpu']:.0f}s", flush=True)
        base = list(variants)[0]
        print(f"\nfield={a.field} gen={a.gen} {a.sessions} x {a.intervals} seed={a.seed} opts={json.dumps(opts)} "
              f"({time.time() - t0:.0f} s). Paired vs {base} (mean diff, se, share ahead):")
        for key in ("pnl", "n_fill", "notional"):
            pr = paired(res_v, base, key)
            print(f"  {key:9s} " + "  ".join(f"{v}: {m:+.0f} ({se:.0f}, {ah:.2f})" for v, (m, se, ah) in pr.items()))
        if a.out:
            Path(a.out).parent.mkdir(parents=True, exist_ok=True)
            Path(a.out).write_text(json.dumps({"variants": variants, "opts": opts, "args": vars(a), "rows": rows_v,
                                               "per_session": {v: {str(k): x for k, x in r.items()} for v, r in res_v.items()}},
                                              default=float))
        return res_v
    spec = build_spec(a.field, swaps, a.drop)
    jobs = [(spec, a.gen, a.intervals, a.seed + s, opts) for s in range(a.sessions)]
    results, secs = run_jobs(jobs, a.workers)
    rows = summarise(results, [x[0] for x in spec])
    print_rows(rows, f"field={a.field} teams={len(spec)} gen={a.gen} sessions={a.sessions} x {a.intervals} int seed={a.seed} "
                     f"opts={json.dumps(opts)} ({time.time() - t0:.0f} s, {np.mean(secs):.0f} s/session)")
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps({"spec": spec, "opts": opts, "args": vars(a), "rows": rows,
                                           "per_session": {str(k): v for k, v in results.items()}}, default=float))
    return rows


if __name__ == "__main__":
    main()
