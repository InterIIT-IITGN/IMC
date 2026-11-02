"""Contract tests for Raj V5 (round4/strategies/raj_r4_v5.py).

    python -m unittest round4.v5.test_v5 -v
"""
import ast
from dataclasses import asdict
import math
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import numpy as np

from round4.analysis.data import ROOT, prices
from round4.analysis.formulas import compile_rules
from round4.sim.arena import load
from round4.sim.exchange import configuration

BOT = ROOT / "round4/strategies/raj_r4_v5.py"
TEMPLATE = ROOT / "round4/v5/dealer_v5.py"


class V5Tests(unittest.TestCase):
    """Run on V5 by default; V6Tests below re-runs every check on V6."""
    BOT = BOT
    TEMPLATE = TEMPLATE

    @classmethod
    def setUpClass(cls):
        cls.Dealer = load(cls.BOT)
        cls.config = configuration("train", 0, 9)
        rows = cls.config.price_model.rows
        cls.rows = rows
        cls.products = {p.product_id: asdict(p) for p in cls.config.products}
        cls.ids = [f"P{i:03d}" for i in range(1, 201)]

    def market(self, t, iv=4, closing=False):
        return {"prices": dict(self.rows[t]), "price_version": t + 1, "products": self.products,
                "interval_id": iv, "closing": closing}

    def orders(self, n=50, seed=3, iv=4):
        rng = np.random.default_rng(seed)
        cust = ["AU3P", "CJ4N", "GY8M", "WX2F", "DQ2W", "KM7Q"]
        return [{"order_id": f"r{iv}-{j}", "customer_id": cust[j % len(cust)], "product_id": self.ids[int(rng.integers(200))],
                 "side": "BUY" if j % 2 else "SELL", "quantity": float([2, 4, 10][j % 3]), "expires_interval": iv}
                for j in range(n)]

    def portfolio(self, pos=None):
        p = {k: 0. for k in self.ids}
        p.update(pos or {})
        return {"positions": p, "pnl": 0., "fees_paid": 0., "penalties_paid": 0.}

    def test_imports_only_allowed_modules_and_no_io(self):
        tree = ast.parse(self.BOT.read_text())
        mods = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                mods.add((node.module or "").split(".")[0])
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.assertNotIn(node.func.id, {"open", "eval", "exec", "__import__", "input"})
        self.assertLessEqual(mods, {"math", "numpy", "rfq"})

    def test_build_is_reproducible_and_reads_training_rows_only(self):
        from round4.v5 import build
        seen = []
        real = build.prices

        def spy(split="train"):
            seen.append(split)
            return real(split)
        with tempfile.TemporaryDirectory() as td, patch.object(build, "prices", spy), \
                patch("sys.argv", ["build", "--out", str(Path(td) / "v5.py"), "--template", str(self.TEMPLATE)]):
            build.main()
            self.assertEqual((Path(td) / "v5.py").read_bytes(), self.BOT.read_bytes())
        self.assertEqual(set(seen), {"train"})

    def test_model_matches_compiled_rules_and_local_structure(self):
        f = compile_rules()
        d = self.Dealer()
        np.testing.assert_allclose(d.W, f["W"], atol=1e-6)
        np.testing.assert_allclose(d.N, f["N"], atol=1e-6)
        # exchange prices are rebuilt exactly from roots, constants and the local residuals
        p = np.array([self.rows[50][k] for k in self.ids])
        e = p - d.A @ p - d.cl
        e[:30] = 0
        v = d.cl + e
        v[:30] = p[:30]
        np.testing.assert_allclose(d.M @ v, p, rtol=1e-9, atol=1e-6)

    def test_quote_and_hedge_contract(self):
        d = self.Dealer()
        m, pf = self.market(30), self.portfolio()
        trades = d.hedge(m, pf)
        out = d.quote(self.orders(), m, pf)
        self.assertEqual(set(out), {o["order_id"] for o in self.orders()})
        for oid, px in out.items():
            if px is None:
                continue
            self.assertIsInstance(px, float)
            self.assertTrue(math.isfinite(px) and px > 0)
            tick = self.products[[o for o in self.orders() if o["order_id"] == oid][0]["product_id"]]["tick_size"]
            self.assertAlmostEqual(round(px / tick), px / tick, places=6)
        self.assertIsInstance(trades, list)
        self.assertLessEqual(len(trades), 200)
        for k, side, q in trades:
            self.assertIn(side, ("BUY", "SELL"))
            lot = self.products[k]["lot_size"]
            self.assertAlmostEqual(round(q / lot) * lot, q)
            self.assertGreater(q, 0)

    def test_targets_respect_live_limits_during_session_and_closing(self):
        d = self.Dealer()
        for closing in (False, True):
            m = self.market(40, closing=closing)
            pos = {k: 0. for k in self.ids}
            for _ in range(3):                         # apply the trades and re-hedge: positions stay inside limits
                for k, side, q in d.hedge(m, self.portfolio(pos)):
                    pos[k] += q if side == "BUY" else -q
            for k in self.ids:
                s = self.products[k]
                hi = s["max_long"] if closing else s["interval_max_long"]
                lo = s["max_short"] if closing else s["interval_max_short"]
                self.assertLessEqual(pos[k], hi + 1e-9, k)
                self.assertGreaterEqual(pos[k], -lo - 1e-9, k)

    def test_breach_is_reduced_first(self):
        d = self.Dealer()
        m = self.market(40)
        pos = {"P069": 25.}                            # interval limit 10
        trades = d.hedge(m, self.portfolio(pos))
        self.assertEqual(trades[0][:2], ("P069", "SELL"))
        self.assertGreaterEqual(trades[0][2], 15.)

    def test_missing_prices_withdraw_quotes_and_flatten(self):
        d = self.Dealer()
        m = self.market(30)
        del m["prices"]["P050"]
        out = d.quote(self.orders(), m, self.portfolio())
        self.assertTrue(all(v is None for v in out.values()))
        trades = d.hedge(m, self.portfolio({"P001": 7., "P040": -3.}))
        self.assertIn(("P001", "SELL", 7.0), trades)
        self.assertIn(("P040", "BUY", 3.0), trades)

    def test_malformed_inputs_never_raise(self):
        d = self.Dealer()
        m = self.market(30)
        bad = [{"order_id": "x1"}, {"order_id": "x2", "product_id": "ZZZ", "side": "BUY", "quantity": 2},
               {"order_id": "x3", "product_id": "P001", "side": "BUY", "quantity": 0},
               {"order_id": "x4", "product_id": "P001", "side": "HOLD", "quantity": 2},
               {"order_id": "x5", "product_id": "P001", "side": "SELL", "quantity": float("nan")}]
        out = d.quote(bad, m, self.portfolio())
        self.assertEqual(set(out), {"x1", "x2", "x3", "x4", "x5"})
        self.assertIsInstance(d.hedge({}, {}), list)
        self.assertIsInstance(d.quote([], {}, {}), dict)
        d.on_customer_result({})
        d.on_customer_result({"order_id": "nope", "winner": "dealer_9", "price": 10., "quantity": 2})

    def test_calls_are_fast(self):
        d = self.Dealer()
        worst = 0.
        for t in range(30, 60):
            m = self.market(t, iv=4 + (t - 30) // 10)
            t0 = time.perf_counter()
            d.quote(self.orders(seed=t, iv=m["interval_id"]), m, self.portfolio())
            d.hedge(m, self.portfolio())
            worst = max(worst, time.perf_counter() - t0)
        self.assertLess(worst, .3)

    def test_online_reversion_guard(self):
        """Residuals that stop reverting push the live phi toward 1 (no intraday churn); normal ones stay ~0.93."""
        d = self.Dealer()
        rng = np.random.default_rng(5)
        e = np.zeros(200)
        for t in range(400):
            e[30:] = e[30:] + rng.normal(size=170) * .05      # random walk
            d.sxy += d.e * e if t else 0
            d.sxx += d.e * d.e if t else 0
            d.e = e.copy(); d.ne += 1
            d._update_phi()
        self.assertGreater(float(np.median(d.phi[30:])), .985)
        d2 = self.Dealer()
        e = np.zeros(200)
        for t in range(400):
            e[30:] = .93 * e[30:] + rng.normal(size=170) * .05
            d2.sxy += d2.e * e if t else 0
            d2.sxx += d2.e * d2.e if t else 0
            d2.e = e.copy(); d2.ne += 1
            d2._update_phi()
        self.assertLess(abs(float(np.median(d2.phi[30:])) - .93), .02)

    def test_short_session_end_to_end(self):
        from round4.sim import points as P
        from round4.v5 import scenarios as SC
        bots = [("v5", str(self.BOT), {})] + P.population("competitive", n=4, income=0.)
        r = SC.run_session(bots, seed=7, scenario="local", intervals=8)
        s = r["dealers"]["v5"]
        self.assertIsNone(s["stopped"])
        self.assertEqual(s["penalties"], 0.)
        self.assertFalse(s["rejects"])


class V6Tests(V5Tests):
    BOT = ROOT / "round4/strategies/raj_r4_v6.py"
    TEMPLATE = ROOT / "round4/v5/dealer_v6.py"


if __name__ == "__main__":
    unittest.main()


class HXTests(unittest.TestCase):
    """Contract tests for the fresh-analysis pick, round4/strategies/raj_r4_hx.py (Harsh v1 + three defaults)."""
    BOT = ROOT / "round4/strategies/raj_r4_hx.py"

    @classmethod
    def setUpClass(cls):
        cls.Dealer = load(cls.BOT)
        cls.config = configuration("train", 0, 9)
        cls.rows = cls.config.price_model.rows
        cls.products = {p.product_id: asdict(p) for p in cls.config.products}
        cls.ids = [f"P{i:03d}" for i in range(1, 201)]

    market = V5Tests.market
    orders = V5Tests.orders
    portfolio = V5Tests.portfolio
    test_imports_only_allowed_modules_and_no_io = V5Tests.test_imports_only_allowed_modules_and_no_io
    test_quote_and_hedge_contract = V5Tests.test_quote_and_hedge_contract
    test_targets_respect_live_limits_during_session_and_closing = V5Tests.test_targets_respect_live_limits_during_session_and_closing
    test_breach_is_reduced_first = V5Tests.test_breach_is_reduced_first
    test_malformed_inputs_never_raise = V5Tests.test_malformed_inputs_never_raise
    test_calls_are_fast = V5Tests.test_calls_are_fast
    test_short_session_end_to_end = V5Tests.test_short_session_end_to_end

    def test_differs_from_harsh_v1_only_in_three_defaults_and_docstring(self):
        import difflib
        a = (ROOT / "round4/strategies/harsh_r4_v1.py").read_text().splitlines()
        b = self.BOT.read_text().splitlines()
        changed = [l for l in difflib.unified_diff(a, b, lineterm="", n=0)
                   if l[:1] in "+-" and not l.startswith(("+++", "---"))]
        removed = [l[1:] for l in changed if l.startswith("-")]
        added = [l[1:] for l in changed if l.startswith("+")]
        self.assertEqual(len(removed), 3)
        self.assertTrue(any("risk=0.0001," in l for l in removed) and any("risk=0.00001," in l for l in added))
        self.assertTrue(any("exchange_weight=.5," in l for l in removed) and any("exchange_weight=1.," in l for l in added))
        self.assertTrue(any("flow_weight=0.," in l for l in removed) and any("flow_weight=.005," in l for l in added))
        self.assertEqual(len(added), 3 + 4)          # the three defaults + four docstring lines

    def test_missing_prices_withdraw_quotes(self):
        d = self.Dealer()
        m = self.market(30)
        del m["prices"]["P050"]
        out = d.quote(self.orders(), m, self.portfolio())
        self.assertTrue(all(v is None for v in out.values()))
        trades = d.hedge(m, self.portfolio({"P001": 7., "P040": -3.}))
        self.assertIn(("P001", "SELL", 7.0), trades)
        self.assertIn(("P040", "BUY", 3.0), trades)
