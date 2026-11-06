"""Rival: learns the clearing price per product/side from on_customer_result; undercuts it by one tick when profitable."""
from rfq.sdk import round_quote

VS = {"A": 1.0, "B": 0.62, "C": 1.18}


class Dealer:
    def __init__(self, floor=0.01, alpha=0.2, hedge_band=30.0, start_edge=0.15):
        self.floor, self.alpha, self.hedge_band, self.start_edge = floor, alpha, hedge_band, start_edge
        self.clear = {}      # (pid, buy) -> EWMA of winning edge vs fair (price units / VS)
        self.fair_at = {}    # order_id -> (pid, buy, fair)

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
                buy = o["side"] == "BUY"
                tick = market.get("products", {}).get(pid, {}).get("tick_size", 0.01)
                c = self.clear.get((pid, buy), self.start_edge)
                e = max(self.floor, c - tick / VS[pid]) * VS[pid]   # one tick inside the learned clearing edge
                self.fair_at[o["order_id"]] = (pid, buy, fair[pid])
                p = fair[pid] + e if buy else fair[pid] - e
                out[o["order_id"]] = float(round_quote(p, tick, o["side"])) if p > 0 else None
            return out
        except Exception:  # noqa: BLE001
            return {}

    def on_customer_result(self, result):
        try:
            info = self.fair_at.pop(result.get("order_id"), None)
            price = result.get("price")
            if info is None or price is None:
                return
            pid, buy, f = info
            win_edge = ((price - f) if buy else (f - price)) / VS[pid]
            old = self.clear.get((pid, buy), win_edge)
            self.clear[(pid, buy)] = (1 - self.alpha) * old + self.alpha * win_edge
        except Exception:  # noqa: BLE001
            pass

    def hedge(self, market, portfolio):
        try:
            closing = bool(market.get("closing"))
            trades = []
            for k, pos in portfolio.get("positions", {}).items():
                if closing or abs(pos) > self.hedge_band:
                    q = float(round(abs(pos)))
                    if q:
                        trades.append((k, "SELL" if pos > 0 else "BUY", q))
            return trades
        except Exception:  # noqa: BLE001
            return []
