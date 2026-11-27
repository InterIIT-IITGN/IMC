"""FastReplayPrices gives exactly the kit's prices: two kit Engines (kit ReplayPrices vs FastReplayPrices) get the same random
sequence of exchange trade batches from several dealers, quotes, ticks, interval advances (with events, customer matching,
penalties) and must agree on every price, fill and account after every step.

    python -m pytest round8/backtest/test_fast_prices.py -q
"""
import json
import os
import random
import tempfile
from pathlib import Path

from rfq.engine import Engine
from rfq.models import ReplayPrices
from rfq.store import Store
from round8.backtest.fast_prices import FastReplayPrices
from round8.backtest.gen_session import write_session
from round8.backtest.hidden_live import settings


def build(d, fast):
    os.environ.update({"BT_ROUND": "r8", "BT_MODE": "live", "BT_DATA_DIR": str(d), "BT_HIDDEN": json.dumps({"EVENT_RULES": [
        {"products": "independent", "count": 6, "earliest": 2, "latest": 12, "window": 3, "min_mean_pct": 0.5, "max_mean_pct": 3.0}]}),
        "RFQ_DEMO_INTERVALS": "12", "RFQ_DEMO_SEED": "5", "BT_PRICE_MODEL": "fast" if fast else "kit"})
    os.environ.pop("BT_DEALERS", None)
    from round8.backtest.live_exchange import build as b
    config = b()
    config.dealers = {f"d{i}": f"t{i}" for i in range(4)}
    assert type(config.price_model) is (FastReplayPrices if fast else ReplayPrices)
    return Engine(config, Store(":memory:"))


def test_fast_prices_match_the_kit_exactly():
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        write_session(d, 11, 12, settings())
        engines = [build(d, False), build(d, True)]
        for e in engines:
            for i in range(4):
                e.register(f"d{i}")
        rng = random.Random(3)
        products = list(engines[0].products)
        n_trades = 0
        for step in range(130):
            kind = rng.random()
            outs = []
            if kind < 0.75:
                name = f"d{rng.randrange(4)}"
                batch = [{"product_id": rng.choice(products), "side": rng.choice(["BUY", "SELL"]), "quantity": float(rng.choice([1, 3, 10, 40]))}
                         for _ in range(rng.randrange(1, 25))]
                for e in engines:
                    msg = {"type": "trades", "trades": batch, "action_id": f"a{step}", "price_version": e.price_version}
                    outs.append(e.action(name, msg))
                n_trades += len(batch)
            elif kind < 0.85:
                name = f"d{rng.randrange(4)}"
                orders = list(engines[0].orders)
                if orders:
                    oid = rng.choice(orders)
                    px = round(engines[0].prices[engines[0].orders[oid].product_id] * rng.uniform(0.99, 1.01), 2)
                    for e in engines:
                        outs.append(e.action(name, {"type": "quotes", "quotes": {oid: px}, "interval_id": e.interval_id, "action_id": f"q{step}"}))
            elif kind < 0.97:
                outs = [e.tick() for e in engines]
            else:
                outs = [e.advance(final=e.interval_id >= 11) for e in engines]
            strip = lambda evs: [(t, {k: v for k, v in ev.items() if k not in ("session_id", "time", "action_id")}) for t, ev in evs]
            assert strip(outs[0]) == strip(outs[1]), f"step {step}: events differ"
            assert engines[0].prices == engines[1].prices, f"step {step}: prices differ"
            assert engines[0].price_state == engines[1].price_state, f"step {step}: states differ"
        assert n_trades > 500
        assert [e.portfolio(f"d{i}") for i in range(4) for e in engines[:1]] == [e.portfolio(f"d{i}") for i in range(4) for e in engines[1:]]
