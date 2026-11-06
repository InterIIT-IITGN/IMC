"""Rival: learns informed customer ids online (markout of their RFQs vs later fair), quotes them aggressively, others wide."""
from rfq.sdk import round_quote

VS = {"A": 1.0, "B": 0.62, "C": 1.18}


class Dealer:
    def __init__(self, wide=0.5, tight=-0.12, thr=1.5, horizon=2, hedge_band=25.0, min_n=6):
        self.wide, self.tight, self.thr, self.horizon, self.hedge_band, self.min_n = wide, tight, thr, horizon, hedge_band, min_n
        self.stat = {}           # cid -> [sum markout, sum sq, n]
        self.pending = []        # (interval, cid, sign, fair0, pid)
        self.iv = None
        self.seen = set()

    def _settle_pending(self, iv, fair):
        keep = []
        for (t, cid, s, f0, pid) in self.pending:
            if iv - t >= self.horizon:
                m = s * (fair[pid] - f0) / VS[pid]
                st = self.stat.setdefault(cid, [0.0, 0.0, 0])
                st[0] += m
                st[1] += m * m
                st[2] += 1
            else:
                keep.append((t, cid, s, f0, pid))
        self.pending = keep

    def _informed(self, cid):
        st = self.stat.get(cid)
        if not st or st[2] < self.min_n:
            return False
        n = st[2]
        mean = st[0] / n
        var = max(st[1] / n - mean * mean, 1e-9)
        return mean / (var / n) ** 0.5 > self.thr

    def quote(self, orders, market, portfolio):
        try:
            px = market["prices"]
            fair = {"A": px["A"], "B": px["B"], "C": px["A"] + px["B"]}
            iv = market.get("interval_id") or 0
            if iv != self.iv:
                self.iv = iv
                self._settle_pending(iv, fair)
            out = {}
            for o in orders:
                pid = o.get("product_id")
                if pid not in fair:
                    out[o["order_id"]] = None
                    continue
                buy = o["side"] == "BUY"
                oid = o["order_id"]
                if oid not in self.seen:
                    self.seen.add(oid)
                    self.pending.append((iv, o.get("customer_id"), 1.0 if buy else -1.0, fair[pid], pid))
                e = (self.tight if self._informed(o.get("customer_id")) else self.wide) * VS[pid]
                p = fair[pid] + e if buy else fair[pid] - e
                tick = market.get("products", {}).get(pid, {}).get("tick_size", 0.01)
                out[oid] = float(round_quote(p, tick, o["side"])) if p > 0 else None
            return out
        except Exception:  # noqa: BLE001
            return {}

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

    def on_customer_result(self, result):
        pass
