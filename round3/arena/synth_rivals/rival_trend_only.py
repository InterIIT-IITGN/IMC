"""Rival: pure EWMA trend book on A/B; quotes customers very wide so it rarely fills."""
import math

from rfq.sdk import round_quote

SIG = {"A": 0.00318, "B": 0.00399}


class Dealer:
    def __init__(self, hl=20.0, sat=0.05, book=100.0, book_end=50.0, edge=3.0, band=5.0):
        self.lam = 0.5 ** (1.0 / hl)
        self.sat, self.book, self.book_end, self.edge, self.band = sat, book, book_end, edge, band
        self.m = {"A": 0.0, "B": 0.0}
        self.last = {}
        self.pv = None

    def _update(self, market):
        pv = market.get("price_version")
        if pv is not None and pv == self.pv:
            return
        n = 1
        if isinstance(pv, int) and isinstance(self.pv, int) and pv > self.pv:
            n = min(pv - self.pv, 50)
        self.pv = pv
        for k in "AB":
            p = market.get("prices", {}).get(k)
            if not p or p <= 0:
                continue
            lp = math.log(p)
            if k in self.last:
                d = self.lam ** n
                self.m[k] = d * self.m[k] + (1 - d) * (lp - self.last[k]) / n
            self.last[k] = lp

    def quote(self, orders, market, portfolio):
        try:
            self._update(market)
            px = market["prices"]
            fair = {"A": px["A"], "B": px["B"], "C": px["A"] + px["B"]}
            out = {}
            for o in orders:
                pid = o.get("product_id")
                if pid not in fair:
                    out[o["order_id"]] = None
                    continue
                p = fair[pid] + self.edge if o["side"] == "BUY" else fair[pid] - self.edge
                tick = market.get("products", {}).get(pid, {}).get("tick_size", 0.01)
                out[o["order_id"]] = float(round_quote(p, tick, o["side"])) if p > 0 else None
            return out
        except Exception:  # noqa: BLE001
            return {}

    def hedge(self, market, portfolio):
        try:
            self._update(market)
            closing = bool(market.get("closing"))
            cap = self.book_end if closing else self.book
            pos = portfolio.get("positions", {})
            trades = []
            for k in "AB":
                z = self.m[k] / SIG[k]
                tgt = max(-cap, min(cap, cap * z / self.sat))
                d = round(tgt - pos.get(k, 0.0))
                if d and (abs(d) >= self.band or closing):
                    trades.append((k, "BUY" if d > 0 else "SELL", float(abs(d))))
            c = pos.get("C", 0.0)          # flatten any accidental C inventory
            if abs(c) >= 1:
                trades.append(("C", "SELL" if c > 0 else "BUY", float(round(abs(c)))))
            return trades
        except Exception:  # noqa: BLE001
            return []

    def on_customer_result(self, result):
        pass
