"""PERSONA: gap-arb - the Round 1 winners' style: barely quotes, trades the formula gaps on the exchange.

Three arbs, each held to settlement (where the gap is exactly 0) and flipped when the gap changes sign:
    C - 2A      size c_size of C, hedged with -2 x that in A
    D - 2B      size d_size of D, hedged with -2 x that in B
    E - (C + D) size e_size of E, hedged with -1 x that in C and in D
Sized so every leg stays inside the end-of-session limits (C 15 + 10 <= 25, A 30 <= 50, ...).
A position opens or flips only when the gap is beyond `threshold` on the other side.
Customer quotes are wide (0.4 x volatility) and declined if they would cross a limit.
"""
from rfq.sdk import round_lot, round_quote

VOL = {"A": 1.0, "B": 0.62, "C": 2.0, "D": 1.24, "E": 2.33}


class Dealer:
    def __init__(self, c_size=15, d_size=15, e_size=10, threshold=0.05, quote_edge=0.4):
        self.size = {"C": c_size, "D": d_size, "E": e_size}
        self.threshold = threshold
        self.quote_edge = quote_edge
        self.dir = {"C": 0, "D": 0, "E": 0}     # +1 long the rich-cheap leg, -1 short, 0 none

    def quote(self, orders, market, portfolio):
        try:
            pos = portfolio["positions"]
            quotes = {}
            for o in orders:
                oid, p = o["order_id"], o["product_id"]
                spec = market["products"][p]
                after = pos.get(p, 0.0) + (-o["quantity"] if o["side"] == "BUY" else o["quantity"])
                hi, lo = spec.get("max_long"), spec.get("max_short")
                if (hi is not None and after > hi) or (lo is not None and after < -lo):
                    quotes[oid] = None
                    continue
                e = self.quote_edge * VOL.get(p, 1.0)
                mid = market["prices"][p]
                price = mid + e if o["side"] == "BUY" else mid - e
                quotes[oid] = None if price <= 0 else round_quote(price, spec["tick_size"], o["side"])
            return quotes
        except Exception:
            return {}

    def hedge(self, market, portfolio):
        try:
            px = market["prices"]
            if not all(k in px for k in "ABCDE"):
                return []
            gaps = {"C": px["C"] - 2 * px["A"], "D": px["D"] - 2 * px["B"], "E": px["E"] - px["C"] - px["D"]}
            if not market.get("closing"):
                for k, g in gaps.items():
                    if g > self.threshold:
                        self.dir[k] = -1      # rich: short it
                    elif g < -self.threshold:
                        self.dir[k] = 1
            c = self.dir["C"] * self.size["C"]
            d = self.dir["D"] * self.size["D"]
            e = self.dir["E"] * self.size["E"]
            target = {"A": -2 * c, "B": -2 * d, "C": c - e, "D": d - e, "E": e}
            pos = portfolio["positions"]
            trades = []
            for p, t in target.items():
                spec = market["products"][p]
                if not spec.get("tradable_against_exchange", True):
                    continue
                q = round_lot(abs(t - pos.get(p, 0.0)), spec["lot_size"])
                if q:
                    trades.append((p, "BUY" if t > pos.get(p, 0.0) else "SELL", float(q)))
            return trades
        except Exception:
            return []
