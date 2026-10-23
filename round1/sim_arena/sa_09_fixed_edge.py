"""PERSONA: fixed-edge - baseline dealer: fair = exchange price, constant markup, flatten every position.

Copy of the fixed-markup starter with a slightly tighter edge (0.065) and a tiny per-order jitter
so it does not tie exactly with other fixed-edge bots. Fully hedged, never holds risk.
"""
import random

from rfq.sdk import round_lot, round_quote


class Dealer:
    def __init__(self, edge=0.065, jitter=0.01, seed=9):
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
                    self.edges[oid] = self.edge + self.rng.uniform(-self.jitter, self.jitter)
                fair = market["prices"][p]
                price = fair + self.edges[oid] if o["side"] == "BUY" else fair - self.edges[oid]
                if price <= 0:
                    quotes[oid] = None
                else:
                    quotes[oid] = round_quote(price, market["products"][p]["tick_size"], o["side"])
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
