"""Rival: loss-leader. Quotes through fair on every RFQ to win nearly all of them; no trend book; flattens with hedges."""
from rfq.sdk import round_quote

VS = {"A": 1.0, "B": 0.62, "C": 1.18}


class Dealer:
    def __init__(self, edge=-0.08, hedge_band=30.0):
        self.edge = edge
        self.hedge_band = hedge_band

    def quote(self, orders, market, portfolio):
        try:
            px = market["prices"]
            fair = {"A": px["A"], "B": px["B"], "C": px["A"] + px["B"]}
            out = {}
            for o in orders:
                pid = o.get("product_id")
                if pid not in fair:
                    out[o["order_id"]] = None
                    continue
                e = self.edge * VS[pid]
                p = fair[pid] + e if o["side"] == "BUY" else fair[pid] - e
                tick = market.get("products", {}).get(pid, {}).get("tick_size", 0.01)
                out[o["order_id"]] = float(round_quote(p, tick, o["side"])) if p > 0 else None
            return out
        except Exception:  # noqa: BLE001
            return {}

    def hedge(self, market, portfolio):
        try:
            trades = []
            closing = bool(market.get("closing"))
            for k, pos in portfolio.get("positions", {}).items():
                if closing or abs(pos) > self.hedge_band:
                    q = float(round(abs(pos)))
                    if q:
                        trades.append((k, "SELL" if pos > 0 else "BUY", q))
            return trades
        except Exception:  # noqa: BLE001
            return []

    def on_customer_result(self, result):
        pass
