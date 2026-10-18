"""Checks that the simulator does what its documentation says (python -m unittest tests.test_sim -v)."""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

from rfq.models import HostConfig, Product               # noqa: E402
from rfq.store import Store                              # noqa: E402
from sim import presets                                  # noqa: E402
from sim.customers import CustomerConfig, SimCustomers   # noqa: E402
from sim.market import ImpactEngine, SimPrices           # noqa: E402
from sim.runner import run_session                       # noqa: E402
from sim.world import World, ScenarioConfig              # noqa: E402


def ar1(x):
    x = x - x.mean()
    return float(x[:-1] @ x[1:] / (x[:-1] @ x[:-1]))


class TestWorld(unittest.TestCase):
    def test_determinism_and_paths(self):
        sc, _, _ = presets.get("moderate", 3)
        a, b = World(sc).path(300, 5)["prices"], World(sc).path(300, 5)["prices"]
        c = World(sc).path(300, 6)["prices"]
        self.assertTrue(np.array_equal(a, b))
        self.assertFalse(np.array_equal(a, c))

    def test_positive_prices_and_exact_settlement(self):
        for name in presets.PRESETS:
            sc, _, _ = presets.get(name, 2)
            w = World(sc)
            P = w.path(400, 1)["prices"]
            self.assertGreater(P.min(), 0, name)
            last = {pid: P[-1, w.index[pid]] for pid in w.ids}
            st = w.settle(last)
            for p in w.products:
                self.assertGreater(st[p.pid], 0)
                if p.rule:
                    v = p.rule.get("CONSTANT", 0.0) + sum(x * st[r] for r, x in p.rule.items() if r != "CONSTANT")
                    self.assertAlmostEqual(st[p.pid], v, places=6)

    def test_demo_preset_matches_kit_demo_statistics(self):
        sc, _, _ = presets.get("demo", 1)
        w = World(sc)
        P = w.path(5000, 3)["prices"]
        move = np.diff(np.log(P[:, 0])).std()
        gap = P[:, 1] - 2 * P[:, 0]
        self.assertAlmostEqual(move, 0.0032, delta=0.0002)    # real demo 0.0031-0.0033 per update
        self.assertAlmostEqual(gap.std(), 0.10, delta=0.02)    # real 0.103-0.105
        self.assertAlmostEqual(ar1(gap), 0.94, delta=0.02)     # real 0.936-0.941

    def test_cointegration_and_leadlag_are_recoverable(self):
        sc = ScenarioConfig(seed=4, n_free=3, n_coint=1, n_leadlag=1, n_multiple=0, lag_updates=(2, 2),
                            lag_rho=(0.7, 0.7), coint_slope=(1.5, 1.5))
        w = World(sc)
        P = w.path(20000, 1)["prices"]
        co = next(p for p in w.products if p.kind == "coint")
        ll = next(p for p in w.products if p.kind == "leadlag")
        x, y = P[:, w.index[co.params["leader"]]], P[:, w.index[co.pid]]
        b = np.polyfit(x, y, 1)[0]
        self.assertAlmostEqual(b, 1.5, delta=0.15)
        rl = np.diff(np.log(P[:, w.index[ll.params["leader"]]]))
        rf = np.diff(np.log(P[:, w.index[ll.pid]]))
        lag = ll.params["lag"]
        self.assertAlmostEqual(np.corrcoef(rl[:-lag], rf[lag:])[0, 1], 0.7, delta=0.08)

    def test_regimes_and_breaks_occur(self):
        sc, _, _ = presets.get("difficult", 1)
        out = World(sc).path(3000, 2)
        self.assertGreater(len(set(out["regime"].tolist())), 1)
        self.assertGreater(len(out["breaks"]), 0)


class TestMarket(unittest.TestCase):
    def _engine(self, **kw):
        sc = ScenarioConfig(seed=1, n_free=1, n_multiple=1, multiple_k_choices=(2.0,), multiple_const_prob=0.0,
                            price_range=(100.0, 100.0), **kw)
        w = World(sc)
        pm = SimPrices(w, 50, 1)
        cust = SimCustomers(w, pm, CustomerConfig(rfqs=0))
        prods = [Product(pid, float(pm.P[0, k]), **w.products[k].spec) for k, pid in enumerate(w.ids)]
        eng = ImpactEngine(HostConfig(products=prods, price_model=pm, customer_model=cust, seed=1),
                           Store(":memory:"), w, pm)
        eng.register("d")
        return eng, w

    def test_zero_impact_fills_at_price(self):
        eng, w = self._engine()
        a = w.ids[0]
        mid = eng.prices[a]
        f = eng.trade("d", {"product_id": a, "side": "BUY", "quantity": 5.0}, "x1")
        self.assertAlmostEqual(f["price"], mid)
        self.assertAlmostEqual(eng.prices[a], mid)

    def test_impact_costs_and_moves_price_and_propagates_to_formula(self):
        eng, w = self._engine(half_spread_vol=0.5, impact_vol_per_limit=2.0)
        a, b = w.ids
        mid_a, mid_b = eng.prices[a], eng.prices[b]
        f = eng.trade("d", {"product_id": a, "side": "BUY", "quantity": 10.0}, "x1")
        self.assertGreater(f["price"], mid_a)
        self.assertGreater(eng.prices[a], mid_a)
        self.assertAlmostEqual(eng.prices[b] - mid_b, 2 * (eng.prices[a] - mid_a), places=3)
        g = eng.trade("d", {"product_id": a, "side": "SELL", "quantity": 10.0}, "x2")
        self.assertLess(g["price"], eng.prices[a] + 1e-9 + (f["price"] - mid_a))
        self.assertGreater(eng.impact_cost["d"], 0)


class TestCustomers(unittest.TestCase):
    def test_informed_customers_are_right(self):
        sc, cc, _ = presets.get("moderate", 1)
        w = World(sc)
        pm = SimPrices(w, 600, 3)
        from dataclasses import replace
        cust = SimCustomers(w, pm, replace(cc, mix_informed=1.0, mix_momentum=0.0, informed_horizon=(20, 20)), seed=3)
        right = total = 0
        for i in range(0, 500, 10):
            pm.current_index = i
            prices = {pid: pm.P[i, k] for k, pid in enumerate(w.ids)}
            _, orders = cust.generate(i // 10 + 1, {"prices": prices}, None, None)
            for o in orders:
                if cust.labels[o.order_id] != "informed":
                    continue
                k = w.index[o.product_id]
                mv = pm.P[i + 20, k] - pm.P[i, k]
                right += (mv > 0) == (o.side == "BUY")
                total += 1
        self.assertGreater(total, 50)
        self.assertGreater(right / total, 0.95)


class TestRunner(unittest.TestCase):
    def test_sessions_run_clean(self):
        r = run_session(("demo/demo_participant.py", {}, "demo", 1, 1, "examples", 4, {}, 10))
        self.assertEqual(r["n_errors"], 0)
        self.assertGreater(r["fills"] + sum(o["fills"] for o in r["others"].values()), 0)
        r = run_session(("sim/opponents.py", {}, "beginner", 1, 1, "pro:3", 3, {}, 10))
        self.assertEqual(r["n_errors"], 0)


if __name__ == "__main__":
    unittest.main()
