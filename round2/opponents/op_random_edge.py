"""PERSONA: random-edge - the demo's example dealer: a random markup per order, then flatten.

Edge U(0.0, 0.15) x product volatility off the exchange mid, drawn once per order. Never holds risk.
"""
import random

from rfq.sdk import round_lot, round_quote

VOL = {"A": 1.0, "B": 0.62, "C": 2.0, "D": 1.24, "E": 2.33}


class Dealer:
    def __init__(self, low=0.0, high=0.15, seed=107):
        self.low, self.high = low, high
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
                    self.edges[oid] = self.rng.uniform(self.low, self.high) * VOL.get(p, 1.0)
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
