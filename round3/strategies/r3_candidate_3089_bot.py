"""Round 3 dealer candidate.

Uses the team's single 20-tick EWMA as the main signal, with a small
RFQ-flow adjustment, size-aware quotes and factor-based hedging.

The C settlement-basis trade is off by default. The official simulator
and SDK still need to be tested before treating this as submission-ready.
"""

import math
from rfq.sdk import round_lot, round_quote

FACTOR = {"A": (1.0, 0.0), "B": (0.0, 1.0), "C": (1.0, 1.0)}
SIG = {"A": 0.00318, "B": 0.00399}
VOL_SCALE = {"A": 1.0, "B": 0.62, "C": 1.18}
INFORMED = ("FK5S", "H3VN", "MR8Y")

# Fallback limits, used only if the market data doesn't provide them.
DEFAULT_LIMITS = {
    "A": (50.0, 100.0),
    "B": (50.0, 100.0),
    "C": (25.0, 50.0),
}


def _clip(x, lo, hi):
    return max(lo, min(hi, x))


def _num(x, default=None):
    try:
        y = float(x)
        return y if math.isfinite(y) else default
    except Exception:
        return default


class Dealer:
    def __init__(
        self,
        mom_hl=20.0,
        mom_sat=0.05,
        flow_w=0.01,
        flow_lam=0.90,
        book=100.0,
        book_end=75.0,
        band=4.0,
        drift_beta=0.30,
        c_cap=40.0,
        c_skew=0.002,
        edge_safe=0.02,
        edge_small=-0.08,
        edge_big=-0.03,
        g0=0.70,
        pnl_full=60.0,
        pnl_stop=-140.0,
        adaptive=True,
        level0=1.0,
        step=0.10,
        margin=0.05,
        warmup=2,
        rival_budget=150.0,
        intervals=10,
        schedule="guarded",
        edge_lo=0.01,
        edge_hi=-0.06,
        order_hi=-0.30,
        arb_thr=None,
        arb_size=20.0,
        headroom=True,
        informed=INFORMED,
    ):
        self.mom_hl = max(1.0, float(mom_hl))
        self.mom_sat = max(1e-6, float(mom_sat))
        self.lam = 0.5 ** (1.0 / self.mom_hl)
        self.m = {"A": 0.0, "B": 0.0}
        self.last = {}
        self.last_px = None
        self.pv = None

        self.flow_w = float(flow_w)
        self.flow_lam = float(flow_lam)
        self.flow = {"A": 0.0, "B": 0.0}
        self.flow_iv = None
        self.n_rfq = 20.0
        self.informed = set(informed or ())
        self.seen = set()

        self.book = float(book)
        self.book_end = float(book_end)
        self.band = max(0.0, float(band))
        self.drift_beta = float(drift_beta)
        self.c_cap = float(c_cap)
        self.c_skew = float(c_skew)

        self.edge_safe = float(edge_safe)
        self.edge_small = float(edge_small)
        self.edge_big = float(edge_big)
        self.g0 = float(g0)
        self.pnl_full = max(1e-6, float(pnl_full))
        self.pnl_stop = min(-1e-6, float(pnl_stop))
        self.schedule = (
            schedule if schedule in ("guarded", "volume") else "guarded"
        )
        self.edge_lo = float(edge_lo)
        self.edge_hi = float(edge_hi)
        self.order_hi = float(order_hi)

        self.adaptive = bool(adaptive)
        self.level_ord = _clip(float(level0), 0.0, 1.0)
        self.level_not = _clip(float(level0), 0.0, 1.0)
        self.step = max(0.0, float(step))
        self.margin = max(0.0, float(margin))
        self.warmup = int(warmup)
        self.rival_budget = float(rival_budget)
        self.intervals = max(1, int(intervals))

        self.orders_by = {}
        self.notional_by = {}
        self.giveaway_by = {}
        self.fair_at = {}
        self.done_results = set()
        self.ctl_iv = None
        self.allowed_now = self.rival_budget

        # Disabled unless explicitly enabled for a separate experiment.
        self.arb_thr = (
            None if arb_thr is None else max(0.0, float(arb_thr))
        )
        self.arb_size = max(0.0, float(arb_size))
        self.headroom = bool(headroom)

        # The PnL guard only works when the runtime supplies a usable cash value.
        self.eq0 = None
        self.pnl_src = "unavailable"

    # Update momentum only when the market has moved to a new price version.
    def _update(self, market):
        pv = market.get("price_version")
        prices = market.get("prices", {}) or {}
        pa, pb = _num(prices.get("A")), _num(prices.get("B"))
        key = (pa, pb)

        if pv is not None and pv == self.pv:
            return
        if pv is None and self.last_px is not None and key == self.last_px:
            return

        n = 1
        if isinstance(pv, int) and isinstance(self.pv, int) and pv > self.pv:
            n = min(pv - self.pv, 50)

        self.pv = pv
        self.last_px = key

        for k, p in (("A", pa), ("B", pb)):
            if p is None or p <= 0:
                continue

            lp = math.log(p)
            if k in self.last:
                decay = self.lam ** n
                r = (lp - self.last[k]) / float(n)
                self.m[k] = decay * self.m[k] + (1.0 - decay) * r
            self.last[k] = lp

    def _see_orders(self, orders, market):
        iv = market.get("interval_id")

        if iv != self.flow_iv:
            self.flow_iv = iv
            if orders:
                self.n_rfq = float(max(1, len(orders)))
            for k in "AB":
                self.flow[k] *= self.flow_lam

        for o in orders or ():
            oid = o.get("order_id")
            if oid is None or oid in self.seen:
                continue

            self.seen.add(oid)
            if o.get("customer_id") not in self.informed:
                continue

            s = 1.0 if o.get("side") == "BUY" else -1.0
            fa, fb = FACTOR.get(o.get("product_id"), (0.0, 0.0))
            self.flow["A"] += s * fa
            self.flow["B"] += s * fb

    def _signal(self, k):
        return (
            self.m[k] / SIG[k]
            + self.flow_w
            * math.sqrt(20.0 / max(1.0, self.n_rfq))
            * self.flow[k]
        )

    def _target(self, k, cap):
        return cap * _clip(self._signal(k) / self.mom_sat, -1.0, 1.0)

    # Mark positions at the settlement values: C is worth A + B.
    def _mult(self, products, k):
        p = (products or {}).get(k) or {}
        m = _num(p.get("multiplier"), 1.0)
        return 1.0 if m is None or m == 0 else m

    def _mark(self, market, portfolio):
        prices = market.get("prices", {}) or {}
        products = market.get("products", {}) or {}
        pa, pb = _num(prices.get("A")), _num(prices.get("B"))

        if pa is None or pb is None:
            return None

        pos = portfolio.get("positions", {}) or {}
        ma, mb, mc = (self._mult(products, k) for k in "ABC")

        return (
            (_num(pos.get("A"), 0.0) or 0.0) * pa * ma
            + (_num(pos.get("B"), 0.0) or 0.0) * pb * mb
            + (_num(pos.get("C"), 0.0) or 0.0) * (pa + pb) * mc
        )

    def _pnl(self, market, portfolio):
        # Don't guess starting capital or undocumented portfolio fields.
        portfolio = portfolio or {}
        cash = _num(portfolio.get("cash"))
        mark = self._mark(market, portfolio)

        if cash is None or mark is None:
            self.pnl_src = "unavailable"
            return None

        equity = cash + mark
        if self.eq0 is None:
            self.eq0 = equity

        self.pnl_src = "cash+settlement_mark"
        return equity - self.eq0

    def _guard(self, market, portfolio):
        pnl = self._pnl(market, portfolio)

        # If we can't measure PnL, don't pay through fair to win trades.
        if pnl is None:
            return 0.0, None

        if pnl >= 0.0:
            g = self.g0 + (1.0 - self.g0) * _clip(
                pnl / self.pnl_full, 0.0, 1.0
            )
        else:
            g = self.g0 * _clip(
                1.0 - abs(pnl) / abs(self.pnl_stop), 0.0, 1.0
            )

        return _clip(g, 0.0, 1.0), pnl

    # Adjust the two competition targets independently.
    def _bump(self, level, ratio):
        if ratio < 1.0 + self.margin:
            return min(1.0, level + self.step)
        if ratio > 1.0 + 3.0 * self.margin:
            return max(0.0, level - self.step)
        return level

    def _control(self, iv):
        if iv == self.ctl_iv:
            return

        self.ctl_iv = iv
        ivn = _num(iv)
        if ivn is None:
            return

        self.allowed_now = self.rival_budget * min(
            1.0, max(0.0, ivn) / float(self.intervals)
        )

        if not self.adaptive or ivn <= self.warmup:
            return

        ids = set(self.orders_by) | set(self.notional_by)
        rivals = [
            k for k in ids
            if k != "us"
            and self.giveaway_by.get(k, 0.0) <= self.allowed_now
        ]

        if not rivals:
            self.level_ord = max(0.0, self.level_ord - self.step)
            self.level_not = max(0.0, self.level_not - self.step)
            return

        best_o = max(self.orders_by.get(k, 0) for k in rivals)
        best_n = max(self.notional_by.get(k, 0.0) for k in rivals)

        self.level_ord = self._bump(
            self.level_ord,
            self.orders_by.get("us", 0) / max(1, best_o),
        )
        self.level_not = self._bump(
            self.level_not,
            self.notional_by.get("us", 0.0) / max(1.0, best_n),
        )

    def _edge(self, pid, q, g):
        vol = VOL_SCALE[pid]

        if self.schedule == "volume":
            s_n = g * self.level_not
            s_o = g * self.level_ord
            return (
                (self.edge_lo + s_n * (self.edge_hi - self.edge_lo)) * vol
                + (s_o * self.order_hi) / q
            )

        # Small orders lean toward order count; large ones toward notional.
        w = _clip((q - 4.0) / 6.0, 0.0, 1.0)
        size_edge = self.edge_small * (1.0 - w) + self.edge_big * w
        s = (1.0 - w) * self.level_ord + w * self.level_not

        # g=0 or level=0 gives a positive edge instead of a giveaway.
        return (self.edge_safe + (g * s) * (size_edge - self.edge_safe)) * vol

    def on_customer_result(self, result):
        try:
            if not isinstance(result, dict):
                return

            oid = result.get("order_id")
            if oid is not None:
                if oid in self.done_results:
                    return
                self.done_results.add(oid)

            who = "us" if result.get("traded") else result.get("winner")
            price = _num(result.get("price"))
            info = self.fair_at.pop(oid, None)

            if not who or price is None:
                return

            q = _num(result.get("quantity"))
            if info is not None:
                buy, fair, quoted_q = info
                if q is None or q <= 0.0:
                    q = quoted_q

                paid = (fair - price) * q if buy else (price - fair) * q
                if who != "us":
                    self.giveaway_by[who] = (
                        self.giveaway_by.get(who, 0.0) + paid
                    )

            if q is None or q <= 0.0:
                return

            self.orders_by[who] = self.orders_by.get(who, 0) + 1
            self.notional_by[who] = (
                self.notional_by.get(who, 0.0) + q * price
            )

        except Exception:
            # A bad result should not crash the dealer.
            pass

    def _limits(self, k, market, closing):
        p = (market.get("products", {}) or {}).get(k, {}) or {}
        dflt = DEFAULT_LIMITS[k][0 if closing else 1]

        if closing:
            lo = _num(p.get("max_long"), dflt)
            sh = _num(p.get("max_short"), dflt)
        else:
            lo = _num(p.get("interval_max_long"), dflt)
            sh = _num(p.get("interval_max_short"), dflt)

        long_lim = dflt if lo is None else abs(lo)
        short_lim = dflt if sh is None else abs(sh)

        if k == "C" and not closing:
            long_lim = min(long_lim, self.c_cap)
            short_lim = min(short_lim, self.c_cap)

        return max(0.0, long_lim), max(0.0, short_lim)

    @staticmethod
    def _landing_safe(current, signed_delta, long_lim, short_lim):
        # Never make an existing breach worse or create a breach on the other side.
        tol = 1e-9
        landed = current + signed_delta

        if current > long_lim + tol:
            return landed < current - tol and landed >= -short_lim - tol

        if current < -short_lim - tol:
            return landed > current + tol and landed <= long_lim + tol

        return landed <= long_lim + tol and landed >= -short_lim - tol

    def _withdraw(self, orders):
        # Explicit None values withdraw known quotes.
        out = {}
        for o in orders or ():
            if isinstance(o, dict) and o.get("order_id") is not None:
                out[o["order_id"]] = None
        return out

    def quote(self, orders, market, portfolio):
        try:
            market = market or {}
            portfolio = portfolio or {}
            orders = list(orders or [])

            self._update(market)
            self._see_orders(orders, market)
            self._control(market.get("interval_id"))
            g, _pnl = self._guard(market, portfolio)

            prices = market.get("prices", {}) or {}
            products = market.get("products", {}) or {}
            pa, pb = _num(prices.get("A")), _num(prices.get("B"))

            if pa is None or pb is None or pa <= 0 or pb <= 0:
                return self._withdraw(orders)

            fair = {"A": pa, "B": pb, "C": pa + pb}
            mu = {
                "A": self.drift_beta * self.m["A"] * pa,
                "B": self.drift_beta * self.m["B"] * pb,
            }
            mu["C"] = mu["A"] + mu["B"]

            pos = portfolio.get("positions", {}) or {}
            held = {k: (_num(pos.get(k), 0.0) or 0.0) for k in "ABC"}
            closing = bool(market.get("closing"))
            lims = {k: self._limits(k, market, closing) for k in "ABC"}
            c_pos = held["C"]
            out = {}

            # RFQs are matched together, so reserve room for the whole batch.
            remaining = {}
            for pid in "ABC":
                long_lim, short_lim = lims[pid]
                remaining[(pid, "SELL")] = max(0.0, long_lim - held[pid])
                remaining[(pid, "BUY")] = max(0.0, held[pid] + short_lim)

            def sort_key(o):
                if not isinstance(o, dict):
                    return ("~", "~", float("inf"), "")

                q0 = _num(o.get("quantity"), float("inf"))
                if q0 is None or q0 <= 0.0:
                    q0 = float("inf")

                return (
                    str(o.get("product_id", "~")),
                    str(o.get("side", "~")),
                    q0,
                    str(o.get("order_id", "")),
                )

            # When capacity is tight, smaller RFQs get reserved first.
            for o in sorted(orders, key=sort_key):
                if not isinstance(o, dict):
                    continue

                oid = o.get("order_id")
                pid = o.get("product_id")
                side = o.get("side")

                if oid is None:
                    continue

                if pid not in fair or side not in ("BUY", "SELL"):
                    self.fair_at.pop(oid, None)
                    out[oid] = None
                    continue

                qty = _num(o.get("quantity"))
                if qty is None or qty <= 0.0:
                    self.fair_at.pop(oid, None)
                    out[oid] = None
                    continue

                if self.headroom and qty > remaining[(pid, side)] + 1e-9:
                    self.fair_at.pop(oid, None)
                    out[oid] = None
                    continue

                # Customer BUY means our ask; customer SELL means our bid.
                buy = side == "BUY"
                e = self._edge(pid, qty, g)
                ref = fair[pid] + mu[pid]

                if pid == "C":
                    ref -= self.c_skew * c_pos

                price = ref + e if buy else ref - e
                if not price > 0.0:
                    self.fair_at.pop(oid, None)
                    out[oid] = None
                    continue

                tick = _num((products.get(pid) or {}).get("tick_size"), 0.01) or 0.01
                out[oid] = float(round_quote(price, tick, side))
                self.fair_at[oid] = (buy, fair[pid], qty)

                if self.headroom:
                    remaining[(pid, side)] = max(
                        0.0, remaining[(pid, side)] - qty
                    )

            return out

        except Exception:
            return self._withdraw(orders)

    def _qty(self, quantity, k, products):
        lot = _num((products.get(k) or {}).get("lot_size"), 1.0) or 1.0
        if lot <= 0:
            lot = 1.0

        try:
            q = float(round_lot(max(0.0, quantity), lot))
        except Exception:
            q = float(round(max(0.0, quantity) / lot) * lot)

        # Avoid rounding a tiny adjustment up to a full lot.
        if quantity < 0.5 * lot:
            return 0.0

        return max(0.0, q)

    def hedge(self, market, portfolio):
        try:
            market = market or {}
            portfolio = portfolio or {}

            self._update(market)
            prices = market.get("prices", {}) or {}
            products = market.get("products", {}) or {}
            pa, pb = _num(prices.get("A")), _num(prices.get("B"))

            if pa is None or pb is None or pa <= 0 or pb <= 0:
                return []

            pc = _num(prices.get("C"))
            closing = bool(market.get("closing"))
            positions = portfolio.get("positions", {}) or {}
            pos = {
                k: (_num(positions.get(k), 0.0) or 0.0)
                for k in "ABC"
            }

            cap = self.book_end if closing else self.book
            lims = {k: self._limits(k, market, closing) for k in "ABC"}
            ta, tb = self._target("A", cap), self._target("B", cap)

            la_l, la_s = lims["A"]
            lb_l, lb_s = lims["B"]
            lc_l, lc_s = lims["C"]

            # Find a C position that leaves room for both factor targets.
            lo = max(-lc_s, ta - la_l, tb - lb_l)
            hi = min(lc_l, ta + la_s, tb + lb_s)

            if lo > hi:
                lo = hi = _clip(0.5 * (lo + hi), -lc_s, lc_l)

            c = pos["C"]
            pref = c

            if closing:
                # Use C for the common factor when both targets point the same way.
                common = 0.0
                if ta * tb > 0.0:
                    common_cap = lc_l if ta > 0.0 else lc_s
                    common = math.copysign(
                        min(abs(ta), abs(tb), common_cap), ta
                    )

                if abs(common - c) >= self.band:
                    pref = common

            elif self.arb_thr is not None and pc is not None:
                # Experimental only. Off by default until fees and turnover are tested.
                gap = pc - pa - pb
                if gap >= self.arb_thr:
                    pref = min(c, -self.arb_size)
                elif gap <= -self.arb_thr:
                    pref = max(c, self.arb_size)

            c_t = _clip(pref, lo, hi)
            trades = []
            c_after = c
            dc = self._qty(abs(c_t - c), "C", products)
            outside_c = c > lc_l + 1e-9 or c < -lc_s - 1e-9

            if dc > 0.0 and (
                abs(c_t - c) >= self.band or outside_c or closing
            ):
                signed_dc = dc if c_t > c else -dc

                if self._landing_safe(c, signed_dc, lc_l, lc_s):
                    trades.append((
                        "C",
                        "BUY" if signed_dc > 0 else "SELL",
                        float(dc),
                    ))
                    c_after = c + signed_dc

            for k, target, long_lim, short_lim in (
                ("A", ta, la_l, la_s),
                ("B", tb, lb_l, lb_s),
            ):
                cur = pos[k]
                want = _clip(
                    target - c_after, -short_lim, long_lim
                )
                d = want - cur
                q = self._qty(abs(d), k, products)
                outside = cur > long_lim + 1e-9 or cur < -short_lim - 1e-9

                if q <= 0.0 or not (
                    abs(d) >= self.band or outside or closing
                ):
                    continue

                signed_d = q if d > 0.0 else -q

                if self._landing_safe(cur, signed_d, long_lim, short_lim):
                    trades.append((
                        k,
                        "BUY" if signed_d > 0 else "SELL",
                        float(q),
                    ))

            return trades

        except Exception:
            return []