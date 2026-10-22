"""PERSONA: mid-fixed - the organisers' starter logic: fair = exchange price, fixed markup, flatten everything.

Edge is 0.05 per unit scaled by the product's volatility relative to A (A 1.0, B 0.62, C 2.0, D 1.24,
E 2.33), plus a tiny jitter so it does not tie with copies of itself. Never holds risk.
"""
import random

from rfq.sdk import round_lot, round_quote

VOL = {"A": 1.0, "B": 0.62, "C": 2.0, "D": 1.24, "E": 2.33}


class Dealer:
    def __init__(self, edge=0.05, jitter=0.003, seed=102):
        self.edge = edge
        self.jitter = jitter
        self.rng = random.Random(seed)
        self.edges = {}

    def quote(self, orders, market, portfolio):
        try:
            active = {o["order_id"] for o in orders}
            self.edges = {k: v for k, v in self.edges.items() if k in active}
            quotes = {}
            for o in orders:
                oid, p = o["order_id"], o["product_id"]
                if oid not in self.edges:
                    self.edges[oid] = (self.edge + self.rng.uniform(-self.jitter, self.jitter)) * VOL.get(p, 1.0)
                mid = market["prices"][p]
                price = mid + self.edges[oid] if o["side"] == "BUY" else mid - self.edges[oid]
                quotes[oid] = None if price <= 0 else round_quote(price, market["products"][p]["tick_size"], o["side"])
            return quotes
        except Exception:
            return {}

    def hedge(self, market, portfolio):
        try:
            trades = []
            for p, pos in portfolio["positions"].items():
                spec = market["products"][p]
                q = round_lot(abs(pos), spec["lot_size"])
                if q and spec.get("tradable_against_exchange", True):
                    trades.append((p, "SELL" if pos > 0 else "BUY", float(q)))
            return trades
        except Exception:
            return []
