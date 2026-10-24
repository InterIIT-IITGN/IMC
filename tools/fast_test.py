"""Fast in-memory backtest and arena simulator.

Runs 500x-1000x faster than run_demo.py / backtest.py by eliminating WebSocket networking,
process spawning, real-time sleep delays, and SQLite disk I/O. Uses the authoritative
in-memory engine directly.

Usage:
    # 50 sessions in ~0.5 seconds:
    python tools/fast_test.py round1/strategies/hem_round1_v3.py --seeds 1-25 --rows 0,300

    # 100 random sessions:
    python tools/fast_test.py round1/strategies/hem_round1_v3.py --rand-seeds 10 --rand-rows 10

    # Fast head-to-head arena (Bot 1 vs Bot 2 vs Bot 3):
    python tools/fast_test.py round1/strategies/hem_round1_v3.py round1/strategies/kalp_v6_round1.py --rand-seeds 10 --rand-rows 10
"""
import argparse
import copy
from dataclasses import asdict
import importlib.util
import json
import math
import os
from pathlib import Path
import random
import statistics as st
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rfq.models import HostConfig, Product, RandomCustomers, ReplayPrices
from rfq.engine import Engine
from demo.demo_exchange import PRODUCT_SPECS, DEFAULT_SPEC
from examples.dealer import Dealer as ExampleDealer


class MemoryStore:
    """Zero-overhead in-memory event sink replacing SQLite disk writes."""
    def __init__(self):
        self.session_id = "fast_sim"

    def commit(self, events, accounts=None, action=None):
        return [(r, {**p, "session_id": self.session_id}) for r, p in events]

    def lookup(self, name, action_id):
        return None

    def close(self):
        pass


def load_dealer_class(path):
    spec = importlib.util.spec_from_file_location("bot_module", str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, "Dealer")


def parse_ints(text, what="list"):
    out = []
    for part in str(text or "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            if "-" in part:
                span, _, step = part.partition(":")
                lo, hi = span.split("-")
                out += list(range(int(lo), int(hi) + 1, int(step or 1)))
            else:
                out.append(int(part))
        except ValueError:
            raise SystemExit(f"--{what}: cannot read {part!r}; use e.g. 1-8 or 0,300,600")
    return out or [42]


def run_session(args_tuple):
    (bot_paths, bot_params_list, seed, start_row, data_path, rules_path,
     intervals, rfqs, opp_edges) = args_tuple

    # 1. Initialize prices and products
    prices = ReplayPrices.from_csv(str(data_path), str(rules_path), start_row=start_row)
    first_row = prices.rows[0]
    products = [Product(p, first_row[p], **PRODUCT_SPECS.get(p, DEFAULT_SPEC)) for p in first_row]

    config = HostConfig(
        products=products,
        price_model=prices,
        customer_model=RandomCustomers(orders_per_interval=rfqs, quantities=(2, 4, 10), limit_offset=(0.03, 0.30)),
        interval_seconds=5.0,
        price_ticks_per_interval=10,
        final_hedge_seconds=2.0,
        seed=seed
    )

    engine = Engine(config, MemoryStore())
    prod_dicts = {p.product_id: p.__dict__ for p in products}

    # 2. Build dealer instances
    dealers = {}
    names = []

    if len(bot_paths) == 1:
        # 1 Bot vs 2 benchmark opponents (exact same setup as run_demo.py)
        names.append("dealer_1")
        dealers["dealer_1"] = load_dealer_class(bot_paths[0])(**bot_params_list[0])
        engine.register("dealer_1")

        low, high = opp_edges if opp_edges else (0.03, 0.20)
        for i in range(2):
            did = f"dealer_{i + 2}"
            names.append(did)
            dealers[did] = ExampleDealer(edge_range=[low, high], seed=seed + i + 2)
            engine.register(did)
    else:
        # Multi-bot arena
        for i, (b_path, b_params) in enumerate(zip(bot_paths, bot_params_list)):
            did = f"dealer_{i + 1}"
            names.append(did)
            dealers[did] = load_dealer_class(b_path)(**b_params)
            engine.register(did)

    def do_hedge(name, bot):
        try:
            trades = bot.hedge(mkt, engine.portfolio(name))
            if trades:
                for item in trades:
                    engine.trade(name, {"product_id": item[0], "side": item[1], "quantity": item[2]}, f"h_{engine.price_version}")
        except Exception:
            pass

    def do_quote(name, bot):
        if not mkt.get("active_orders"):
            return
        try:
            quotes = bot.quote(mkt["active_orders"], mkt, engine.portfolio(name))
            if quotes:
                for oid, q in quotes.items():
                    engine.set_quote(name, oid, q)
        except Exception:
            pass

    # 3. Simulate sequential game loop
    for interval in range(1, intervals + 1):
        mkt = engine.market()
        mkt["products"] = prod_dicts

        # Market start callback
        for name, bot in dealers.items():
            if hasattr(bot, "on_market"):
                try:
                    bot.on_market(mkt, engine.portfolio(name), None)
                except Exception:
                    pass

        # Interval start: quote for all dealers
        for name, bot in dealers.items():
            do_quote(name, bot)

        # Interval 1 initial hedge
        if interval == 1:
            for name, bot in dealers.items():
                do_hedge(name, bot)

        # 10 intra-interval price ticks: quote and hedge after each tick
        for tick in range(10):
            if tick < 9:
                engine.tick()
                mkt = engine.market()
                mkt["products"] = prod_dicts
                for name, bot in dealers.items():
                    do_quote(name, bot)
                    do_hedge(name, bot)

        # Interval boundary matching and RFQ results
        events = engine.advance(final=(interval == intervals))
        for target, ev in events:
            if ev.get("type") == "customer_results":
                for res in ev["results"]:
                    for name, bot in dealers.items():
                        if hasattr(bot, "on_customer_result"):
                            r = dict(res)
                            r["traded"] = (res["winner"] == name)
                            try:
                                bot.on_customer_result(r)
                            except Exception:
                                pass
            elif ev.get("type") == "fill":
                did = ev.get("dealer_id")
                if did in dealers and hasattr(dealers[did], "on_fill"):
                    try:
                        dealers[did].on_fill(ev, engine.portfolio(did), None)
                    except Exception:
                        pass

        # Hedge match fills once portfolio updates
        mkt = engine.market()
        mkt["products"] = prod_dicts
        for name, bot in dealers.items():
            do_hedge(name, bot)

    # 4. Final hedge window (3 ticks, hedge only)
    for tick in range(3):
        if tick < 2:
            engine.tick()
            mkt = engine.market()
            mkt["products"] = prod_dicts
            for name, bot in dealers.items():
                do_hedge(name, bot)

    engine.finish()

    # 5. Extract results
    out = {}
    for name in names:
        pf = engine.portfolio(name)
        out[name] = {
            "pnl": pf["pnl"],
            "cust": pf["customer_trades"],
            "notional": pf["customer_notional"],
            "fees": pf["fees_paid"],
            "penalties": pf["penalties_paid"],
        }
    return seed, start_row, out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("bots", nargs="+", help="1 bot (vs benchmark dealers) or 2-3 bots (arena)")
    p.add_argument("--params", default="{}", help="JSON params for the first bot")
    p.add_argument("--data", default="demo/demo_data.csv")
    p.add_argument("--rules", default="demo/demo_settlement_rules.csv")
    p.add_argument("--seeds", default="1-16", help="seeds range, e.g. 1-16 or 1,2,5")
    p.add_argument("--rows", default="0,300,600,900", help="start rows, e.g. 0,300,600,900")
    p.add_argument("--rand-seeds", type=int, default=0, help="generate N random seeds")
    p.add_argument("--rand-rows", type=int, default=0, help="generate N random start rows")
    p.add_argument("--intervals", type=int, default=12, help="intervals per session")
    p.add_argument("--rfqs", type=int, default=3, help="RFQs per interval")
    p.add_argument("--opp-edges", default="0.03,0.20", help="low,high opponent edge range")
    p.add_argument("--jobs", type=int, default=0, help="parallel jobs (0 = fast single process)")
    p.add_argument("--r2", "--round2", action="store_true", help="use round 2 data and settlement rules")
    args = p.parse_args()

    if args.r2:
        args.data = "round2/data/r2_data.csv"
        args.rules = "round2/data/r2_settlement_rules.csv"
    elif "r2" in Path(args.data).name and args.rules == "demo/demo_settlement_rules.csv":
        args.rules = "round2/data/r2_settlement_rules.csv"

    # Parse bot files
    bot_paths = [Path(b).resolve() for b in args.bots]
    for b in bot_paths:
        if not b.is_file():
            raise SystemExit(f"Bot file not found: {b}")

    params = json.loads(args.params)
    bot_params = [params] + [{}] * (len(bot_paths) - 1)

    # Parse seeds and rows
    if args.rand_seeds > 0:
        seeds = sorted(random.sample(range(10, 999), min(args.rand_seeds, 500)))
    else:
        seeds = parse_ints(args.seeds, "seeds")

    if args.rand_rows > 0:
        possible = list(range(0, 961, 20))
        rows = sorted(random.sample(possible, min(args.rand_rows, len(possible))))
    else:
        rows = parse_ints(args.rows, "rows")

    opp_edges = None
    if args.opp_edges:
        try:
            parts = [float(x.strip()) for x in args.opp_edges.split(",")]
            opp_edges = (parts[0], parts[1])
        except Exception:
            opp_edges = (0.03, 0.20)

    tasks = [
        (bot_paths, bot_params, s, r, Path(args.data).resolve(), Path(args.rules).resolve(),
         args.intervals, args.rfqs, opp_edges)
        for s in seeds for r in rows
    ]

    mode_str = "Arena (" + " vs ".join(b.name for b in bot_paths) + ")" if len(bot_paths) > 1 else f"{bot_paths[0].name} vs Benchmark"
    print(f"\n>> Fast Simulator: {mode_str}")
    print(f"  {len(tasks)} sessions ({len(seeds)} seeds x {len(rows)} start rows)")
    print(f"  data={Path(args.data).name}  rfqs={args.rfqs}  intervals={args.intervals}\n", flush=True)

    t0 = time.perf_counter()

    if args.jobs > 1:
        with ProcessPoolExecutor(max_workers=args.jobs) as executor:
            results = list(executor.map(run_session, tasks))
    else:
        results = [run_session(t) for t in tasks]

    t1 = time.perf_counter()
    elapsed = t1 - t0
    rate = len(tasks) / max(elapsed, 1e-6)

    # Aggregate stats per dealer
    dealers = list(results[0][2].keys())
    per_dealer = {d: [] for d in dealers}

    for seed, row, res in results:
        # Determine winner
        best_pnl = max(res[d]["pnl"] for d in dealers)
        for d in dealers:
            entry = dict(res[d])
            entry["win"] = (res[d]["pnl"] == best_pnl)
            per_dealer[d].append(entry)

    # Print summary table
    print(f">> Finished {len(tasks)} sessions in {elapsed:.3f} s ({rate:.1f} sessions/sec, {elapsed / len(tasks) * 1000:.2f} ms/session)\n")
    print(f"{'Dealer / Bot':<24}{'Mean PnL':>11}{'+-SE':>8}{'Median':>10}{'Min':>8}{'Max':>8}{'Win%':>7}{'Cust Orders':>13}{'Notional':>12}{'Fees':>9}{'Pen':>8}")
    print("-" * 116)

    for i, d in enumerate(dealers):
        entries = per_dealer[d]
        pnls = [e["pnl"] for e in entries]
        mean_pnl = st.mean(pnls)
        sd = st.pstdev(pnls)
        se = sd / math.sqrt(len(pnls))
        median_pnl = st.median(pnls)
        win_rate = sum(e["win"] for e in entries) / len(entries) * 100
        mean_cust = st.mean(e["cust"] for e in entries)
        mean_notional = st.mean(e["notional"] for e in entries)
        mean_fees = st.mean(e["fees"] for e in entries)
        mean_pen = st.mean(e["penalties"] for e in entries)

        label = bot_paths[i].name if i < len(bot_paths) else f"Rival ({d})"
        print(f"{label:<24}{mean_pnl:>+11.3f}{se:>8.3f}{median_pnl:>+10.2f}{min(pnls):>+8.1f}{max(pnls):>+8.1f}{win_rate:>6.1f}%{mean_cust:>13.1f}{mean_notional:>12.0f}{mean_fees:>9.2f}{mean_pen:>8.2f}")

    print("-" * 116 + "\n")


if __name__ == "__main__":
    main()
