"""Team head-to-head: our final (kalp_harsh_r7) vs the teammates' new R7 bots, ALL in the same sessions.

    python round7/analysis/team_h2h.py --sessions 100 --out round7/results/team_h2h/solo.json
    python round7/analysis/team_h2h.py --sessions 100 --crowd mixed6 --field war --out round7/results/team_h2h/crowd.json
    python round7/analysis/team_h2h.py --report round7/results/team_h2h/solo.json

Same setup as final_h2h.py (synthetic sessions fitted on the full R7 history, 400 intervals, R7 roster, horizon 4, one shared
impact book, random call order, version_on_trade). Each bot keeps the customer prior it ships with.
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
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "round7" / "analysis"))
from round6.sim import run as R  # noqa: E402
from round6.sim.arena_pair import CROWDS, CORES  # noqa: E402
from round6.sim.market6 import synth_session, ROSTER_R7  # noqa: E402
from final_h2h import KEYS, SMART, DUMB, s_  # noqa: E402

BOTS = {"kalp_harsh": "round7/final_submission/3089_round7.py",
        "bhavay": "round7/team_bots/bhavay_r7.py",
        "akshit_claude": "round7/team_bots/akshit_claude_r7.py",
        "sayeed_new": "round7/team_bots/sayeed_r7_new.py"}


def job(a):
    seed, n_int, crowd, field = a
    K, H = R.kit("r7")
    S = synth_session(K, n_int, seed, roster=ROSTER_R7, horizon=4, rfq_max=K.rfq_max, event_informed=False)
    bots = [(n, R.load_dealer(p, {})) for n, p in BOTS.items()]
    if crowd:
        bots += [(f"r{j}", R.load_dealer(CORES["r7"], prm)) for j, prm in enumerate(CROWDS[crowd])]
    fld = R.Field(field, R.customer_types(ROSTER_R7), seed, 4.0) if field else None
    t0 = time.time()
    res = R.run_session(K, S, bots, field=fld, seed=seed, quote_every="last", horizon=4, order_mode="random",
                        version_on_trade=True)
    out = {}
    for n in res:
        r = res[n]
        o = {x: float(r[x]) for x in KEYS}
        ty = {"smart": [0, 0.0, 0.0, 0.0], "dumb": [0, 0.0, 0.0, 0.0], "neutral": [0, 0.0, 0.0, 0.0]}
        for c, v in (r.get("by_cust") or {}).items():
            t = ty["smart" if c in SMART else "dumb" if c in DUMB else "neutral"]
            t[0] += v[0]; t[1] += v[2]; t[2] += v[3]; t[3] += v[4]
        o["by_type"] = ty
        out[n] = o
    return seed, out, time.time() - t0


def ps_points(N, pnl, vol, ordr, P=2500.0):
    """Quadratic PS rule among the bots present: only positive-mean-PnL bots score; dense ranking, r = 0 for 1st."""
    elig = [i for i in range(len(pnl)) if pnl[i] > 0]
    pts = np.zeros(len(pnl))
    for v, w in ((pnl, P), (vol, P / 2), (ordr, P / 2)):
        vals = sorted({v[i] for i in elig}, reverse=True)
        for i in elig:
            pts[i] += ((N - vals.index(v[i])) / N) ** 2 * w
    return pts


def report(path):
    data = json.load(open(path)); n = len(data)
    names = list(BOTS); others = [b for b in data[0][1] if b not in BOTS]
    M = {k: np.array([[o[1][b][k] for b in names] for o in data]) for k in KEYS}
    print(f"`{path}`: {n} sessions x 400 intervals; " + (f"plus {len(others)} rival bots" if others else "the four bots only") + "\n")
    print("| bot | mean PnL | sd | se | median | worst | losing | fills | notional | flow edge | exchange PnL | fees | impact | penalties | breaches | errors |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for i, b in enumerate(names):
        p = M["pnl"][:, i]; pen = M["pen_int"][:, i] + M["pen_end"][:, i] + M["pen_mr"][:, i]
        print(f"| **{b}** | {s_(p.mean())} | {p.std(ddof=1) / 1e3:.1f}k | {p.std(ddof=1) / np.sqrt(n) / 1e3:.1f}k | {s_(np.median(p))} | {s_(p.min())} | "
              f"{np.mean(p < 0):.0%} | {M['n_fill'][:, i].mean():,.0f} | {M['notional'][:, i].mean() / 1e6:.2f}M | {s_(M['edge_fair'][:, i].mean())} | "
              f"{s_(M['inventory_pnl'][:, i].mean())} | {s_(-M['fees'][:, i].mean())} | {s_(-M['impact_cost'][:, i].mean())} | {pen.mean():,.0f} | "
              f"{M['breaches'][:, i].mean():.2f} | {int(M['n_errors'][:, i].sum())} |")
    print("\n**Paired vs kalp_harsh (same sessions)**\n")
    print("| bot | PnL diff | se | t | fills diff | notional diff |"); print("|---|---:|---:|---:|---:|---:|")
    for i, b in enumerate(names[1:], 1):
        d = M["pnl"][:, i] - M["pnl"][:, 0]; se = d.std(ddof=1) / np.sqrt(n)
        print(f"| {b} | {s_(d.mean())} | {se / 1e3:.1f}k | {d.mean() / se:+.1f} | {(M['n_fill'][:, i] - M['n_fill'][:, 0]).mean():+,.0f} | "
              f"{(M['notional'][:, i] - M['notional'][:, 0]).mean() / 1e6:+.2f}M |")
    allnames = names + others; N = len(allnames)
    A = {k: np.array([[o[1][b][k] for b in allnames] for o in data]) for k in ("pnl", "notional", "n_fill")}
    pts = ps_points(N, A["pnl"].mean(0), A["notional"].sum(0), A["n_fill"].sum(0))
    print(f"\n**Rankings over the {n} sessions among {N} bots (mean PnL, summed notional, summed filled orders); PS quadratic points, P=2500**\n")
    print("| bot | mean PnL | notional (sum) | orders (sum) | points |"); print("|---|---:|---:|---:|---:|")
    for i, b in enumerate(names):
        print(f"| {b} | {s_(A['pnl'][:, i].mean())} | {A['notional'][:, i].sum() / 1e6:,.0f}M | {A['n_fill'][:, i].sum():,.0f} | {pts[i]:,.0f} |")
    rng = np.random.default_rng(0); wins = np.zeros(len(names)); ptsum = np.zeros(len(names)); B = 2000
    for _ in range(B):
        idx = rng.integers(n, size=n); Ab = {k: v[idx] for k, v in A.items()}
        ptsum += ps_points(N, Ab["pnl"].mean(0), Ab["notional"].sum(0), Ab["n_fill"].sum(0))[:len(names)]
        wins[int(np.argmax(Ab["pnl"].mean(0)[:len(names)]))] += 1
    print(f"\nBootstrap over sessions ({B} resamples): P(highest mean PnL of the four) / mean points\n")
    for i, b in enumerate(names):
        print(f"- {b}: {wins[i] / B:.0%} / {ptsum[i] / B:,.0f}")
    print("\n**Flow by customer type (per session: fills, notional, edge vs fair)**\n")
    print("| bot | type | fills | notional | edge |"); print("|---|---|---:|---:|---:|")
    for b in names:
        for t in ("smart", "dumb", "neutral"):
            v = np.array([o[1][b]["by_type"][t] for o in data]).mean(0)
            print(f"| {b} | {t} | {v[0]:,.0f} | {v[1] / 1e6:.2f}M | {s_(v[2])} |")
    if others:
        cp = np.array([[o[1][r]["pnl"] for r in others] for o in data]).mean(0)
        print(f"\nRival crowd mean PnL per bot: {s_(cp.mean())} (range {s_(cp.min())} to {s_(cp.max())}).")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", type=int, default=100); ap.add_argument("--intervals", type=int, default=400)
    ap.add_argument("--seed", type=int, default=97000); ap.add_argument("--crowd", default=None)
    ap.add_argument("--field", default=None); ap.add_argument("--workers", type=int, default=11)
    ap.add_argument("--out"); ap.add_argument("--report")
    a = ap.parse_args()
    if a.report:
        report(a.report); sys.exit()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    jobs = [(a.seed + s, a.intervals, a.crowd, a.field) for s in range(a.sessions)]
    out = []; t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        for i, r in enumerate(ex.map(job, jobs)):
            out.append(r)
            print(f"session {i + 1}/{a.sessions} ({r[2]:.0f}s, elapsed {time.time() - t0:.0f}s)", flush=True)
            if (i + 1) % 10 == 0 or i + 1 == a.sessions:
                json.dump(out, open(a.out, "w"))
    report(a.out)
