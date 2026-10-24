"""PERSONA: Inventory Skewer - shifts its quotes against its position and only hedges lazily past a threshold.

Long inventory -> lower asks and bids (eager to sell); short -> the reverse.
Hedges back toward a comfort band only once |position| exceeds a fraction of the limit.
"""
import random

from rfq.sdk import round_lot, round_quote


class Dealer:
    def __init__(self, edge=0.09, skew=0.012, hedge_frac=0.5, seed=18):
        self.edge = edge
        self.skew = skew  # price shift per unit of inventory
        self.hedge_frac = hedge_frac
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
                    sgn = 1 if o["side"] == "BUY" else -1  # +1: we sell at ask
                    new = pos - sgn * o["quantity"]
                    if new > p["max_long"] or new < -p["max_short"]:
                        out[oid] = None
                        continue
                    # Reservation price drops when long, rises when short; clamp the shift.
                    shift = max(-4 * self.edge, min(4 * self.edge, -self.skew * pos))
                    price = market["prices"][pid] + shift + sgn * self.edge
                    out[oid] = round_quote(price, p["tick_size"], o["side"])
                except Exception:
                    out[oid] = None
        except Exception:
            pass
        return out

    def hedge(self, market, portfolio):
        trades = []
        try:
            closing = market.get("closing")
            for pid, pos in portfolio["positions"].items():
                p = market["products"][pid]
                if not p["tradable_against_exchange"]:
                    continue
                lim = p["max_long"] if pos > 0 else p["max_short"]
                thr = self.hedge_frac * lim
                if closing or abs(pos) > thr:
                    target = 0.0 if closing else 0.25 * thr * (1 if pos > 0 else -1)
                    q = round_lot(abs(pos - target), p["lot_size"])
                    if q:
                        trades.append((pid, "SELL" if pos > 0 else "BUY", q))
        except Exception:
            return []
        return trades
