"""E15 stage 1, fast simulator: the mechanism ideas (S2, S4, S6, B1, B2, B4, B6) and the B7 stress suite on the top bots.

Every variant plays ALONE against fixed rivals (round8/fields/rivals_e13.json: raj_v3, harsh_v1, bhavay) + the mixed6 crowd,
one session per (scenario, seed, variant); every variant is paired with its own bot's default on the same seeds
(arena8.py --solo design, E13). Scenarios:
  synth      train-half synthetic 400-interval sessions (synth_r8train.json, train roster), seeds 870000..
  holdout    the real held-out half (intervals 151-289) replayed, 139 intervals, seeds 875000..
  B7 stress (synthetic, 400 intervals, seeds 870000.. so they pair with synth): unif (customers uninformed), half
             (accuracy edge x0.5), drift (edge decays linearly to 0 over the session), h5 / h7 (customer horizon 5 / 7;
             the bots assume 6), rfq0 / rfq320 (0 / 320 RFQs every interval), slow (latency 0.5, stale 0.2: half the
             hedge batches land a row late, a fifth of those rejected).
Jobs run seed-block by seed-block (all variants on seeds 0-9, then 10-19, ...) so every variant always has the same n.

    docker run -d --cpus 8 ... imc-r8-sim python round8/analysis/ideas_fast.py run --plan round8/analysis/ideas_plan.json \
        --out round8/results/ideas/fast.json --workers 8
    ... python round8/analysis/ideas_fast.py report --out round8/results/ideas/fast.json > round8/results/ideas/fast_report.md
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1"); os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "round8" / "analysis"))
import arena8 as A  # noqa: E402
from round6.sim import run as R  # noqa: E402
from round6.sim.arena_pair import CROWDS, CORES  # noqa: E402
from round6.sim.market6 import synth_session, replay_session, ROSTER_R8  # noqa: E402

SEED0 = {"synth": 870000, "holdout": 875000}
STRESS = {"unif": {"acc_mult": 0.0}, "half": {"acc_mult": 0.5}, "drift": {"drift": 1.0}, "h5": {"horizon": 5},
          "h7": {"horizon": 7}, "rfq0": {"rfq_mode": "zero"}, "rfq320": {"rfq_mode": "max"},
          "slow": {"latency": 0.5, "stale": 0.2}}


def session(scen, seed):
    K, Kt, H, roster = A.setup()
    if scen == "holdout":
        return K, replay_session(K, A.window(H, A.SPLIT), n_int=A.SPLIT - 11, seed=seed), {}, roster
    st = STRESS.get(scen, {})
    kw = {k: v for k, v in st.items() if k in ("acc_mult", "rfq_mode")}
    S = synth_session(Kt, 400, seed, roster=roster, horizon=st.get("horizon", A.HOR), rfq_max=K.rfq_max,
                      event_informed=False, **kw)
    if st.get("drift"):
        # accuracy edge x m(k), m from 1 to 1 - drift over the session: flip each side with probability (1 - m) / 2
        rng = np.random.default_rng(seed + 77)
        for k, orders in S.orders.items():
            q = 0.5 * st["drift"] * k / S.n_int
            for o in orders:
                if rng.random() < q:
                    o["side"] = "SELL" if o["side"] == "BUY" else "BUY"
    eng = {k: st[k] for k in ("latency", "stale") if k in st}
    return K, S, eng, roster


def job(a):
    scen, seed, name, path, prm, rivals = a
    K, S, eng, roster = session(scen, seed)
    bots = [(name, A.load(path, roster, prm))]
    bots += [("x_" + n, A.load(p, roster, {})) for n, p in rivals.items()]
    bots += [(f"r{j}", R.load_dealer(CORES["r8"], {**q, "roster": roster})) for j, q in enumerate(CROWDS["mixed6"])]
    t0 = time.time()
    res = R.run_session(K, S, bots, field=R.Field("war", R.customer_types(ROSTER_R8), seed, 4.0), seed=seed,
                        quote_every="last", horizon=A.HOR, order_mode="random", version_on_trade=True, **eng)
    me = bots[0][1]
    out = {k: float(res[name][k]) for k in A.KEYS}
    out["failed"] = int(getattr(me, "failed", 0))
    if getattr(me, "b4_log", None):
        out["b4_h"] = me.b4_log[-1][1]
    return scen, seed, name, out, time.time() - t0


def run(plan, out_path, workers, seeds, block):
    P = json.loads(Path(plan).read_text())
    rivals = json.loads((ROOT / P.get("rivals", "round8/fields/rivals_e13.json")).read_text())
    done = json.load(open(out_path)) if Path(out_path).is_file() else []
    seen = {(d[0], d[1], d[2]) for d in done}
    jobs = []
    for b0 in range(0, seeds, block):
        for scen in P["order"]:
            for name in P["scen"][scen]:
                v = P["variants"][name]
                for s in range(b0, min(seeds, b0 + block)):
                    seed = SEED0.get(scen, SEED0["synth"]) + s
                    if (scen, seed, name) not in seen:
                        jobs.append((scen, seed, name, v[0], v[1], rivals))
    print(f"{len(jobs)} sessions to run ({len(done)} done) -> {out_path}", flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        for i, r in enumerate(ex.map(job, jobs, chunksize=1)):
            done.append(list(r))
            if (i + 1) % 20 == 0 or i + 1 == len(jobs):
                json.dump(done, open(out_path, "w"))
                print(f"{i + 1}/{len(jobs)} (last {r[4]:.0f}s, elapsed {time.time() - t0:.0f}s)", flush=True)


def report(out_path, plan):
    P = json.loads(Path(plan).read_text())
    done = json.load(open(out_path))
    by = {}
    for scen, seed, name, res, dt in done:
        by.setdefault(scen, {}).setdefault(name, {})[seed] = res
    print(f"# E15 fast-simulator idea tests ({out_path}, {len(done)} sessions)\n")
    print("Paired vs the variant's own bot default on the same seeds. diff / se / t = PnL per session; x fills / x notional ="
          " ratios of sums; R7-row points = our live R7 row (3,008 pts, 5th) scaled by the variant/default ratios of (PnL, fills,"
          " notional), PS rule, other teams fixed (a points proxy: + means the change buys points at the R7 field's prices).\n")
    for scen in P["order"]:
        tb = by.get(scen, {})
        if not tb:
            continue
        print(f"## {scen}\n")
        print("| variant | base | n | mean PnL | diff | se | t | x fills | x notional | R7-row points (base = 3,008) | P(PnL<0) | failed |")
        print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for name in P["scen"][scen]:
            base = P["variants"][name][2]
            if name not in tb:
                continue
            seeds = sorted(set(tb[name]) & set(tb.get(base, {})))
            x = np.array([tb[name][s]["pnl"] for s in seeds]) if seeds else np.array([tb[name][s]["pnl"] for s in tb[name]])
            n = len(x)
            fl = sum(tb[name][s].get("failed", 0) for s in tb[name])
            if name == base or not seeds:
                print(f"| **{name}** | | {len(tb[name])} | {np.mean([v['pnl'] for v in tb[name].values()]):,.0f} | | | | | | | "
                      f"{np.mean([v['pnl'] < 0 for v in tb[name].values()]):.2f} | {fl} |")
                continue
            y = np.array([tb[base][s]["pnl"] for s in seeds])
            d = x - y
            se = d.std(ddof=1) / np.sqrt(n) if n > 1 else float("nan")
            rf = sum(tb[name][s]["n_fill"] for s in seeds) / max(1e-9, sum(tb[base][s]["n_fill"] for s in seeds))
            rn = sum(tb[name][s]["notional"] for s in seeds) / max(1e-9, sum(tb[base][s]["notional"] for s in seeds))
            rp = x.mean() / y.mean() if y.mean() > 0 else float("nan")
            pts = A.r7_points((rp, rf, rn))[0] if rp == rp and rp > 0 else 0.0
            print(f"| {name} | {base} | {n} | {x.mean():,.0f} | {d.mean():+,.0f} | {se:,.0f} | {d.mean() / se if se else 0:+.1f} | "
                  f"{rf:.3f} | {rn:.3f} | {pts:,.0f} | {(x < 0).mean():.2f} | {fl} |")
        print()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=("run", "report"))
    ap.add_argument("--plan", default="round8/analysis/ideas_plan.json")
    ap.add_argument("--out", default="round8/results/ideas/fast.json")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--seeds", type=int, default=100)
    ap.add_argument("--block", type=int, default=10)
    a = ap.parse_args()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    if a.stage == "run":
        run(a.plan, a.out, a.workers, a.seeds, a.block)
    report(a.out, a.plan)


if __name__ == "__main__":
    main()
