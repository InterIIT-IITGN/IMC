"""Contract, scoring, state and limit tests; fabricated inputs only."""
import math
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round3.analysis.harsh_r3_research import score
from round3.strategies.harsh_r3_v1 import Dealer


def market(closing=False):
    return dict(prices=dict(A=100.0, B=50.0, C=150.0), price_version=1,
                interval_id=1, closing=closing,
                products={k: dict(interval_max_long=l, interval_max_short=l,
                                  max_long=l / 2, max_short=l / 2,
                                  lot_size=1, tick_size=.01)
                          for k, l in (("A", 100), ("B", 100), ("C", 50))})


class ContractTests(unittest.TestCase):
    def test_scoring_full_points_and_eligibility(self):
        s = score(dict(a=(1.0, 2.0, 3), b=(0.0, 100.0, 100), c=(-1.0, 0, 0)))
        self.assertEqual(s["a"]["total"], 2000.0)
        self.assertEqual(s["b"]["total"], 0.0)
        self.assertEqual(s["c"]["total"], 0.0)
        self.assertEqual(score(dict(a=(.001, 1, 1)))["a"]["total"], 2000.0)

    def test_ties_average_occupied_places(self):
        s = score(dict(a=(5, 20, 2), b=(5, 20, 2), c=(1, 1, 1)))
        self.assertAlmostEqual(s["a"]["total"], 2000 * (1 + (2 / 3) ** 2) / 2)
        self.assertEqual(s["c"]["rank_pnl"], 3)
        self.assertAlmostEqual(s["c"]["total"], 2000 / 9)

    def test_exchange_only_has_no_flow_points(self):
        s = score(dict(a=(5, 0, 0), b=(1, 1, 1)))
        self.assertEqual(s["a"]["total"], 1000)

    def test_repeated_prices_and_orders_do_not_double_count(self):
        b, m = Dealer(), market()
        order = dict(order_id="x", customer_id="H3VN", product_id="C", side="BUY", quantity=2)
        pf = dict(positions={}, pnl=0.0)
        b.quote([order], m, pf)
        f, mom = dict(b.flow), dict(b.m)
        for _ in range(10):
            b.quote([order], m, pf)
            b.hedge(m, pf)
        self.assertEqual(f, b.flow)
        self.assertEqual(mom, b.m)

    def test_three_product_capacity_and_end_limits(self):
        b = Dealer()
        b.m = {"A": .001, "B": .001}
        m, pf = market(), dict(positions={})
        target = {k: q * (1 if side == "BUY" else -1) for k, side, q in b.hedge(m, pf)}
        self.assertEqual(target, dict(C=50.0, A=100.0, B=100.0))
        end = b.hedge(market(True), dict(positions=target))
        for k, side, q in end:
            target[k] += q * (1 if side == "BUY" else -1)
        for k, v in target.items():
            self.assertLessEqual(abs(v), 25 if k == "C" else 50)

    def test_asymmetric_nonunit_lots(self):
        rng = random.Random(2026)
        for _ in range(100):
            b, m = Dealer(), market(bool(rng.randrange(2)))
            b.m = {k: rng.uniform(-.002, .002) for k in "AB"}
            for p in m["products"].values():
                p.update(interval_max_long=74, interval_max_short=62, max_long=36, max_short=28, lot_size=2)
            pos = dict.fromkeys("ABC", 0.0)
            for k, side, q in b.hedge(m, dict(positions=pos)):
                self.assertEqual(q % 2, 0)
                pos[k] += q * (1 if side == "BUY" else -1)
            prefix = "" if m["closing"] else "interval_"
            for k, v in pos.items():
                self.assertLessEqual(v, m["products"][k][prefix + "max_long"])
                self.assertGreaterEqual(v, -m["products"][k][prefix + "max_short"])

    def test_skipped_c_rebalance_uses_actual_position(self):
        b, m = Dealer(book=0.0, c_book=0.0, band=4.0), market()
        m["prices"]["C"] = 150.2
        # The requested C adjustment -16 -> -20 is below its 8-unit band.
        # A/B must stay +16, rather than hedge a C trade that was not sent.
        pos = dict(A=16.0, B=16.0, C=-16.0)
        self.assertEqual(b.hedge(m, dict(positions=pos)), [])

    def test_results_use_last_quoted_price_and_expire_cache(self):
        b, m = Dealer(), market()
        order = dict(order_id="x", customer_id="new", product_id="A", side="BUY", quantity=10)
        b.quote([order], m, {})
        b.on_customer_result(dict(order_id="x", winner="rival", price=99.95, quantity=10, traded=False))
        self.assertEqual(b.orders_by["rival"], 1)
        self.assertAlmostEqual(b.giveaway_by["rival"], .5)
        self.assertFalse(b.fair_at)

    def test_outputs_are_finite_and_legal(self):
        b, m = Dealer(), market()
        orders = [dict(order_id=f"{k}{s}{q}", customer_id="unknown", product_id=k, side=s, quantity=q)
                  for k in "ABC" for s in ("BUY", "SELL") for q in (2, 4, 10)]
        prices = b.quote(orders, m, dict(positions={}, pnl=0))
        self.assertEqual(len(prices), 18)
        self.assertTrue(all(math.isfinite(p) and p > 0 and abs(p * 100 - round(p * 100)) < 1e-7 for p in prices.values()))
        self.assertEqual(b.quote([], {}, {}), {})
        self.assertEqual(b.hedge({}, {}), [])


if __name__ == "__main__":
    unittest.main()
