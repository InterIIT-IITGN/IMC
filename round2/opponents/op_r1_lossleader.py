"""PERSONA: R1 loss-leader - the flow buyers who took ~90% of Round 1's RFQs (teams 5624, 8511, 9786, ...).

Quotes THROUGH the exchange mid with a size-dependent per-unit edge, as measured in round1/POSTMORTEM.md:
mean -0.14 / -0.10 / -0.06 per unit for size 2 / 4 / 10 (sd 0.06 / 0.045 / 0.03). Hedges every fill
immediately on the exchange by flattening all positions.
"""
import random

from rfq.sdk import round_lot, round_quote

MU = {2: -0.14, 4: -0.10, 10: -0.06}
SD = {2: 0.06, 4: 0.045, 10: 0.03}


class Dealer:
    def __init__(self, edge_scale=1.0, seed=101):
        self.edge_scale = edge_scale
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
                    q = int(o["quantity"])
                    self.edges[oid] = self.edge_scale * self.rng.gauss(MU.get(q, -0.10), SD.get(q, 0.04))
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
