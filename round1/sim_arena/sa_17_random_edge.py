"""PERSONA: Random Edge - draws a fresh random markup per RFQ from a range, hedges flat every time.

Mirrors examples/dealer.py with edge_range; behaves like a noisy generic rival.
"""
import random

from rfq.sdk import round_lot, round_quote


class Dealer:
    def __init__(self, edge_range=(0.03, 0.20), seed=17):
        self.edge_range = edge_range
        self.rng = random.Random(seed)
        self.order_edges = {}

    def quote(self, orders, market, portfolio):
        out = {}
        try:
            active = {o["order_id"] for o in orders}
            self.order_edges = {k: v for k, v in self.order_edges.items() if k in active}
            for o in orders:
                oid = o["order_id"]
                try:
                    pid = o["product_id"]
                    p = market["products"][pid]
                    if oid not in self.order_edges:
                        self.order_edges[oid] = self.rng.uniform(*self.edge_range)
                    sgn = 1 if o["side"] == "BUY" else -1
                    new = portfolio["positions"].get(pid, 0.0) - sgn * o["quantity"]
                    if new > p["max_long"] or new < -p["max_short"]:
                        out[oid] = None
                        continue
                    price = market["prices"][pid] + sgn * self.order_edges[oid]
                    out[oid] = round_quote(price, p["tick_size"], o["side"])
                except Exception:
                    out[oid] = None
        except Exception:
            pass
        return out

    def hedge(self, market, portfolio):
        trades = []
        try:
            for pid, pos in portfolio["positions"].items():
                p = market["products"][pid]
                q = round_lot(abs(pos), p["lot_size"])
                if q and p["tradable_against_exchange"]:
                    trades.append((pid, "SELL" if pos > 0 else "BUY", q))
        except Exception:
            return []
        return trades
