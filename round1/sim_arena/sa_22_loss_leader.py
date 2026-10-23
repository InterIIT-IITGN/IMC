"""PERSONA: Loss Leader - reckless share-grabber that sometimes quotes at or through fair, then hedges at cost.

With probability p_leader an RFQ gets a negative-to-zero edge (pays up to win);
otherwise a thin positive edge. Hedges everything flat immediately.
"""
import random

from rfq.sdk import round_lot, round_quote


class Dealer:
    def __init__(self, p_leader=0.35, leader_edge=(-0.03, 0.005), normal_edge=(0.02, 0.07), seed=22):
        self.p_leader = p_leader
        self.leader_edge = leader_edge
        self.normal_edge = normal_edge
        self.rng = random.Random(seed)
        self.order_edges = {}

    def quote(self, orders, market, portfolio):
        out = {}
        try:
            active = {o["order_id"] for o in orders}
            self.order_edges = {k: v for k, v in self.order_edges.items() if k in active}
            for o in orders:
                oid = o["order_id"]
                try:
                    pid = o["product_id"]
                    p = market["products"][pid]
                    sgn = 1 if o["side"] == "BUY" else -1
                    new = portfolio["positions"].get(pid, 0.0) - sgn * o["quantity"]
                    if new > p["max_long"] or new < -p["max_short"]:
                        out[oid] = None
                        continue
                    if oid not in self.order_edges:
                        r = self.leader_edge if self.rng.random() < self.p_leader else self.normal_edge
                        self.order_edges[oid] = self.rng.uniform(*r)
                    out[oid] = round_quote(market["prices"][pid] + sgn * self.order_edges[oid],
                                           p["tick_size"], o["side"])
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
