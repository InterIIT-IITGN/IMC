"""PERSONA: Wide Passive - loose market maker with a large markup; wins rarely but earns a fat margin per fill.

Quotes fair +/- a big edge (scaled up a little with order size) and only hedges
once a position grows past a small threshold.
"""
import random

from rfq.sdk import round_lot, round_quote


class Dealer:
    def __init__(self, edge=0.25, size_bump=0.02, hedge_at=6, seed=15):
        self.edge = edge
        self.size_bump = size_bump
        self.hedge_at = hedge_at
        self.rng = random.Random(seed)

    def quote(self, orders, market, portfolio):
        out = {}
        try:
            for o in orders:
                oid = o["order_id"]
                try:
                    pid = o["product_id"]
                    p = market["products"][pid]
                    pos = portfolio["positions"].get(pid, 0.0)
                    sgn = 1 if o["side"] == "BUY" else -1  # customer BUY -> we go short
                    new = pos - sgn * o["quantity"]
                    if new > p["max_long"] or new < -p["max_short"]:
                        out[oid] = None
                        continue
                    e = self.edge + self.size_bump * o["quantity"]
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
                if not p["tradable_against_exchange"]:
                    continue
                if abs(pos) > self.hedge_at or market.get("closing"):
                    q = round_lot(abs(pos), p["lot_size"])
                    if q:
                        trades.append((pid, "SELL" if pos > 0 else "BUY", q))
        except Exception:
            return []
        return trades
