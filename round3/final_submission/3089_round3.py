"""Round 3: causal trend/flow book, three-leg capacity, and budgeted RFQ pricing.

Standalone submission: Python 3.11, standard library + rfq.sdk, no file I/O.
Only the published r3 training history informed constants; no test paths/labels.
The quote subsidy buys both filled orders and customer notional. Exchange trades
only contribute PnL. State is session-local, as the organiser restarts Dealer.
"""
import math
from rfq.sdk import round_quote

SIG = {"A": 0.00318, "B": 0.00399}
SCALE = {"A": 1.0, "B": 0.62, "C": 1.18}
LIMIT = {"A": 100.0, "B": 100.0, "C": 50.0}
INFORMED = ("FK5S", "H3VN", "MR8Y")


class Dealer:
    def __init__(self, mom_hl=35.0, mom_sat=0.025, flow_w=0.02,
                 flow_lam=0.9, book=1.0, c_book=1.0, band=4.0,
                 edge_small=-0.08, edge_big=-0.04, edge_safe=0.02,
                 g0=0.7, guard_full=80.0, drift_beta=0.3,
                 arb_thr=0.10, arb_size=20.0, c_skew=0.0,
                 adaptive=True, learn=True, subsidy_order=0.8,
                 subsidy_volume=0.08, level0=0.8, step=0.2,
                 informed=INFORMED, c_gap=0.0, separate=False):
        self.lam = 0.5 ** (1.0 / max(1.0, mom_hl))
        self.mom_sat, self.flow_w, self.flow_lam = mom_sat, flow_w, flow_lam
        self.book, self.c_book, self.band = book, c_book, band
        self.edge_small, self.edge_big, self.edge_safe = edge_small, edge_big, edge_safe
        self.g0, self.guard_full, self.drift_beta = g0, guard_full, drift_beta
        self.arb_thr, self.arb_size, self.c_skew, self.c_gap = arb_thr, arb_size, c_skew, c_gap
        self.adaptive, self.learn = adaptive, learn
        self.subsidy_order, self.subsidy_volume = subsidy_order, subsidy_volume
        self.level, self.step = level0, step
        self.level_v, self.separate = level0, separate
        self.informed = set(informed or ())
        self.m = {"A": 0.0, "B": 0.0}
        self.last, self.pv = {}, None
        self.flow = {"A": 0.0, "B": 0.0}
        self.flow_iv, self.n_rfq, self.seen = None, 50.0, set()
        self.orders_by, self.notional_by, self.giveaway_by = {}, {}, {}
        self.fair_at, self.clearing = {}, {}
        self.ctl_iv = None

    @staticmethod
    def _clip(x, lo, hi):
        return max(lo, min(hi, x))

    def _update(self, market):
        pv = market.get("price_version")
        if pv is not None and pv == self.pv:
            return
        n = max(1, min(50, pv - self.pv)) if isinstance(pv, int) and isinstance(self.pv, int) else 1
        self.pv = pv
        decay = self.lam ** n
        for k in "AB":
            p = market.get("prices", {}).get(k, 0.0)
            if p > 0 and math.isfinite(p):
                lp = math.log(p)
                if k in self.last:
                    self.m[k] = decay * self.m[k] + (1.0 - decay) * (lp - self.last[k]) / n
                self.last[k] = lp

    def _see_orders(self, orders, market):
        iv = market.get("interval_id")
        if iv != self.flow_iv:
            self.flow_iv = iv
            self.n_rfq = max(1, len(orders))
            for k in "AB":
                self.flow[k] *= self.flow_lam
            # At most one session's RFQs are retained; never grow across intervals.
            self.seen.clear()
        for o in orders:
            oid = o.get("order_id")
            if oid in self.seen:
                continue
            self.seen.add(oid)
            if o.get("customer_id") in self.informed:
                s = 1.0 if o.get("side") == "BUY" else -1.0
                pid = o.get("product_id")
                for k in "AB":
                    if pid == k or pid == "C":
                        self.flow[k] += s

    def _forecast(self):
        w = self.flow_w * math.sqrt(20.0 / self.n_rfq)
        return {k: self.m[k] / SIG[k] + w * self.flow[k] for k in "AB"}

    def _control(self, iv):
        if iv == self.ctl_iv:
            return
        self.ctl_iv = iv
        if not self.adaptive or not isinstance(iv, int) or iv < 3:
            return
        # Ignore only implausibly expensive rivals; customer edge alone is not
        # their complete PnL, since rivals may also run a strong exchange book.
        rivals = [k for k in self.orders_by if k != "us"
                  and self.giveaway_by.get(k, 0.0) < 400.0 * (iv - 1) / 10.0]
        if not rivals:
            self.level = max(0.0, self.level - self.step)
            self.level_v = max(0.0, self.level_v - self.step)
            return
        ro = max(self.orders_by[k] for k in rivals)
        rn = max(self.notional_by[k] for k in rivals)
        ratios = (self.orders_by.get("us", 0) / max(1, ro),
                  self.notional_by.get("us", 0.0) / max(1.0, rn))
        ratio = ratios[0] if self.separate else min(ratios)
        if ratio < 1.08:
            self.level = min(1.0, self.level + self.step)
        elif ratio > 1.3:
            self.level = max(0.0, self.level - self.step)
        if ratios[1] < 1.08:
            self.level_v = min(1.0, self.level_v + self.step)
        elif ratios[1] > 1.3:
            self.level_v = max(0.0, self.level_v - self.step)

    def on_customer_result(self, result):
        try:
            info = self.fair_at.pop(result.get("order_id"), None)
            who = "us" if result.get("traded") else result.get("winner")
            price = result.get("price")
            if not who or price is None:
                return
            q = float(result.get("quantity") or 0.0)
            self.orders_by[who] = self.orders_by.get(who, 0) + 1
            self.notional_by[who] = self.notional_by.get(who, 0.0) + q * price
            if info is not None and who != "us":
                buy, fair, bucket = info
                edge = price - fair if buy else fair - price
                self.giveaway_by[who] = self.giveaway_by.get(who, 0.0) - edge * q
                old, n = self.clearing.get(bucket, (edge, 0))
                self.clearing[bucket] = (0.7 * old + 0.3 * self._clip(edge, -0.6, 0.4), n + 1)
        except Exception:
            pass

    def quote(self, orders, market, portfolio):
        try:
            self._update(market)
            self._see_orders(orders, market)
            self._control(market.get("interval_id"))
            px = market["prices"]
            fair = {"A": px["A"], "B": px["B"], "C": px["A"] + px["B"]}
            mu = {k: self.drift_beta * self.m[k] * px[k] for k in "AB"}
            mu["C"] = mu["A"] + mu["B"]
            pos = portfolio.get("positions", {})
            pnl = float(portfolio.get("pnl", 0.0) or 0.0) - pos.get("C", 0.0) * (px["C"] - fair["C"])
            g = 1.0 if self.guard_full <= 0 else self._clip(self.g0 + (1 - self.g0) * pnl / self.guard_full, 0.0, 1.0)
            out = {}
            for o in orders:
                oid, k = o["order_id"], o.get("product_id")
                if k not in fair or o.get("side") not in ("BUY", "SELL"):
                    out[oid] = None
                    continue
                q = max(1.0, float(o.get("quantity") or 1.0))
                buy = o["side"] == "BUY"
                tick = market.get("products", {}).get(k, {}).get("tick_size", 0.01)
                bucket = (k, buy, q <= 4)
                target = self.edge_small if q <= 4 else self.edge_big
                edge = (self.edge_safe + g * (target - self.edge_safe)) * SCALE[k]
                if self.adaptive:
                    lv = self.level_v if self.separate else self.level
                    edge = self.edge_safe * SCALE[k] - g * (
                        self.level * self.subsidy_order / q + lv * self.subsidy_volume * fair[k] / 100.0)
                if self.learn and bucket in self.clearing:
                    learned, n = self.clearing[bucket]
                    if n >= 2:
                        edge = max(edge, min(self.edge_safe * SCALE[k], learned - tick))
                ref = fair[k] + mu[k]
                if k == "C":
                    ref -= self.c_skew * pos.get("C", 0.0)
                price = ref + edge if buy else ref - edge
                self.fair_at[oid] = (buy, fair[k], bucket)
                out[oid] = float(round_quote(price, tick, o["side"])) if price > 0 and math.isfinite(price) else None
            return out
        except Exception:
            return {}

    def hedge(self, market, portfolio):
        try:
            self._update(market)
            px, specs = market["prices"], market.get("products", {})
            pos = portfolio.get("positions", {})
            closing = bool(market.get("closing"))
            lo, hi = {}, {}
            for k in "ABC":
                p = specs.get(k, {})
                prefix = "" if closing else "interval_"
                fallback = LIMIT[k] / (2.0 if closing else 1.0)
                lo[k] = -float(p.get(prefix + "max_short", fallback))
                hi[k] = float(p.get(prefix + "max_long", fallback))
            f = self._forecast()
            native = {k: self._clip(f[k] / self.mom_sat, -1.0, 1.0) * self.book *
                      (hi[k] if f[k] >= 0 else -lo[k]) for k in "AB"}
            va, vb = px["A"] * SIG["A"], px["B"] * SIG["B"]
            fc = (va * f["A"] + vb * f["B"]) / max(1e-9, math.hypot(va, vb))
            gap = px["C"] - px["A"] - px["B"]
            fc -= self.c_gap * gap
            nc = self._clip(fc / self.mom_sat, -1.0, 1.0) * self.c_book * (hi["C"] if fc >= 0 else -lo["C"])
            factors = {k: native[k] + nc for k in "AB"}
            # C can be used as a hedged gap basket only within spare A/B
            # capacity. Preserve the desired factor book while harvesting it.
            c_lo = max(lo["C"], factors["A"] - hi["A"], factors["B"] - hi["B"])
            c_hi = min(hi["C"], factors["A"] - lo["A"], factors["B"] - lo["B"])
            ct = pos.get("C", 0.0)
            if closing:
                # All remaining C basis disappears at settlement.
                ct = c_lo if gap > 0.04 else c_hi if gap < -0.04 else self._clip(ct, c_lo, c_hi)
            elif self.arb_thr is not None:
                if gap > self.arb_thr:
                    ct = min(ct, -self.arb_size)
                elif gap < -self.arb_thr:
                    ct = max(ct, self.arb_size)
            ct = self._clip(ct, c_lo, c_hi)
            trades = []
            effective_c = float(pos.get("C", 0.0))
            for k in "CAB":
                p = specs.get(k, {})
                lot = float(p.get("lot_size", 1.0))
                want = ct if k == "C" else factors[k] - effective_c
                target = self._clip(want, lo[k], hi[k])
                # Round the target toward zero so asymmetric limits and
                # non-unit lots cannot be breached by nearest rounding.
                target = math.trunc(target / lot) * lot
                cur = float(pos.get(k, 0.0))
                d = round((target - cur) / lot) * lot
                threshold = self.band * (2.0 if k == "C" else 1.0)
                factor_clip = k == "C" and (cur < c_lo or cur > c_hi)
                if d and (abs(d) >= max(lot, threshold) or cur < lo[k] or cur > hi[k] or closing or factor_clip):
                    if p.get("tradable_against_exchange", True):
                        trades.append((k, "BUY" if d > 0 else "SELL", float(abs(d))))
                        if k == "C":
                            effective_c = target
            return trades
        except Exception:
            return []
