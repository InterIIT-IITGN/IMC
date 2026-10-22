"""PERSONA: wide-passive - quotes wide off the exchange mid and never trades on the exchange.

Edge 0.25 x product volatility. Declines an order whose fill would cross the during-session limit.
Holds whatever it wins to settlement (it can therefore end beyond the end-of-session limits).
"""
from rfq.sdk import round_quote

VOL = {"A": 1.0, "B": 0.62, "C": 2.0, "D": 1.24, "E": 2.33}


class Dealer:
    def __init__(self, edge=0.25):
        self.edge = edge

    def quote(self, orders, market, portfolio):
        try:
            pos = portfolio["positions"]
            quotes = {}
            committed = {}     # (product, side) -> units we could be filled for in this batch
            for o in orders:
                oid, p = o["order_id"], o["product_id"]
                spec = market["products"][p]
                key = (p, o["side"])
                worst = committed.get(key, 0.0) + o["quantity"]
                after = pos.get(p, 0.0) + (-worst if o["side"] == "BUY" else worst)
                hi = spec.get("interval_max_long", spec.get("max_long"))
                lo = spec.get("interval_max_short", spec.get("max_short"))
                if (hi is not None and after > hi) or (lo is not None and after < -lo):
                    quotes[oid] = None
                    continue
                committed[key] = worst
                e = self.edge * VOL.get(p, 1.0)
                mid = market["prices"][p]
                price = mid + e if o["side"] == "BUY" else mid - e
                quotes[oid] = None if price <= 0 else round_quote(price, spec["tick_size"], o["side"])
            return quotes
        except Exception:
            return {}

    def hedge(self, market, portfolio):
        return []
