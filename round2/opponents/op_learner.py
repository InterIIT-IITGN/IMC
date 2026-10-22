"""PERSONA: learner - learns the clearing price and undercuts it by a tick, within a floor.

For every RFQ it remembers the exchange mid when it last quoted it. From on_customer_result it reads
the winning price and turns it into a per-unit clearing edge vs that mid (positive = dealer-favourable),
kept as an EWMA per (product, customer side). It then quotes one tick inside the learned clearing edge,
but never below `min_edge` x volatility. Starts from `prior_edge` x volatility. Flattens every fill.
"""
from rfq.sdk import round_lot, round_quote

VOL = {"A": 1.0, "B": 0.62, "C": 2.0, "D": 1.24, "E": 2.33}


class Dealer:
    def __init__(self, prior_edge=0.08, min_edge=0.01, alpha=0.1):
        self.prior_edge = prior_edge
        self.min_edge = min_edge
        self.alpha = alpha
        self.clear = {}        # (product, side) -> per-unit clearing edge
        self.mid_at = {}       # order_id -> (product, side, mid)

    def quote(self, orders, market, portfolio):
        try:
            quotes = {}
            for o in orders:
                oid, p, side = o["order_id"], o["product_id"], o["side"]
                spec = market["products"][p]
                mid = market["prices"][p]
                self.mid_at[oid] = (p, side, mid)
                vol = VOL.get(p, 1.0)
                learned = self.clear.get((p, side), self.prior_edge * vol)
                e = max(self.min_edge * vol, learned - spec["tick_size"])
                price = mid + e if side == "BUY" else mid - e
                quotes[oid] = None if price <= 0 else round_quote(price, spec["tick_size"], side)
            if len(self.mid_at) > 2000:
                keep = {o["order_id"] for o in orders}
                self.mid_at = {k: v for k, v in self.mid_at.items() if k in keep}
            return quotes
        except Exception:
            return {}

    def on_customer_result(self, result):
        try:
            info = self.mid_at.pop(result.get("order_id"), None)
            if not info or result.get("price") is None:
                return
            p, side, mid = info
            edge = result["price"] - mid if side == "BUY" else mid - result["price"]
            key = (p, side)
            old = self.clear.get(key, self.prior_edge * VOL.get(p, 1.0))
            self.clear[key] = (1 - self.alpha) * old + self.alpha * edge
        except Exception:
            pass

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
