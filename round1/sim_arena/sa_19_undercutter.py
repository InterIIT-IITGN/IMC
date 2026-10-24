"""PERSONA: Undercutter - quotes just inside the winning prices it has observed, never below an edge floor.

Learns per-product, per-side typical winning edge from on_customer_result (EMA),
then quotes a bit better than that, floored at min_edge.
"""
import random

from rfq.sdk import round_lot, round_quote


class Dealer:
    def __init__(self, start_edge=0.12, min_edge=0.03, undercut=0.01, alpha=0.3, seed=19):
        self.start_edge = start_edge
        self.min_edge = min_edge
        self.undercut = undercut
        self.alpha = alpha
        self.rng = random.Random(seed)
        self.win_edge = {}  # (pid, side) -> EMA of winning edge
        self.fair = {}      # last known fair price per product
        self.side = {}      # order_id -> customer side, from our own quote() calls

    def on_market(self, market, portfolio=None, exchange=None):
        try:
            self.fair.update(market["prices"])
            for o in market.get("active_orders", []):
                self.side[o["order_id"]] = o["side"]
        except Exception:
            pass

    def on_customer_result(self, result):
        try:
            if result.get("price") is None:
                return
            pid = result["product_id"]
            fair = self.fair.get(pid)
            side = self.side.get(result["order_id"])
            if fair is None or side is None:
                return
            e = (result["price"] - fair) if side == "BUY" else (fair - result["price"])
            if abs(e) > 1.0:
                return
            k = (pid, side)
            old = self.win_edge.get(k, self.start_edge)
            self.win_edge[k] = old + self.alpha * (e - old)
        except Exception:
            pass

    def quote(self, orders, market, portfolio):
        out = {}
        try:
            self.fair.update(market["prices"])
            if len(self.side) > 2000:
                self.side.clear()
            for o in orders:
                oid = o["order_id"]
                self.side[oid] = o["side"]
                try:
                    pid = o["product_id"]
                    p = market["products"][pid]
                    sgn = 1 if o["side"] == "BUY" else -1
                    new = portfolio["positions"].get(pid, 0.0) - sgn * o["quantity"]
                    if new > p["max_long"] or new < -p["max_short"]:
                        out[oid] = None
                        continue
                    base = self.win_edge.get((pid, o["side"]), self.start_edge)
                    e = max(self.min_edge, base - self.undercut)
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
