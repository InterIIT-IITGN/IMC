"""Final head-to-head: Harsh's bot (fast build) vs kalp_sayeed_r7 (the current final) in the SAME synthetic sessions.

    python round7/analysis/final_h2h.py --sessions 100 --out round7/results/final_h2h/h2h.json
    python round7/analysis/final_h2h.py --sessions 100 --crowd mixed6 --field war --out round7/results/final_h2h/crowd.json
    python round7/analysis/final_h2h.py --report round7/results/final_h2h/h2h.json

Sessions: the synthetic generator fitted on the full R7 history (`synth_r7.json`), 400 intervals, RFQs uniform 0-280, the 12 R7
customer ids with their R7 accuracies (`ROSTER_R7`, horizon 4; customers do not foresee events). Both bots compete for the
same RFQs and share one impact book; call order random every row; price_version moves on trades (as the organisers' engine).
Each bot keeps the customer prior it ships with (Harsh: training half; final: all 300 intervals).
--crowd mixed6 --field war adds the team's live-calibrated rival crowd (6 bots) and stand-in rival quotes (x4).
--latency L --stale S: the live-runner latency model of round6 E44 (engine6): the on_market() batch lands after quote(), a
hedge batch lands one row late with probability L, a late batch is rejected whole with probability S (same for every bot).
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1"); os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round6.sim import run as R  # noqa: E402
from round6.sim.arena_pair import CROWDS, CORES  # noqa: E402
from round6.sim.market6 import synth_session, ROSTER_R7  # noqa: E402

BOTS = {"harsh": "round7/harsh/harsh_r7_v1_fast.py", "final": "round7/strategies/kalp_sayeed_r7.py"}   # = the final until 2026-11-19 (same code below the docstring)
KEYS = ("pnl", "n_fill", "notional", "units", "edge_fair", "inventory_pnl", "fees", "impact_cost", "ex_units", "ex_notional",
        "breaches", "halted", "n_errors", "pen_int", "pen_end", "pen_mr", "max_call")
SMART = {"VE4H", "XC0Y", "YW1W"}; DUMB = {"GW3U", "VS9Y", "GN9K"}


def job(a):
    seed, n_int, crowd, field, lat, stale = a
    K, H = R.kit("r7")
    S = synth_session(K, n_int, seed, roster=ROSTER_R7, horizon=4, rfq_max=K.rfq_max, event_informed=False)
    bots = [(n, R.load_dealer(p, {})) for n, p in BOTS.items()]
    if crowd:
        bots += [(f"r{j}", R.load_dealer(CORES["r7"], prm)) for j, prm in enumerate(CROWDS[crowd])]
    fld = R.Field(field, R.customer_types(ROSTER_R7), seed, 4.0) if field else None
    t0 = time.time()
    res = R.run_session(K, S, bots, field=fld, seed=seed, quote_every="last", horizon=4, order_mode="random",
                        version_on_trade=True, latency=lat, stale=stale)
    out = {}
    for n in res:
        r = res[n]
        o = {x: float(r[x]) for x in KEYS}
        ty = {"smart": [0, 0.0, 0.0, 0.0], "dumb": [0, 0.0, 0.0, 0.0], "neutral": [0, 0.0, 0.0, 0.0]}
        for c, v in (r.get("by_cust") or {}).items():       # [fills, qty, notional, edge vs fair, 4-interval markout]
            t = ty["smart" if c in SMART else "dumb" if c in DUMB else "neutral"]
            t[0] += v[0]; t[1] += v[2]; t[2] += v[3]; t[3] += v[4]
        o["by_type"] = ty
        out[n] = o
    return seed, out, time.time() - t0


def s_(x):
    return f"{x / 1e3:+.1f}k"


def report(path):
    data = json.load(open(path))
    n = len(data)
    names = [b for b in BOTS]
    others = [b for b in data[0][1] if b not in BOTS]
    M = {k: np.array([[o[1][b][k] for b in names] for o in data]) for k in KEYS}
    print(f"`{path}`: {n} sessions x 400 intervals" + (f", plus {len(others)} rival bots in the same sessions" if others else
                                                       ", the two bots only (no rivals)") + "\n")
    print("| bot | mean PnL | sd | se | median | worst | best | losing sessions | fills | notional | units | flow edge vs fair | "
          "exchange PnL (inventory) | fees | impact | exchange notional | penalties | breaches | errors|")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for i, b in enumerate(names):
        p = M["pnl"][:, i]
        pen = M["pen_int"][:, i] + M["pen_end"][:, i] + M["pen_mr"][:, i]
        print(f"| **{b}** | {s_(p.mean())} | {p.std(ddof=1) / 1e3:.1f}k | {p.std(ddof=1) / np.sqrt(n) / 1e3:.1f}k | {s_(np.median(p))} | "
              f"{s_(p.min())} | {s_(p.max())} | {np.mean(p < 0):.0%} | {M['n_fill'][:, i].mean():,.0f} | "
              f"{M['notional'][:, i].mean() / 1e6:.2f}M | {M['units'][:, i].mean():,.0f} | {s_(M['edge_fair'][:, i].mean())} | "
              f"{s_(M['inventory_pnl'][:, i].mean())} | {s_(-M['fees'][:, i].mean())} | {s_(-M['impact_cost'][:, i].mean())} | "
              f"{M['ex_notional'][:, i].mean() / 1e6:.1f}M | {pen.mean():,.0f} | {M['breaches'][:, i].mean():.2f} | "
              f"{int(M['n_errors'][:, i].sum())} |")
    print()
    h, f = names.index("harsh"), names.index("final")
    print("**Paired, harsh minus final (same sessions)**\n")
    print("| measure | mean diff | se | t | harsh ahead in |")
    print("|---|---:|---:|---:|---:|")
    for k, lab, sc in (("pnl", "PnL", 1e3), ("n_fill", "fills", 1), ("notional", "notional", 1e6)):
        d = M[k][:, h] - M[k][:, f]; se = d.std(ddof=1) / np.sqrt(n)
        unit = "k" if sc == 1e3 else "M" if sc == 1e6 else ""
        fmt = (lambda x: f"{x / sc:+.2f}{unit}") if sc != 1 else (lambda x: f"{x:+,.0f}")
        print(f"| {lab} | {fmt(d.mean())} | {fmt(se).lstrip('+')} | {d.mean() / se:+.1f} | {np.mean(d > 0):.0%} of sessions |")
    print()
    print(f"**Rankings over the {n} sessions (what the points rank: mean PnL, total customer notional, total filled orders)**\n")
    print("| ranking | harsh | final | leader |")
    print("|---|---:|---:|---|")
    for k, lab, fmt in (("pnl", "mean PnL", lambda x: s_(x)), ("notional", "customer notional (sum)", lambda x: f"{x / 1e6:,.0f}M"),
                        ("n_fill", "orders filled (sum)", lambda x: f"{x:,.0f}")):
        v = M[k].mean(0) if k == "pnl" else M[k].sum(0)
        print(f"| {lab} | {fmt(v[h])} | {fmt(v[f])} | {'harsh' if v[h] > v[f] else 'final'} |")
    rng = np.random.default_rng(0)
    bh = [M["pnl"][idx].mean(0) for idx in (rng.integers(n, size=n) for _ in range(4000))]
    bh = np.array(bh)
    print(f"\nBootstrap over sessions: harsh has the higher mean PnL in {np.mean(bh[:, h] > bh[:, f]):.0%} of resamples; "
          f"P(mean PnL <= 0): harsh {np.mean(bh[:, h] <= 0):.2f}, final {np.mean(bh[:, f] <= 0):.2f}.\n")
    print("**Customer flow by customer type (per session: fills, notional, edge vs fair, 4-interval markout)**\n")
    print("| bot | type | fills | notional | edge vs fair | markout |")
    print("|---|---|---:|---:|---:|---:|")
    for b in names:
        for t in ("smart", "dumb", "neutral"):
            v = np.array([o[1][b]["by_type"][t] for o in data]).mean(0)
            print(f"| {b} | {t} | {v[0]:,.0f} | {v[1] / 1e6:.2f}M | {s_(v[2])} | {s_(v[3])} |")
    if others:
        cp = np.array([[o[1][r]["pnl"] for r in others] for o in data]).mean(0)
        print(f"\nRival crowd mean PnL per bot: {s_(cp.mean())} (range {s_(cp.min())} to {s_(cp.max())}).")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", type=int, default=100); ap.add_argument("--intervals", type=int, default=400)
    ap.add_argument("--seed", type=int, default=95000); ap.add_argument("--crowd", default=None)
    ap.add_argument("--field", default=None); ap.add_argument("--workers", type=int, default=11)
    ap.add_argument("--latency", type=float, default=0.0, help="P(a hedge batch lands one row late); the row-0 book always lands after quote() when > 0")
    ap.add_argument("--stale", type=float, default=0.0, help="P(a late batch is rejected whole, STALE_PRICE)")
    ap.add_argument("--out"); ap.add_argument("--report")
    a = ap.parse_args()
    if a.report:
        report(a.report); sys.exit()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    jobs = [(a.seed + s, a.intervals, a.crowd, a.field, a.latency, a.stale) for s in range(a.sessions)]
    out = []; t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        for i, r in enumerate(ex.map(job, jobs)):
            out.append(r)
            print(f"session {i + 1}/{a.sessions} ({r[2]:.0f}s, elapsed {time.time() - t0:.0f}s)", flush=True)
            if (i + 1) % 10 == 0 or i + 1 == a.sessions:
                json.dump(out, open(a.out, "w"))
    report(a.out)
