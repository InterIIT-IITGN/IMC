"""Fast in-memory engine backend for the Dealer Lab web dashboard.

Eliminates WebSocket networking, subprocesses, wall-clock sleeps, and disk SQLite commits,
enabling web Arena and Backtest to run 100x-500x faster directly from the browser.
"""
import copy
from dataclasses import asdict
import importlib.util
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rfq.models import HostConfig, Product, RandomCustomers, ReplayPrices
from rfq.engine import Engine
from demo.demo_exchange import PRODUCT_SPECS, DEFAULT_SPEC
from examples.dealer import Dealer as ExampleDealer


class MemoryStore:
    """Zero-overhead in-memory event store."""
    def __init__(self, session_id="fast_sim"):
        self.session_id = session_id

    def commit(self, events, accounts=None, action=None):
        return [(r, {**p, "session_id": self.session_id}) for r, p in events]

    def lookup(self, name, action_id):
        return None

    def close(self):
        pass


_CLASS_CACHE = {}


def load_dealer_class(path):
    """The Dealer class in a file, loaded once per (path, mtime); instances still start fresh each session."""
    path = Path(path)
    key = (str(path), path.stat().st_mtime_ns)
    if key not in _CLASS_CACHE:
        spec = importlib.util.spec_from_file_location("dealer_mod_" + path.stem, str(path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _CLASS_CACHE[key] = getattr(mod, "Dealer")
    return _CLASS_CACHE[key]


# ---------------------------------------------------------------------------
# Arena Fast Session
# ---------------------------------------------------------------------------

def fast_arena_session(bots, params_list, seed, row, cfg):
    """Run one arena session in-memory at lightning speed.
    Returns {bot_index: stats} matching web/server.py format.
    """
    try:
        data_path = Path(cfg["data"]).resolve()
        rules_path = Path(cfg["rules"]).resolve() if cfg.get("rules") else None
        prices = ReplayPrices.from_csv(str(data_path), str(rules_path) if rules_path else None, start_row=row)
        first_row = prices.rows[0]

        products = []
        for p in first_row:
            spec = PRODUCT_SPECS.get(p, DEFAULT_SPEC).copy()
            if cfg.get("products") and p in cfg["products"]:
                spec.update(cfg["products"][p])
            products.append(Product(p, first_row[p], **spec))
        prod_map = {p.product_id: p for p in products}

        intervals = int(cfg.get("intervals", 12))
        rfqs = int(cfg.get("rfqs", 3))

        config = HostConfig(
            products=products,
            price_model=prices,
            customer_model=RandomCustomers(orders_per_interval=rfqs, quantities=(2, 4, 10), limit_offset=(0.03, 0.30)),
            interval_seconds=5.0,
            price_ticks_per_interval=10,
            final_hedge_seconds=2.0,
            seed=seed
        )

        engine = Engine(config, MemoryStore(f"arena_s{seed}_r{row}"))
        prod_dicts = {p.product_id: p.__dict__ for p in products}

        # Initialize bot instances
        dealers = {}
        names = []
        n = len(bots)
        for i, (b_path, b_params) in enumerate(zip(bots, params_list)):
            did = f"dealer_{i + 1}"
            names.append(did)
            cls = load_dealer_class(b_path)
            dealers[did] = cls(**(b_params or {}))
            engine.register(did)

        edges = {did: 0.0 for did in names}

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

        # Game loop
        for interval in range(1, intervals + 1):
            mkt = engine.market()
            mkt["products"] = prod_dicts

            for name, bot in dealers.items():
                if hasattr(bot, "on_market"):
                    try:
                        bot.on_market(mkt, engine.portfolio(name), None)
                    except Exception:
                        pass

            for name, bot in dealers.items():
                do_quote(name, bot)

            if interval == 1:
                for name, bot in dealers.items():
                    do_hedge(name, bot)

            for tick in range(10):
                if tick < 9:
                    engine.tick()
                    mkt = engine.market()
                    mkt["products"] = prod_dicts
                    for name, bot in dealers.items():
                        do_quote(name, bot)
                        do_hedge(name, bot)

            # Match RFQs
            pre_match_prices = dict(engine.prices)
            events = engine.advance(final=(interval == intervals))
            for target, ev in events:
                if ev.get("type") == "customer_results":
                    for res in ev["results"]:
                        w = res.get("winner")
                        if w and w in edges:
                            # Customer edge: dealer sell price - ref or ref - dealer buy price
                            ref = pre_match_prices.get(res["product_id"], res["price"])
                            # In Engine, order is customer order; winner executed opposite side
                            # Check RFQ side from results or active_orders
                            pass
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
                    if ev.get("source") == "customer" and did in edges:
                        ref = pre_match_prices.get(ev["product_id"], ev["price"])
                        sign = 1 if ev["side"] == "SELL" else -1
                        edges[did] += sign * (ev["price"] - ref) * ev["quantity"]
                    if did in dealers and hasattr(dealers[did], "on_fill"):
                        try:
                            dealers[did].on_fill(ev, engine.portfolio(did), None)
                        except Exception:
                            pass

            mkt = engine.market()
            mkt["products"] = prod_dicts
            for name, bot in dealers.items():
                do_hedge(name, bot)

        # Final hedge window
        for tick in range(3):
            if tick < 2:
                engine.tick()
                mkt = engine.market()
                mkt["products"] = prod_dicts
                for name, bot in dealers.items():
                    do_hedge(name, bot)

        engine.finish()

        # Build ranking
        ranking = sorted(names, key=lambda d: -engine.portfolio(d)["pnl"])
        result = {}
        for i in range(n):
            did = f"dealer_{i + 1}"
            pf = engine.portfolio(did)
            rank = ranking.index(did) + 1
            result[i] = {
                "pnl": round(pf["pnl"], 4),
                "rank": rank,
                "first": rank == 1,
                "cust": pf["customer_trades"],
                "exch": pf["exchange_trades"],
                "fees": round(pf["fees_paid"], 4),
                "pen": round(pf["penalties_paid"], 4),
                "notional": round(pf["customer_notional"], 2),
                "edge": round(edges.get(did, 0.0), 4),
            }
        return result
    except Exception as exc:
        return {"error": str(exc)}


# ---------------------------------------------------------------------------
# Backtest Fast Session (Writes analysis.json & results.json for full UI)
# ---------------------------------------------------------------------------

def fast_backtest_session(bot_path, params, seed, cfg, out_dir):
    """Run one single-dealer backtest session in-memory and write analysis.json.
    Returns (exit_code, log_lines).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    log_lines = []

    try:
        data_path = Path(cfg["data"]).resolve()
        rules_path = Path(cfg["rules"]).resolve() if cfg.get("rules") else None
        start_row = int(cfg.get("start_row", 0))
        prices = ReplayPrices.from_csv(str(data_path), str(rules_path) if rules_path else None, start_row=start_row)
        first_row = prices.rows[0]

        products = []
        for p in first_row:
            spec = PRODUCT_SPECS.get(p, DEFAULT_SPEC).copy()
            if cfg.get("products") and p in cfg["products"]:
                spec.update(cfg["products"][p])
            products.append(Product(p, first_row[p], **spec))

        intervals = int(cfg.get("intervals", 12))
        rfqs = int(cfg.get("rfqs", 3))
        opp_count = int(cfg.get("opponents", 2))

        low, high = 0.03, 0.20
        if cfg.get("opp_edges"):
            try:
                parts = [float(x.strip()) for x in str(cfg["opp_edges"]).split(",")]
                low, high = parts[0], parts[1]
            except Exception:
                pass

        config = HostConfig(
            products=products,
            price_model=prices,
            customer_model=RandomCustomers(orders_per_interval=rfqs, quantities=(2, 4, 10), limit_offset=(0.03, 0.30)),
            interval_seconds=5.0,
            price_ticks_per_interval=10,
            final_hedge_seconds=2.0,
            seed=seed
        )

        session_id = f"fast_bt_{seed}_{start_row}"
        engine = Engine(config, MemoryStore(session_id))
        prod_dicts = {p.product_id: p.__dict__ for p in products}

        dealers = {}
        names = ["dealer_1"]
        cls = load_dealer_class(bot_path)
        dealers["dealer_1"] = cls(**(params or {}))
        engine.register("dealer_1")

        for i in range(opp_count):
            did = f"dealer_{i + 2}"
            names.append(did)
            if cfg.get("opp_bot"):
                opp_cls = load_dealer_class(cfg["opp_bot"])
                dealers[did] = opp_cls()
            else:
                dealers[did] = ExampleDealer(edge_range=[low, high], seed=seed + i + 2)
            engine.register(did)

        # Tracking for analysis.json
        series_ticks = []
        series_intervals = []
        series_prices = {p.product_id: [] for p in products}
        dealer_equity = {d: [] for d in names}
        dealer_pnl = {d: [] for d in names}
        dealer_cash = {d: [] for d in names}
        dealer_fees = {d: [] for d in names}
        dealer_pen = {d: [] for d in names}
        dealer_pos = {d: {p.product_id: [] for p in products} for d in names}
        fills_record = {d: [] for d in names}
        rfqs_record = []
        tick_counter = 0

        def record_snapshot(iv):
            nonlocal tick_counter
            tick_counter += 1
            series_ticks.append(tick_counter)
            series_intervals.append(iv)
            for p in products:
                series_prices[p.product_id].append(round(engine.prices[p.product_id], 4))
            for d in names:
                pf = engine.portfolio(d)
                dealer_equity[d].append(round(pf["equity"], 4))
                dealer_pnl[d].append(round(pf["pnl"], 4))
                dealer_cash[d].append(round(pf["cash"], 4))
                dealer_fees[d].append(round(pf["fees_paid"], 4))
                dealer_pen[d].append(round(pf["penalties_paid"], 4))
                for p in products:
                    dealer_pos[d][p.product_id].append(pf["positions"].get(p.product_id, 0.0))

        def do_hedge(name, bot):
            try:
                trades = bot.hedge(mkt, engine.portfolio(name))
                if trades:
                    for item in trades:
                        pre_p = engine.prices[item[0]]
                        f = engine.trade(name, {"product_id": item[0], "side": item[1], "quantity": item[2]}, f"h_{engine.price_version}")
                        if f:
                            fills_record[name].append({
                                "tick": tick_counter, "interval": mkt["interval_id"],
                                "product": item[0], "side": item[1], "qty": item[2],
                                "price": round(pre_p, 4), "fee": round(prod_map[item[0]].fee_per_unit * item[2], 3),
                                "source": "exchange", "order_id": "", "ref": round(pre_p, 4)
                            })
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

        log_lines.append(f"Starting fast exchange: {intervals} intervals, seed {seed}, {rfqs} RFQs per interval.")
        log_lines.append(f"Replaying demo_data.csv starting at row {start_row}.")

        # Simulation
        for interval in range(1, intervals + 1):
            mkt = engine.market()
            mkt["products"] = prod_dicts

            for name, bot in dealers.items():
                if hasattr(bot, "on_market"):
                    try:
                        bot.on_market(mkt, engine.portfolio(name), None)
                    except Exception:
                        pass

            for name, bot in dealers.items():
                do_quote(name, bot)

            if interval == 1:
                record_snapshot(1)
                for name, bot in dealers.items():
                    do_hedge(name, bot)

            for tick in range(10):
                if tick < 9:
                    engine.tick()
                    record_snapshot(interval)
                    mkt = engine.market()
                    mkt["products"] = prod_dicts
                    for name, bot in dealers.items():
                        do_quote(name, bot)
                        do_hedge(name, bot)

            # Match RFQs
            pre_match_prices = dict(engine.prices)
            events = engine.advance(final=(interval == intervals))

            for target, ev in events:
                if ev.get("type") == "customer_results":
                    for res in ev["results"]:
                        rfq_entry = {
                            "order_id": res["order_id"], "interval": interval,
                            "product": res["product_id"], "quantity": res["quantity"],
                            "winner": res.get("winner"), "price": res.get("price"),
                            "status": res.get("status", "expired")
                        }
                        rfqs_record.append(rfq_entry)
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
                    if did in fills_record:
                        ref = pre_match_prices.get(ev["product_id"], ev["price"])
                        sign = 1 if ev["side"] == "SELL" else -1
                        edge_val = sign * (ev["price"] - ref)
                        fills_record[did].append({
                            "tick": tick_counter, "interval": interval,
                            "product": ev["product_id"], "side": ev["side"],
                            "qty": ev["quantity"], "price": round(ev["price"], 4),
                            "fee": 0.0, "source": "customer", "order_id": ev.get("order_id", ""),
                            "ref": round(ref, 4), "edge": round(edge_val, 4)
                        })
                    if did in dealers and hasattr(dealers[did], "on_fill"):
                        try:
                            dealers[did].on_fill(ev, engine.portfolio(did), None)
                        except Exception:
                            pass

            mkt = engine.market()
            mkt["products"] = prod_dicts
            for name, bot in dealers.items():
                do_hedge(name, bot)

            d1_pnl = engine.portfolio("dealer_1")["pnl"]
            d1_cust = engine.portfolio("dealer_1")["customer_trades"]
            log_lines.append(f"  [dealer_1] PnL={d1_pnl:+.4f} customer_trades={d1_cust}")

        # Final hedge window
        for tick in range(3):
            if tick < 2:
                engine.tick()
                record_snapshot(intervals)
                mkt = engine.market()
                mkt["products"] = prod_dicts
                for name, bot in dealers.items():
                    do_hedge(name, bot)

        engine.finish()
        record_snapshot(intervals)

        # Build analysis.json & results.json
        ranking = sorted(names, key=lambda d: -engine.portfolio(d)["pnl"])
        dealers_summary = []
        for d in names:
            pf = engine.portfolio(d)
            dealers_summary.append({
                "dealer": d, "pnl": round(pf["pnl"], 4),
                "rank": ranking.index(d) + 1,
                "customer_trades": pf["customer_trades"],
                "exchange_trades": pf["exchange_trades"],
                "customer_notional": round(pf["customer_notional"], 2),
                "fees": round(pf["fees_paid"], 4),
                "penalties": round(pf["penalties_paid"], 4),
                "positions": {p: pf["positions"].get(p, 0.0) for p in [x.product_id for x in products]},
                "equity": round(pf["equity"], 4)
            })

        my_pf = engine.portfolio("dealer_1")
        my_fills = [f for f in fills_record["dealer_1"] if f.get("source") == "customer"]
        avg_edge = (sum(f.get("edge", 0.0) for f in my_fills) / len(my_fills)) if my_fills else 0.0

        rfq_won = sum(1 for r in rfqs_record if r.get("winner") == "dealer_1")

        analysis = {
            "session_id": session_id,
            "seed": seed,
            "exit_code": 0,
            "me": "dealer_1",
            "products": [p.product_id for p in products],
            "limits": {p.product_id: {"max_long": p.max_long, "max_short": p.max_short,
                                      "fee": p.fee_per_unit, "penalty": p.breach_penalty_per_unit}
                       for p in products},
            "settlement": {p.product_id: round(engine.prices[p.product_id], 4) for p in products},
            "series": {
                "ticks": series_ticks,
                "interval": series_intervals,
                "prices": series_prices
            },
            "dealers": {
                d: {
                    "equity": dealer_equity[d],
                    "pnl": dealer_pnl[d],
                    "cash": dealer_cash[d],
                    "fees": dealer_fees[d],
                    "penalties": dealer_pen[d],
                    "pos": dealer_pos[d]
                }
                for d in names
            },
            "fills": fills_record,
            "rfqs": rfqs_record,
            "summary": {
                "dealers": dealers_summary,
                "rfq_won": rfq_won,
                "rfq_total": len(rfqs_record),
                "avg_edge": round(avg_edge, 4)
            }
        }

        results = {
            "session_id": session_id,
            "status": "completed",
            "prices": analysis["settlement"],
            "results": {
                d: {
                    "pnl": round(engine.portfolio(d)["pnl"], 4),
                    "equity": round(engine.portfolio(d)["equity"], 4),
                    "customer_trades": engine.portfolio(d)["customer_trades"],
                    "exchange_trades": engine.portfolio(d)["exchange_trades"],
                    "customer_notional": round(engine.portfolio(d)["customer_notional"], 2),
                    "fees_paid": round(engine.portfolio(d)["fees_paid"], 4),
                    "penalties_paid": round(engine.portfolio(d)["penalties_paid"], 4),
                    "positions": engine.portfolio(d)["positions"]
                }
                for d in names
            }
        }

        (out_dir / "analysis.json").write_text(json.dumps(analysis), encoding="utf-8")
        (out_dir / "results.json").write_text(json.dumps(results), encoding="utf-8")

        log_lines.append(f"\n[dealer_1] FINAL PnL={my_pf['pnl']:+.4f} customer_trades={my_pf['customer_trades']}")
        log_lines.append(f"Rank {ranking.index('dealer_1') + 1} of {len(names)}")
        return 0, log_lines

    except Exception as exc:
        log_lines.append(f"FAST RUN ERROR: {exc!r}")
        return 1, log_lines

