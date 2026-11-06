"""Rival: tight formula-priced market maker (C = A + B) that hedges every fill back to flat on the exchange."""
from rfq.sdk import round_quote

VS = {"A": 1.0, "B": 0.62, "C": 1.18}


class Dealer:
    def __init__(self, edge=0.02):
        self.edge = edge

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
            for k, p in portfolio.get("positions", {}).items():
                q = float(round(abs(p)))
                if q:
                    trades.append((k, "SELL" if p > 0 else "BUY", q))
            return trades
        except Exception:  # noqa: BLE001
            return []

    def on_customer_result(self, result):
        pass
