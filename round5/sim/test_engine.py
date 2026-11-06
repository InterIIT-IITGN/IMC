"""Cross-check the fast engine against the organisers' engine (rfq/engine.py) on the same R5 history window, RFQs,
bot and rand draws. Hidden customer limits are off in both (their draws come from different RNGs) and there are no
rivals, so the bot wins every RFQ it quotes. Also checks the rule resolution and settlement against the organisers'
settle_with, and that a bot that does nothing scores 0.

    python round5/sim/test_engine.py [--intervals 6] [--start 200]
"""
import argparse
import importlib.util
import sys
import uuid
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from rfq.engine import Engine  # noqa: E402
from rfq.models import HostConfig, Product, ReplayCustomers, ReplayPrices, settle_with  # noqa: E402
from round5.sim import engine as E, market as M  # noqa: E402
from round5.sim.kit import load_history, load_kit  # noqa: E402


class MemoryStore:
    session_id = "test"

    def commit(self, events, accounts=None, action=None):
        return events

    def lookup(self, name, action_id):
        return None


def bot(params=None, path=ROOT / "round5/strategies/kalp_r5_v1.py"):
    s = importlib.util.spec_from_file_location("b%d" % np.random.randint(1e9), path)
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m.Dealer(**(params or {}))


class Null:
    pass


def reference(K, start, n_int, params, seed=5):
    specs = K.specs
    prices = ReplayPrices.from_csv(str(ROOT / "r5/r5_data.csv"), str(ROOT / "r5/r5_settlement_rules.csv"), start_row=start)
    products = [Product(p, prices.rows[0][p], **specs[p]) for p in prices.rows[0]]
    cust = ReplayCustomers.from_csv(str(ROOT / "r5/r5_rfqs.csv"), start_interval=start // 10, limit_offset=None)
    cfg = HostConfig(products=products, price_model=prices, customer_model=cust, interval_seconds=5.0,
                     price_ticks_per_interval=10, final_hedge_seconds=2.0, seed=seed)
    eng = Engine(cfg, MemoryStore()); eng.register("me")
    d = bot(params)
    prods = {p.product_id: {"product_id": p.product_id, "tick_size": p.tick_size, "lot_size": p.lot_size, "multiplier": 1.0,
                            "tradable_against_exchange": True, "max_long": p.max_long, "max_short": p.max_short,
                            "interval_max_long": p.interval_max_long, "interval_max_short": p.interval_max_short,
                            "breach_penalty_per_unit": p.breach_penalty_per_unit, "fee_per_unit": p.fee_per_unit,
                            "fee_rate": 0.0, "initial_price": p.initial_price} for p in products}

    def mk():
        return {**eng.market(), "products": prods}

    def do(quotes=None, trades=None):
        if quotes:
            eng.action("me", {"type": "quotes", "quotes": quotes, "interval_id": eng.interval_id,
                              "action_id": uuid.uuid4().hex})
        if trades:
            items = [{"product_id": t[0], "side": t[1], "quantity": float(t[2])} for t in trades]
            for i in range(0, len(items), 200):
                eng.action("me", {"type": "trades", "trades": items[i:i + 200], "price_version": eng.price_version,
                                  "action_id": uuid.uuid4().hex})

    m = mk(); pf = eng.portfolio("me")
    do(quotes=d.quote(m["active_orders"], m, pf) if m["active_orders"] else None)
    do(trades=d.hedge(m, eng.portfolio("me")))
    for k in range(1, n_int + 1):
        for j in range(1, 10):
            eng.tick(); m = mk()
            if m["active_orders"]:
                do(quotes=d.quote(m["active_orders"], m, eng.portfolio("me")))
            do(trades=d.hedge(m, eng.portfolio("me")))
        events = eng.advance(final=(k == n_int))
        m = mk()
        if m["active_orders"]:
            do(quotes=d.quote(m["active_orders"], m, eng.portfolio("me")))
        for name, ev in events:
            if isinstance(ev, dict) and ev.get("type") == "customer_results":
                for item in ev["results"]:
                    d.on_customer_result({"type": "customer_result", **item, "traded": item["winner"] == "me"})
        do(trades=d.hedge(m, eng.portfolio("me")))
    for j in range(1, 4):
        eng.tick(); m = mk()
        do(trades=d.hedge(m, eng.portfolio("me")))
    eng.finish()
    pf = eng.portfolio("me")
    return pf, prices.draws, eng.prices


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--intervals", type=int, default=6)
    ap.add_argument("--start", type=int, default=200)
    a = ap.parse_args()
    K = load_kit("r5"); X, q = load_history("r5")
    ok = True
    # 1. resolution + settlement vs the organisers' settle_with
    rp = ReplayPrices.from_csv(str(ROOT / "r5/r5_data.csv"), str(ROOT / "r5/r5_settlement_rules.csv"))
    rng = np.random.default_rng(0)
    draws = K.draw(rng)
    owners = [K.ids[i] for i in K.order if "rand" in K.rules_text[K.ids[i]]]
    dd = dict(zip(owners, draws))
    row = dict(zip(K.ids, X[1234]))
    ref = settle_with(rp.settlements, row, dd)
    mine = K.settle(X[1234], draws)
    err = max(abs(ref[p] - mine[i]) / max(1.0, abs(ref[p])) for i, p in enumerate(K.ids))
    print("settlement vs organisers' settle_with: max rel err %.2e" % err); ok &= err < 1e-9
    # 2. a bot that does nothing
    class Idle:
        def quote(self, o, m, p): return {}
        def hedge(self, m, p): return []
    r = E.run_session(K, M.replay_prices(K, X, a.start, a.intervals * 10 + 4), M.history_rfqs(q, a.start // 10, a.intervals),
                      [("idle", Idle())], n_int=a.intervals, seed=1, limit_lo=1e9, limit_hi=1e9)
    print("idle bot pnl", r["dealers"]["idle"]["pnl"]); ok &= abs(r["dealers"]["idle"]["pnl"]) < 1e-9
    # 3. full session vs the organisers' engine
    params = {"a": 1, "b": 0.5, "c_o": 30, "beta_bps": 30, "budget_frac": 1.0, "budget_seed": 1e9, "learn": False}
    pf, odraws, oprices = reference(K, a.start, a.intervals, params)
    dv = np.array([odraws[p] for p in owners])
    r = E.run_session(K, M.replay_prices(K, X, a.start, a.intervals * 10 + 4), M.history_rfqs(q, a.start // 10, a.intervals),
                      [("me", bot(params))], n_int=a.intervals, seed=1, limit_lo=1e9, limit_hi=1e9, draws=dv,
                      quote_every="tick")
    d = r["dealers"]["me"]
    print("organisers: pnl %.4f cash %.4f cust %d ex %d fees %.4f pen %.4f" % (
        pf["pnl"], pf["cash"], pf["customer_trades"], pf["exchange_trades"], pf["fees_paid"], pf["penalties_paid"]))
    print("fast sim:   pnl %.4f cust %d ex %d fees %.4f pen %.4f" % (d["pnl"], d["cust_trades"], d["ex_trades"], d["fees"],
                                                                     d["penalties"]))
    pos_ref = np.array([pf["positions"][p] for p in K.ids])
    print("max |position diff|", np.abs(pos_ref - d["final_pos"]).max())
    ok &= abs(pf["pnl"] - d["pnl"]) < 1e-6 * max(1, abs(pf["pnl"])) and np.abs(pos_ref - d["final_pos"]).max() == 0
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
