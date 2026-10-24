"""PERSONA: skew-mm - a formula-priced market maker that manages inventory by skewing quotes, not hedging.

Fair value from the settlement formula (C = 2A, D = 2B, E = 2A + 2B). Reservation price is shifted
against the position: fair - skew x (position / end limit) x product volatility, so a long position
makes it bid lower and offer cheaper, but never quotes through fair value. Edge 0.04 x volatility.
Declines an order if winning it and every same-side order already quoted this call would cross the
during-session limit. Only exchange trades: in the closing window it trims to end-of-session limits.
"""
from rfq.sdk import round_lot, round_quote

VOL = {"A": 1.0, "B": 0.62, "C": 2.0, "D": 1.24, "E": 2.33}


def fair_values(prices):
    a, b = prices["A"], prices["B"]
    return {"A": a, "B": b, "C": 2 * a, "D": 2 * b, "E": 2 * a + 2 * b}


class Dealer:
    def __init__(self, edge=0.04, skew=0.4):
        self.edge = edge
        self.skew = skew

    def quote(self, orders, market, portfolio):
        try:
            fair = fair_values(market["prices"])
            pos = portfolio["positions"]
            quotes = {}
            committed = {}     # (product, side) -> units we could be filled for in this batch
            for o in orders:
                oid, p = o["order_id"], o["product_id"]
                spec = market["products"][p]
                cur = pos.get(p, 0.0)
                key = (p, o["side"])
                worst = committed.get(key, 0.0) + o["quantity"]
                after = cur + (-worst if o["side"] == "BUY" else worst)
                hi = spec.get("interval_max_long", spec.get("max_long"))
                lo = spec.get("interval_max_short", spec.get("max_short"))
                if (hi is not None and after > hi) or (lo is not None and after < -lo):
                    quotes[oid] = None
                    continue
                committed[key] = worst
                vol = VOL.get(p, 1.0)
                end = spec.get("max_long") or 50
                reservation = fair[p] - self.skew * (cur / end) * vol
                e = self.edge * vol
                price = reservation + e if o["side"] == "BUY" else reservation - e
                price = max(price, fair[p]) if o["side"] == "BUY" else min(price, fair[p])
                quotes[oid] = None if price <= 0 else round_quote(price, spec["tick_size"], o["side"])
            return quotes
        except Exception:
            return {}

    def hedge(self, market, portfolio):
        try:
            if not market.get("closing"):
                return []
            trades = []
            for p, pos in portfolio["positions"].items():
                spec = market["products"][p]
                if not spec.get("tradable_against_exchange", True):
                    continue
                hi, lo = spec.get("max_long"), spec.get("max_short")
                if hi is not None and pos > hi:
                    q = round_lot(pos - hi, spec["lot_size"])
                    if q:
                        trades.append((p, "SELL", float(q)))
                elif lo is not None and pos < -lo:
                    q = round_lot(-lo - pos, spec["lot_size"])
                    if q:
                        trades.append((p, "BUY", float(q)))
            return trades
        except Exception:
            return []
