"""PERSONA: Tight Grinder - tiny-edge volume bot that wins most RFQs and flattens every position immediately.

Edge is a hair above the exchange fee; relies on volume. Always hedges to flat.
"""
import random

from rfq.sdk import round_lot, round_quote


class Dealer:
    def __init__(self, edge=0.025, jitter=0.005, seed=16):
        self.edge = edge
        self.jitter = jitter
        self.rng = random.Random(seed)
        self.ej = {}

    def quote(self, orders, market, portfolio):
        out = {}
        try:
            active = {o["order_id"] for o in orders}
            self.ej = {k: v for k, v in self.ej.items() if k in active}
            for o in orders:
                oid = o["order_id"]
                try:
                    pid = o["product_id"]
                    p = market["products"][pid]
                    pos = portfolio["positions"].get(pid, 0.0)
                    sgn = 1 if o["side"] == "BUY" else -1
                    new = pos - sgn * o["quantity"]
                    if new > p["max_long"] or new < -p["max_short"]:
                        out[oid] = None
                        continue
                    if oid not in self.ej:
                        self.ej[oid] = self.rng.uniform(-self.jitter, self.jitter)
                    e = max(0.005, self.edge + self.ej[oid])
                    out[oid] = round_quote(market["prices"][pid] + sgn * e, p["tick_size"], o["side"])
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
