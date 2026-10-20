"""PERSONA: Vol Adaptive - edge scales with recent realised price-move volatility, tight when calm, wide when choppy.

Tracks an EMA of absolute relative price changes per product; edge = base + k * vol.
"""
import random

from rfq.sdk import round_lot, round_quote


class Dealer:
    def __init__(self, base_edge=0.03, k=25.0, alpha=0.15, max_edge=0.40, seed=20):
        self.base_edge = base_edge
        self.k = k  # edge per unit of relative-move EMA (0.001 -> +0.06)
        self.alpha = alpha
        self.max_edge = max_edge
        self.rng = random.Random(seed)
        self.last = {}
        self.vol = {}  # EMA of |relative move|

    def _update(self, prices):
        for pid, px in prices.items():
            prev = self.last.get(pid)
            if prev and prev != px:
                r = abs(px - prev) / prev
                self.vol[pid] = self.vol.get(pid, r) * (1 - self.alpha) + self.alpha * r
            self.last[pid] = px

    def quote(self, orders, market, portfolio):
        out = {}
        try:
            self._update(market["prices"])
            for o in orders:
                oid = o["order_id"]
                try:
                    pid = o["product_id"]
                    p = market["products"][pid]
                    px = market["prices"][pid]
                    sgn = 1 if o["side"] == "BUY" else -1
                    new = portfolio["positions"].get(pid, 0.0) - sgn * o["quantity"]
                    if new > p["max_long"] or new < -p["max_short"]:
                        out[oid] = None
                        continue
                    e = min(self.max_edge, self.base_edge + self.k * self.vol.get(pid, 0.0))
                    out[oid] = round_quote(px + sgn * e, p["tick_size"], o["side"])
                except Exception:
                    out[oid] = None
        except Exception:
            pass
        return out

    def hedge(self, market, portfolio):
        trades = []
        try:
            self._update(market["prices"])
            for pid, pos in portfolio["positions"].items():
                p = market["products"][pid]
                q = round_lot(abs(pos), p["lot_size"])
                if q and p["tradable_against_exchange"]:
                    trades.append((pid, "SELL" if pos > 0 else "BUY", q))
        except Exception:
            return []
        return trades
