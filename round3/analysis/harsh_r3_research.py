"""Reproducible R3 research. Reads only published r3 training files.

Generated development sessions are explicitly seeded; never loads saved test
datasets. Validation seeds are independent of all tuning seeds. Candidate bots
play separately against the same 22 opponents, avoiding sibling cannibalisation.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import inspect
import json
import math
from pathlib import Path
import random
import statistics as st
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round3.sim import r3sim as S
from round3.sim.points import population

HARSH = "round3/strategies/harsh_r3_v1.py"
KALP = "round3/strategies/kalp_r3_v2.py"
SAYEED = "round3/strategies/sayeed_r3_mm.py"
# Freeze the new-book rival archetype independently of submission tuning.
# Otherwise changing Dealer defaults would silently change our benchmark.
RIVAL_HARSH = dict(mom_hl=20.0, mom_sat=.05, flow_w=.01, flow_lam=.9,
                   book=1., c_book=1., band=4., edge_small=-.08, edge_big=-.04,
                   edge_safe=.02, g0=.7, guard_full=80., drift_beta=.3,
                   arb_thr=.10, arb_size=20., c_skew=0., adaptive=False,
                   learn=False, subsidy_order=.3, subsidy_volume=.04,
                   level0=.5, step=.12, informed=list(S.FITTED_INFORMED),
                   c_gap=0., separate=False)


def score(table):
    """Zero-based competition positions; ties share occupied-position points.

    N includes ineligible teams. No premature PnL rounding at the eligibility
    cliff. Ties compare cents on money metrics, exact counts on orders.
    """
    n = len(table)
    out = {k: dict(total=0.0, pnl=0.0, vol=0.0, orders=0.0,
                   rank_pnl=None, rank_vol=None, rank_orders=None) for k in table}
    eligible = [k for k, v in table.items() if v[0] > 0]
    for j, metric, weight in ((0, "pnl", 1000), (1, "vol", 500), (2, "orders", 500)):
        keys = [k for k in eligible if j == 0 or table[k][2] > 0]
        groups = {}
        for k in keys:
            value = table[k][j] if j == 2 else round(table[k][j], 2)
            groups.setdefault(value, []).append(k)
        better = 0
        for value in sorted(groups, reverse=True):
            tied = groups[value]
            points = st.mean(weight * ((n - i) / n) ** 2 for i in range(better, better + len(tied)))
            for k in tied:
                out[k][metric] = points
                out[k]["total"] += points
                out[k]["rank_" + metric] = better + 1
            better += len(tied)
    return out


def field(name, seed=17):
    """22 rivals, including peers with the SAME strong book as our baseline.

    Existing population() truncates its 39 archetypes for n=22, biasing the mix.
    Sample the complete population instead, preserving a varied field.
    """
    rng = random.Random(seed)
    if name in ("competitive", "hogwar", "volwar_hard", "trend", "aware"):
        return rng.sample(population(name, n=39, seed=seed), 22)
    specs = rng.sample(population("volwar_hard" if name == "arms" else "hogwar", n=39, seed=seed), 14)
    for i in range(8):
        if name == "arms":
            path, kw = HARSH, dict(RIVAL_HARSH, mom_hl=[10, 20, 35, 50][i % 4], mom_sat=[0.03, 0.06][i % 2],
                                   edge_small=[-0.08, -0.15, -0.25, -0.1][i % 4], edge_big=-0.08)
        elif i < 4:
            path, kw = SAYEED, dict(mom_hl=[10, 20, 35, 50][i], edge_small=-0.12, edge_big=-0.06)
        else:
            path, kw = KALP, dict(mom_hl=[10, 20, 35, 50][i - 4], edge_hi=-0.12, order_hi=-0.5)
        specs.append((f"peer{i}", path, kw))
    return specs


def task(arg):
    name, path, params, scenario, seed, field_seed = arg
    pop, customers, dm = scenario
    price_kw = {}
    variants = {"fit_vol2": ("fit", dict(vol_mult=2.0)),
                "fit_fastdrift": ("fit", dict(params=dict(rho=.95))),
                "fit_slowdrift": ("fit", dict(params=dict(rho=.997))),
                "clean_revert": ("clean", dict(params=dict(rho=-.3, q=.05)))}
    if customers in variants:
        customers, price_kw = variants[customers]
    opponents = field(pop, seed=field_seed) if pop != "fast" else []
    r = S.run_session([("candidate", path, params)] + opponents,
                      field="mixed" if pop == "fast" else "none", seed=seed,
                      customers=customers, drift_mult=dm, intervals=10, rfqs=50, **price_kw)
    ds = r["dealers"]
    return name, scenario, seed, {k: {m: v[m] for m in
        ("pnl", "cust_notional", "cust_trades", "penalties", "stopped", "rejects", "max_call_ms", "fees", "edge_fair")}
        for k, v in ds.items()}


def evaluate(candidates, scenarios, sessions, seed, jobs, output, field_seed=17):
    resolved = []
    hashes = {}
    for name, path, params in candidates:
        cls = S.load_dealer_class(path)
        defaults = {k: p.default for k, p in inspect.signature(cls).parameters.items()
                    if p.default is not inspect.Parameter.empty}
        resolved.append((name, path, dict(defaults, **params)))
        hashes[path] = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
    candidates = resolved
    tasks = [(name, path, params, scenario, seed + i, field_seed) for scenario in scenarios
             for name, path, params in candidates for i in range(sessions)]
    t0 = time.monotonic()
    groups = {}
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        for i, (name, scenario, sd, result) in enumerate(ex.map(task, tasks, chunksize=4), 1):
            groups.setdefault((name, scenario), []).append(result)
            if i % max(50, len(tasks) // 10) == 0:
                print(f"{i}/{len(tasks)} sessions {time.monotonic()-t0:.0f}s", flush=True)
    for path, digest in hashes.items():
        if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Source changed during evaluation: {path}. Rerun on frozen code.")
    summary = []
    for (name, scenario), rows in groups.items():
        table = {k: (st.mean(x[k]["pnl"] for x in rows), sum(x[k]["cust_notional"] for x in rows),
                     sum(x[k]["cust_trades"] for x in rows)) for k in rows[0]}
        sc = score(table)["candidate"]
        pnls = [x["candidate"]["pnl"] for x in rows]
        row = dict(name=name, scenario=scenario, n=sessions, **sc,
                   avg_pnl=st.mean(pnls), se=st.stdev(pnls) / math.sqrt(sessions) if sessions > 1 else 0,
                   fills=table["candidate"][2] / sessions,
                   notional=table["candidate"][1] / sessions,
                   penalties=st.mean(x["candidate"]["penalties"] for x in rows),
                   stopped=sum(bool(x["candidate"]["stopped"]) for x in rows),
                   rejects=sum(sum(x["candidate"]["rejects"].values()) for x in rows),
                   max_call=max(x["candidate"]["max_call_ms"] for x in rows))
        summary.append(row)
        print(f"{name:20} {str(scenario):38} pts={sc['total']:7.1f} pnl={row['avg_pnl']:8.1f} +/-{row['se']:5.1f} fills={row['fills']:5.1f}", flush=True)
    # Store individual session outcomes to permit paired deltas/bootstrap checks.
    data = dict(candidates=candidates, source_sha256=hashes, scenarios=scenarios, sessions=sessions, seed=seed, field_seed=field_seed,
                summary=summary, groups=[dict(name=k[0], scenario=k[1], rows=v) for k, v in groups.items()])
    target = ROOT / output
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--phase", choices=["book", "quote", "final"], default="book")
    p.add_argument("--sessions", type=int, default=60)
    p.add_argument("--seed", type=int, default=310000)
    p.add_argument("--jobs", type=int, default=8)
    p.add_argument("--field-seed", type=int, default=17)
    p.add_argument("--spec", help="Explicit JSON candidates/scenarios; overrides phase defaults")
    p.add_argument("--output", default="out/harsh_r3/book.json")
    a = p.parse_args()
    if a.spec:
        spec = json.loads(Path(a.spec).read_text())
        candidates, scenarios = spec["candidates"], [tuple(s) for s in spec["scenarios"]]
    elif a.phase == "book":
        candidates = [("sayeed", SAYEED, {}), ("kalp", KALP, {})]
        candidates += [(f"h{hl}_c{cb}", HARSH, dict(mom_hl=hl, c_book=cb))
                       for hl in (10, 20, 35, 50) for cb in (0.0, 1.0)]
        scenarios = [("fast", "fit", 1.0), ("fast", "impact", 1.0), ("fast", "clean", 0.0)]
    elif a.phase == "quote":
        base = dict(mom_hl=35.0)
        candidates = [("sayeed", SAYEED, {}), ("kalp", KALP, {})]
        candidates += [(name, HARSH, dict(base, **kw)) for name, kw in (
            ("static", {}),
            ("tight", dict(edge_small=-0.15, edge_big=-0.08)),
            ("patient", dict(edge_small=-0.04, edge_big=-0.02)),
            ("controller", dict(adaptive=True, subsidy_order=0.6, subsidy_volume=0.08)),
            ("learner", dict(learn=True, edge_small=-0.15, edge_big=-0.08)),
            ("ctl_learn", dict(adaptive=True, learn=True, subsidy_order=0.6, subsidy_volume=0.08)))]
        scenarios = [(p, c, d) for p in ("peers", "arms")
                     for c, d in (("fit", 1.0), ("impact", 1.0))]
    else:
        candidates = [("harsh", HARSH, {}), ("sayeed", SAYEED, {}), ("kalp", KALP, {})]
        scenarios = [(p, c, d) for p in ("competitive", "peers", "arms")
                     for c, d in (("fit", 1.0), ("impact", 1.0), ("clean", 0.0))]
    evaluate(candidates, scenarios, a.sessions, a.seed, a.jobs, a.output, field_seed=a.field_seed)


if __name__ == "__main__":
    main()
