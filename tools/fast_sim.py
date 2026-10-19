import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rfq.models import HostConfig, Product, RandomCustomers, ReplayPrices
from rfq.engine import Engine
from strategies.hem_round1_v3 import Dealer

class DummyStore:
    def __init__(self):
        self.session_id = 'test'
    def commit(self, events, accounts=None, action=None):
        return events
    def lookup(self, name, action_id):
        return None

def run_one():
    prices = ReplayPrices.from_csv('demo/demo_data.csv', 'demo/demo_settlement_rules.csv', start_row=0)
    first = prices.rows[0]
    products = [Product('A', first['A'], tick_size=0.01, lot_size=1, max_long=50, max_short=50, breach_penalty_per_unit=1.0, fee_per_unit=0.01),
                Product('B', first['B'], tick_size=0.01, lot_size=1, max_long=25, max_short=25, breach_penalty_per_unit=2.0, fee_per_unit=0.02)]
    config = HostConfig(products=products, price_model=prices, customer_model=RandomCustomers(orders_per_interval=3, quantities=(2, 4, 10), limit_offset=(0.03, 0.30)), interval_seconds=5.0, price_ticks_per_interval=10, final_hedge_seconds=2.0, seed=42)

    engine = Engine(config, DummyStore())
    engine.register('dealer_1')
    bot = Dealer()

    for interval in range(1, 13):
        mkt = engine.market()
        mkt['products'] = {p.product_id: p.__dict__ for p in products}
        quotes = bot.quote(mkt['active_orders'], mkt, engine.portfolio('dealer_1'))
        if quotes:
            for oid, q in quotes.items():
                if q is not None:
                    engine.set_quote('dealer_1', oid, q)
        for tick in range(10):
            mkt = engine.market()
            mkt['products'] = {p.product_id: p.__dict__ for p in products}
            trades = bot.hedge(mkt, engine.portfolio('dealer_1'))
            if trades:
                for item in trades:
                    engine.trade('dealer_1', {'product_id': item[0], 'side': item[1], 'quantity': item[2]}, 'act')
            if tick < 9:
                engine.tick()
        engine.advance(final=(interval == 12))

    for tick in range(3):
        mkt = engine.market()
        mkt['products'] = {p.product_id: p.__dict__ for p in products}
        trades = bot.hedge(mkt, engine.portfolio('dealer_1'))
        if trades:
            for item in trades:
                engine.trade('dealer_1', {'product_id': item[0], 'side': item[1], 'quantity': item[2]}, 'act')
        if tick < 2:
            engine.tick()

    engine.finish()
    return engine.portfolio('dealer_1')

t0 = time.perf_counter()
N = 50
for _ in range(N):
    res = run_one()
t1 = time.perf_counter()
print(f"Ran {N} full sessions in {t1 - t0:.3f} s! ({(t1 - t0) / N * 1000:.2f} ms per session)")
print(f"PnL: {res['pnl']:.4f}, Cust Trades: {res['customer_trades']}, Exch Trades: {res['exchange_trades']}")
