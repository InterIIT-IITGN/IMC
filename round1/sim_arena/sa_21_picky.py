"""PERSONA: Picky Selective - declines large or risky RFQs (None) and quotes tight only on small, safe ones.

Skips orders above a size cap, ones that push inventory past a soft band,
and anything right after a large price jump. Hedges flat.
"""
import random

from rfq.sdk import round_lot, round_quote


class Dealer:
    def __init__(self, edge=0.045, max_qty=3, soft_frac=0.4, jump_rel=0.0015, seed=21):
        self.edge = edge
        self.max_qty = max_qty
        self.soft_frac = soft_frac
        self.jump_rel = jump_rel
        self.rng = random.Random(seed)
        self.last = {}
        self.jump = {}

    def _update(self, prices):
        for pid, px in prices.items():
            prev = self.last.get(pid)
            if prev and prev != px:
                self.jump[pid] = abs(px - prev) / prev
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
                    sgn = 1 if o["side"] == "BUY" else -1
                    new = portfolio["positions"].get(pid, 0.0) - sgn * o["quantity"]
                    soft = self.soft_frac * (p["max_long"] if new > 0 else p["max_short"])
                    if (o["quantity"] > self.max_qty or abs(new) > soft
                            or self.jump.get(pid, 0.0) > self.jump_rel):
                        out[oid] = None
                        continue
                    out[oid] = round_quote(market["prices"][pid] + sgn * self.edge, p["tick_size"], o["side"])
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
