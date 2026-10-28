"""Round 3 port of kalp_harsh_r2_v1 (round3/arena/make_ports.py): legacy quoting + R3 chassis (see the end of the file)."""
"""Round 2: settlement-aware quotes and joint, factor-neutral basket arbitrage.

Self-contained Python 3.11 submission. No files, network, or future prices.
The quote learner is based on our team's kalp_r2_v7 censored-price model.
All quantities and limits are read from the live product specifications.

kalp_harsh_r2_v1 (was harsh_r2_v2): harsh_r2_v1 plus four experimental options, all off by default
(so the defaults reproduce v1 exactly):
  marginal      price a fill by its effect on the hedged book (hedge fees and
                arbitrage capacity), not only by its edge against fair value
  adaptive      when root volatility is high relative to the exchange gaps
                (a thin arbitrage cushion), stop buying flow below fair
  learn_limit   learn the customers' hidden price limit from public outcomes
  taper         shrink the arbitrage book to the settlement limits over the
                last `taper` intervals instead of all at once at the close
"""
from bisect import bisect_right
from collections import deque
import math
import zlib

import numpy as np

KEYS = ("A", "B", "C")
WEIGHTS = {"A": (1, 0), "B": (0, 1), "C": (1, 1)}
VOL = {"A": 1.0, "B": 0.62, "C": 1.18}
# Released-data scale: per-update log-return SD of A, B and the mean |gap|
# of a stationary AR(1) gap with SD ~0.11.
BASE_VOL = {"A": 0.0032, "B": 0.0039}
BASE_GAP = 0.11*math.sqrt(2/math.pi)
LIM_LO = np.arange(0.0, 0.155, 0.01)
LIM_HI = np.arange(0.05, 1.501, 0.025)


def fair_values(px):
    a, b = px["A"], px["B"]
    return {"A": a, "B": b, "C": a + b}


def bounds(spec, closing=False):
    hi, lo = spec.get("max_long"), spec.get("max_short")
    if not closing:
        hi = spec.get("interval_max_long", hi)
        lo = spec.get("interval_max_short", lo)
    return (float(hi) if hi is not None else 100.0,
            float(lo) if lo is not None else 100.0)


def tick_price(price, tick, side):
    # Prices are positive. The epsilon removes floating-point noise at exact
    # ticks; rounding the product avoids returning e.g. 199.99000000000001.
    n = math.ceil(price/tick-1e-9) if side == "BUY" else math.floor(price/tick+1e-9)
    return float(round(n*tick, 12))


class Dealer:
    def __init__(self, total_intervals=10, arb_fraction=1.0, hysteresis=3.0,
                 min_edge=0.0, order_bonus=0.1, notional_bonus=0.0,
                 quote_fraction=1.0, prior_weight=2.0, max_samples=180,
                 hidden_lo=0.03, hidden_hi=0.30, allocation="knapsack",
                 frame="auto", hedge=True, arb=True, fee_floor=0.0,
                 marginal=False, marg_h=1.0, adaptive=False, risk_lo=1.5,
                 risk_hi=2.5, guard_edge=0.02, learn_limit=False,
                 limit_min_obs=40, explore=0.0, explore_step=0.1, taper=0):
        self.N = int(total_intervals)
        self.arb_fraction = float(arb_fraction)
        self.hysteresis = float(hysteresis)
        self.min_edge = float(min_edge)
        self.order_bonus = float(order_bonus)
        self.notional_bonus = float(notional_bonus)
        self.quote_fraction = min(1.0, max(0.0, float(quote_fraction)))
        self.prior_weight = float(prior_weight)
        self.max_samples = int(max_samples)
        self.hidden_lo, self.hidden_hi = float(hidden_lo), float(hidden_hi)
        self.allocation, self.frame = allocation, frame
        self.hedge_on, self.arb_on = bool(hedge), bool(arb)
        self.fee_floor = float(fee_floor)
        self.marginal, self.marg_h = bool(marginal), float(marg_h)
        self.adaptive = bool(adaptive)
        self.risk_lo, self.risk_hi = float(risk_lo), float(risk_hi)
        self.guard_edge = float(guard_edge)
        self.learn_limit, self.limit_min_obs = bool(learn_limit), int(limit_min_obs)
        self.explore, self.explore_step = float(explore), float(explore_step)
        self.taper = int(taper)
        self.samples, self.models = {}, {}
        self.orders, self.references = {}, {}
        self.interval = None
        self.errors = 0
        self.last_target = {}
        # Per-interval effective settings (adaptive guard, learned limit).
        self.eff_bonus, self.eff_notional, self.eff_edge = order_bonus, notional_bonus, min_edge
        self.lim = (self.hidden_lo, self.hidden_hi)
        self.lim_obs = deque(maxlen=400)
        self.quoted = {}
        self.last_px, self.ret_sq, self.ret_n = None, {"A": 0.0, "B": 0.0}, 0
        self.gap_abs, self.gap_n = 0.0, 0
        self.risk = 1.0

    def _new_interval(self, orders, market):
        iv = market.get("interval_id", 1)
        if iv != self.interval:
            self.interval = iv
            # Result callbacks for the preceding interval arrive after new RFQs.
            active = {o["order_id"]: o for o in orders}
            for oid in list(self.orders):
                if self.orders[oid].get("expires_interval", iv-1) < iv-2:
                    self.orders.pop(oid, None)
                    self.references.pop(oid, None)
                    self.quoted.pop(oid, None)
            self.orders.update(active)
            if self.adaptive:
                self._update_guard()
            if self.learn_limit:
                self._fit_limit()

    def _observe(self, px):
        """Running estimates of root volatility and exchange-gap size."""
        if self.last_px is not None and px != self.last_px:
            for k in ("A", "B"):
                if px[k] > 0 and self.last_px[k] > 0:
                    self.ret_sq[k] += math.log(px[k]/self.last_px[k])**2
            self.ret_n += 1
            self.gap_abs += abs(px["C"]-px["A"]-px["B"])
            self.gap_n += 1
        self.last_px = dict(px)

    def _update_guard(self):
        if self.ret_n < 20:
            return
        vol = sum(math.sqrt(self.ret_sq[k]/self.ret_n)/BASE_VOL[k] for k in ("A", "B"))/2
        gap = max(1e-6, self.gap_abs/self.gap_n/BASE_GAP)
        self.risk = vol/gap
        f = min(1.0, max(0.0, (self.risk_hi-self.risk)/max(1e-9, self.risk_hi-self.risk_lo)))
        self.eff_bonus = self.order_bonus*f
        self.eff_notional = self.notional_bonus*f
        self.eff_edge = self.min_edge + (1-f)*self.guard_edge

    def _fit_limit(self):
        """MAP fit of a uniform hidden limit U(lo, hi) on absolute offsets from mid.

        A fill at offset o by anyone means the limit was >= o. An expiry of an
        RFQ we quoted at offset o means it was < o. A Gaussian prior around the
        configured range keeps the fit sane while data is thin.
        """
        if len(self.lim_obs) < self.limit_min_obs:
            return
        obs = np.array(self.lim_obs, dtype=float)
        o, acc = obs[:, 0][None, None, :], obs[:, 1][None, None, :] > 0.5
        lo, hi = LIM_LO[:, None, None], LIM_HI[None, :, None]
        width = np.maximum(hi-lo, 1e-9)
        p_acc = np.clip((hi-np.maximum(o, lo))/width, 0.0, 1.0)
        p = np.where(acc, p_acc, 1.0-p_acc)
        ll = np.log(np.maximum(p, 1e-6)).sum(axis=2)
        ll -= ((LIM_LO[:, None]-self.hidden_lo)/0.03)**2/2
        ll -= ((LIM_HI[None, :]-self.hidden_hi)/0.15)**2/2
        ll = np.where(LIM_HI[None, :] > LIM_LO[:, None]+0.02, ll, -np.inf)
        i, j = np.unravel_index(int(np.argmax(ll)), ll.shape)
        self.lim = (float(LIM_LO[i]), float(LIM_HI[j]))
        self.models.clear()

    def on_customer_result(self, result):
        try:
            oid = result.get("order_id")
            order, ref = self.orders.get(oid), self.references.get(oid)
            if not order or not ref:
                return
            k, q = order["product_id"], int(order["quantity"])
            s = 1 if order["side"] == "BUY" else -1
            mid, fair = ref
            # Only RFQs we quoted: whether we quote does not depend on the
            # customer's limit, so the sample is not selected on it.
            p = self.quoted.get(oid) if self.learn_limit else None
            if p is not None:
                if result.get("status") == "expired" or result.get("price") is None:
                    self.lim_obs.append((s*(p-mid), 0.0))
                else:
                    self.lim_obs.append((s*(float(result["price"])-mid), 1.0))
            # Expiration reveals a joint customer/rival constraint, not a rival
            # price at infinity. Do not invent a clearing price for it.
            if result.get("status") == "expired" or result.get("price") is None:
                return
            price = float(result["price"])
            sample = (s*(price-mid), s*(price-fair), bool(result.get("traded")))
            key = (k, q)
            self.samples.setdefault(key, deque(maxlen=self.max_samples)).append(sample)
            self.models.pop(key, None)
        except Exception:
            self.errors += 1

    def _model(self, k, q):
        key = (k, q)
        if key in self.models:
            return self.models[key]
        data = list(self.samples.get(key, ()))
        exact = [x for x in data if not x[2]]
        frame = self.frame
        if frame == "auto":
            frame = "fair"
            if len(exact) >= 8:
                n = len(exact)
                def variance(j):
                    avg = sum(x[j] for x in exact)/n
                    return sum((x[j]-avg)**2 for x in exact)/n
                if variance(0) < variance(1):
                    frame = "mid"
        j = 0 if frame == "mid" else 1
        v = VOL[k]
        events = [(x[j], x[2], 1.0) for x in data]
        events += [((-0.08 + 0.02*i)*v, False, self.prior_weight/12)
                   for i in range(12)]
        events.sort()
        risk = sum(x[2] for x in events)
        ts, survs, survival = [], [], 1.0
        i = 0
        while i < len(events):
            t, failures, censored = events[i][0], 0.0, 0.0
            while i < len(events) and events[i][0] == t:
                if events[i][1]:
                    censored += events[i][2]
                else:
                    failures += events[i][2]
                i += 1
            if failures and risk > 0:
                survival *= max(0.0, 1-failures/risk)
                ts.append(t)
                survs.append(survival)
            risk -= failures + censored
        model = (ts, survs, frame)
        self.models[key] = model
        return model

    def _price(self, order, mid, fair, spec, adj=0.0):
        """adj: value per unit of the fill's effect on the hedged book (<= 0
        when it costs hedge fees, > 0 when it does an arbitrage trade for us)."""
        k, q = order["product_id"], int(order["quantity"])
        s = 1 if order["side"] == "BUY" else -1
        tick = float(spec.get("tick_size", 0.01))
        ts, survs, frame = self._model(k, q)
        ref = mid if frame == "mid" else fair
        hlo, hhi = self.lim
        floor = self.eff_edge*VOL[k] + self.fee_floor*float(spec.get("fee_per_unit", 0.0))
        raw = [fair+s*floor, fair-s*adj+s*floor]
        raw += [ref+s*(t-tick) for t in ts]
        raw += [mid+s*(hlo+(hhi-hlo)*i/10)
                for i in range(1, 10)]
        bonus = self.eff_bonus/q + self.eff_notional*mid/1000
        best, value, probability = None, -1.0, 0.0
        # Many historical offsets map to the same live quote tick. Construct
        # the integer tick set first, preserving candidate priority at ties.
        ticks = {}
        for p in raw:
            if not math.isfinite(p) or p <= 0:
                continue
            n = math.ceil(p/tick-1e-9) if s > 0 else math.floor(p/tick+1e-9)
            ticks[n] = None
        for n in ticks:
            p = float(round(n*tick, 12))
            edge = s*(p-fair) + adj
            if edge < floor-1e-9:
                continue
            x = s*(p-ref)
            idx = bisect_right(ts, x+1e-10)-1
            beat = survs[idx] if idx >= 0 else 1.0
            off = s*(p-mid)
            accept = min(1.0, max(0.0, (hhi-off)/max(1e-9, hhi-hlo)))
            pw = beat*accept
            ev = (edge+bonus)*pw
            if ev > value:
                best, value, probability = p, ev, pw
        return best, value*q, probability

    def _book_value(self, market, pos):
        """Value of holding `pos` and then moving to the best neutral book,
        relative to marking every product at its settlement-formula fair."""
        px = market["prices"]
        _, value = self._solve(market, pos, self.marg_h)
        return value + sum((px[k]-f)*float(pos.get(k, 0.0))
                           for k, f in fair_values(px).items() if k in ("C", "D", "E"))

    def quote(self, orders, market, portfolio):
        out = {o["order_id"]: None for o in orders}
        try:
            self._new_interval(orders, market)
            if self.adaptive:
                self._observe(market["prices"])
            if (market.get("closing") or self.quote_fraction <= 0 or
                    portfolio.get("interval_id", self.interval) < self.interval):
                return out
            px, specs = market["prices"], market["products"]
            fair = fair_values(px)
            pos = portfolio.get("positions", {})
            planned = self._target(market, pos) if self.hedge_on else pos
            use_marginal = self.marginal and self.hedge_on and self.arb_on
            base = self._book_value(market, pos) if use_marginal else 0.0
            groups, price_cache = {}, {}
            for o in orders:
                k, oid = o["product_id"], o["order_id"]
                if k not in fair or k not in specs:
                    continue
                self.orders[oid] = o
                self.references[oid] = (px[k], fair[k])
                cache_key = (k, o["side"], o["quantity"])
                if cache_key not in price_cache:
                    adj = 0.0
                    if use_marginal:
                        q = int(o["quantity"])
                        s = 1 if o["side"] == "BUY" else -1
                        after = dict(pos)
                        after[k] = float(after.get(k, 0.0)) - s*q
                        adj = (self._book_value(market, after)-base)/q
                    price_cache[cache_key] = self._price(o, px[k], fair[k], specs[k], adj)
                p, ev, pw = price_cache[cache_key]
                if p is not None and ev > 0 and pw > 0:
                    groups.setdefault((k, o["side"]), []).append((o, p, ev))
            for (k, side), group in groups.items():
                hi, lo = bounds(specs[k])
                position = float(pos.get(k, 0.0))
                # quote() precedes hedge(). Every subset of fills must fit
                # before AND after that trade, including a previously issued
                # target which might still be in flight in the live runner.
                possible = (position, float(planned.get(k, position)),
                            float(self.last_target.get(k, position)))
                room = lo+min(possible) if side == "BUY" else hi-max(possible)
                budget = max(0, int(math.floor(room*self.quote_fraction+1e-8)))
                budget = min(budget, sum(int(o["quantity"]) for o, _, _ in group))
                if self.allocation == "greedy":
                    for o, p, ev in sorted(group, key=lambda x: -x[2]):
                        q = int(o["quantity"])
                        if q <= budget:
                            out[o["order_id"]] = p
                            budget -= q
                else:
                    # Exact 0/1 knapsack; an RFQ is indivisible. This preserves
                    # hard side budgets even if every quoted order fills.
                    dp = [(0.0, 0)]*(budget+1)
                    for i, (o, p, ev) in enumerate(group):
                        q = int(o["quantity"])
                        for b in range(budget, q-1, -1):
                            val = dp[b-q][0]+ev
                            if val > dp[b][0]:
                                dp[b] = (val, dp[b-q][1] | (1 << i))
                    mask = dp[budget][1]
                    for i, (o, p, ev) in enumerate(group):
                        if mask & (1 << i):
                            out[o["order_id"]] = p
            if self.learn_limit:
                # Probe above the current upper estimate on a few RFQs we
                # already quote; otherwise a wider true limit is never seen.
                hhi = self.lim[1]
                for o in orders:
                    oid, k = o["order_id"], o["product_id"]
                    if (out.get(oid) is not None and self.explore > 0 and
                            zlib.crc32(oid.encode()) % 1000 < self.explore*1000):
                        s = 1 if o["side"] == "BUY" else -1
                        p = tick_price(px[k]+s*(hhi+self.explore_step), float(specs[k].get("tick_size", 0.01)),
                                       o["side"])
                        out[oid] = max(out[oid], p) if s > 0 else min(out[oid], p)
                for oid, p in out.items():
                    self.quoted[oid] = p
            return out
        except Exception:
            self.errors += 1
            return {o["order_id"]: None for o in orders}

    def _target(self, market, pos):
        return self._solve(market, pos)[0]

    def _solve(self, market, pos, h=None, actual_cost=False):
        """R3: neutral gap arb, C against A + B (A = B = -C), with fees x hysteresis and the soft capacity charge.
        With the R3 chassis on, positions are relative to the trend book, so the target deviation is 0."""
        if getattr(self, "_r3_on", False):
            return ({k: 0.0 for k in KEYS}, 0.0)
        specs, px = market["products"], market["prices"]
        closing = bool(market.get("closing"))
        if not self.arb_on:
            return ({k: 0.0 for k in KEYS}, 0.0)
        caps = {}
        for k in KEYS:
            hi, lo = bounds(specs[k], closing)
            caps[k] = (int(math.floor(hi * self.arb_fraction)), int(math.floor(lo * self.arb_fraction)))
        fees = {k: float(specs[k].get("fee_per_unit", 0.0)) +
                   float(specs[k].get("fee_rate", 0.0)) * px[k] * float(specs[k].get("multiplier", 1.0))
                for k in KEYS}
        if h is None:
            h = 1.0 if closing or actual_cost else getattr(self, "hysteresis", 1.0)
        shadow = 0.0 if closing or actual_cost else getattr(self, "capacity_value", 0.0)
        reserve = getattr(self, "reserve_units", 0)
        soft = {k: (max(0, hi - reserve), max(0, lo - reserve)) for k, (hi, lo) in caps.items()}
        g = px["C"] - px["A"] - px["B"]
        lo_c = -min(caps["C"][1], caps["A"][0], caps["B"][0])
        hi_c = min(caps["C"][0], caps["A"][1], caps["B"][1])
        best_v, best_c = -float("inf"), 0
        for c in range(int(lo_c), int(hi_c) + 1):
            v = -g * c - h * fees["C"] * abs(c - pos.get("C", 0.0))
            v -= h * (fees["A"] * abs(-c - pos.get("A", 0.0)) + fees["B"] * abs(-c - pos.get("B", 0.0)))
            v -= shadow * (max(c - soft["C"][0], -c - soft["C"][1], 0) + max(-c - soft["A"][0], c - soft["A"][1], 0)
                           + max(-c - soft["B"][0], c - soft["B"][1], 0))
            if v > best_v + 1e-9:
                best_v, best_c = v, c
        target = {"A": float(-best_c), "B": float(-best_c), "C": float(best_c)}
        return (target, best_v)

    def hedge(self, market, portfolio):
        try:
            if not self.hedge_on:
                return []
            specs = market["products"]
            if not all(k in specs and k in market["prices"] and
                       specs[k].get("tradable_against_exchange", True) for k in KEYS):
                return self._guard(market, portfolio)
            # Targets use actual acknowledged portfolio positions, so rejects,
            # partial batches and reconnects cannot corrupt a virtual arb book.
            pos = portfolio.get("positions", {})
            target = self._target(market, pos)
            trades = []
            for k in KEYS:
                lot = float(specs[k].get("lot_size", 1) or 1)
                delta = float(target[k])-float(pos.get(k, 0.0))
                qty = math.floor(abs(delta)/lot+1e-9)*lot
                if qty > 0:
                    trades.append((k, "BUY" if delta > 0 else "SELL", float(qty)))
            self.last_target = dict(target)
            # Each security has an independent position limit. Reductions first
            # also makes the batch easier to inspect in the exchange audit log.
            trades.sort(key=lambda t: abs(target[t[0]])-abs(pos.get(t[0], 0.0)))
            return trades
        except Exception:
            self.errors += 1
            return self._guard(market, portfolio)

    def _guard(self, market, portfolio):
        out = []
        try:
            for k, pos in portfolio.get("positions", {}).items():
                spec = market.get("products", {}).get(k, {})
                if not spec.get("tradable_against_exchange", True):
                    continue
                hi, lo = bounds(spec, bool(market.get("closing")))
                lot = float(spec.get("lot_size", 1) or 1)
                excess = max(pos-hi, -lo-pos, 0.0)
                qty = math.ceil(excess/lot-1e-9)*lot
                if qty > 0:
                    out.append((k, "SELL" if pos > hi else "BUY", float(qty)))
        except Exception:
            self.errors += 1
        return out


# ==============================================================================================
# Round 3 chassis (appended by round3/arena/make_ports.py; the code above is the legacy bot, with
# its constants retuned for products A, B, C = A + B).
#
# The legacy bot keeps its quoting brain. The chassis owns the inventory:
#   * a trend book on the factors X_A = A + C and X_B = B + C (EWMA momentum + informed-flow tilt),
#     every fill hedged back to it, C gap arb, closing alignment (same as 3089_round3 / sayeed_r3_mm);
#   * the legacy quote() sees positions relative to the book target, so its inventory skew and limit
#     logic act on the deviation from the book, not on the book itself;
#   * the legacy quote() sees A, B, C shifted by drift_beta x the EWMA tick move (one tick of drift).
# ==============================================================================================
import math as _m

_R3_FACTOR = {"A": (1.0, 0.0), "B": (0.0, 1.0), "C": (1.0, 1.0)}
_R3_SIG = {"A": 0.00318, "B": 0.00399}
_R3_INFORMED = ("FK5S", "H3VN", "MR8Y")
_R3_LIMITS = {"A": (50.0, 100.0), "B": (50.0, 100.0), "C": (25.0, 50.0)}


class _R3Book:
    def __init__(self, mom_hl=20.0, mom_sat=0.05, flow_w=0.01, flow_lam=0.9, book=100.0, book_end=75.0, band=4.0,
                 c_cap=40.0, arb_thr=0.12, arb_size=20.0, informed=_R3_INFORMED):
        self.mom_sat, self.flow_w, self.flow_lam = mom_sat, flow_w, flow_lam
        self.book, self.book_end, self.band = book, book_end, band
        self.c_cap, self.arb_thr, self.arb_size = c_cap, arb_thr, arb_size
        self.informed = set(informed or ())
        self.lam = 0.5 ** (1.0 / mom_hl)
        self.m = {"A": 0.0, "B": 0.0}
        self.last, self.pv = {}, None
        self.flow, self.flow_iv, self.n_rfq, self.seen = {"A": 0.0, "B": 0.0}, None, 20.0, set()

    def update(self, market):
        pv = market.get("price_version")
        if pv is not None and pv == self.pv:
            return
        n = 1
        if isinstance(pv, int) and isinstance(self.pv, int) and pv > self.pv:
            n = min(pv - self.pv, 50)
        self.pv = pv
        px = market.get("prices", {})
        for k in "AB":
            p = px.get(k)
            if not p or p <= 0:
                continue
            lp = _m.log(p)
            if k in self.last:
                d = self.lam ** n
                self.m[k] = d * self.m[k] + (1 - d) * (lp - self.last[k]) / n
            self.last[k] = lp

    def see(self, orders, market):
        iv = market.get("interval_id")
        if iv != self.flow_iv:
            self.flow_iv = iv
            if orders:
                self.n_rfq = float(len(orders))
            for k in "AB":
                self.flow[k] *= self.flow_lam
        for o in orders:
            oid = o.get("order_id")
            if oid in self.seen:
                continue
            self.seen.add(oid)
            if o.get("customer_id") in self.informed:
                s = 1.0 if o.get("side") == "BUY" else -1.0
                fa, fb = _R3_FACTOR.get(o.get("product_id"), (0.0, 0.0))
                self.flow["A"] += s * fa
                self.flow["B"] += s * fb

    def factor_target(self, k, cap):
        f = self.m[k] / _R3_SIG[k] + self.flow_w * _m.sqrt(20.0 / max(1.0, self.n_rfq)) * self.flow[k]
        return max(-cap, min(cap, cap * f / self.mom_sat))

    def lim(self, market, k, closing):
        p = market.get("products", {}).get(k, {})
        if closing:
            return min(p.get("max_long", _R3_LIMITS[k][0]), p.get("max_short", _R3_LIMITS[k][0]))
        return min(p.get("interval_max_long", _R3_LIMITS[k][1]), p.get("interval_max_short", _R3_LIMITS[k][1]))

    def targets(self, market, pos):
        """Per-product targets {A, B, C} the hedge trades to."""
        closing = bool(market.get("closing"))
        px = market["prices"]
        gap = px["C"] - px["A"] - px["B"]
        cap = self.book_end if closing else self.book
        c = pos.get("C", 0.0)
        cap_c = self.lim(market, "C", closing) if closing else min(self.c_cap, self.lim(market, "C", closing))
        c_tgt = c
        if not closing and self.arb_thr is not None:
            if gap > self.arb_thr:
                c_tgt = min(c, -self.arb_size)
            elif gap < -self.arb_thr:
                c_tgt = max(c, self.arb_size)
        if closing:
            ta, tb = self.factor_target("A", cap), self.factor_target("B", cap)
            want = 0.0 if ta * tb <= 0 else _m.copysign(min(abs(ta), abs(tb)), ta)
            if abs(want - c) >= self.band:
                c_tgt = want
        c_tgt = float(round(max(-cap_c, min(cap_c, c_tgt))))
        out = {"C": c_tgt}
        for k in "AB":
            L = self.lim(market, k, closing)
            out[k] = float(round(max(-L, min(L, self.factor_target(k, cap) - c_tgt))))
        return out

    def hedge(self, market, portfolio):
        closing = bool(market.get("closing"))
        pos = {k: portfolio.get("positions", {}).get(k, 0.0) for k in "ABC"}
        tgt = self.targets(market, pos)
        trades = []
        dc = round(tgt["C"] - pos["C"])
        if dc:
            trades.append(("C", "BUY" if dc > 0 else "SELL", float(abs(dc))))
        for k in "AB":
            cur, L = pos[k], self.lim(market, k, closing)
            d = round(tgt[k] - cur)
            if d and (abs(d) >= self.band or abs(cur) > L or closing):
                trades.append((k, "BUY" if d > 0 else "SELL", float(abs(d))))
        return trades

    def relative(self, market, portfolio):
        """Portfolio with positions replaced by their deviation from the book's targets."""
        pos = {k: portfolio.get("positions", {}).get(k, 0.0) for k in "ABC"}
        try:
            tgt = self.targets(market, pos)
        except Exception:  # noqa: BLE001
            return portfolio
        out = dict(portfolio)
        out["positions"] = {k: pos[k] - tgt[k] for k in "ABC"}
        return out

    def shifted(self, market, beta):
        if not beta:
            return market
        px = dict(market.get("prices", {}))
        mu = {k: beta * self.m[k] * px[k] for k in "AB" if k in px}
        for k, v in mu.items():
            px[k] += v
        if "C" in px:
            px["C"] += sum(mu.values())
        out = dict(market)
        out["prices"] = px
        return out


_LegacyDealer = Dealer


class Dealer(_LegacyDealer):
    def __init__(self, r3_book=True, drift_beta=0.3, mom_hl=20.0, mom_sat=0.05, flow_w=0.01, book=100.0,
                 book_end=75.0, arb_thr=0.12, arb_size=20.0, **legacy):
        super().__init__(**legacy)
        self._r3_on, self._r3_beta = bool(r3_book), drift_beta
        self._r3 = _R3Book(mom_hl=mom_hl, mom_sat=mom_sat, flow_w=flow_w, book=book, book_end=book_end,
                           arb_thr=arb_thr, arb_size=arb_size)
        self._r3_mkt = None

    def _r3_view(self, market, portfolio):
        if not self._r3_on or not market or "prices" not in market:
            return market, portfolio
        try:
            self._r3.update(market)
            return self._r3.shifted(market, self._r3_beta), self._r3.relative(market, portfolio)
        except Exception:  # noqa: BLE001
            return market, portfolio

    def on_market(self, market, portfolio, exchange=None):
        self._r3_mkt = market
        if hasattr(_LegacyDealer, "on_market"):
            m, p = self._r3_view(market, portfolio)
            return _LegacyDealer.on_market(self, m, p, exchange)
        return None

    def quote(self, orders, market, portfolio):
        if self._r3_on:
            try:
                self._r3.update(market)
                self._r3.see(orders, market)
            except Exception:  # noqa: BLE001
                pass
        m, p = self._r3_view(market, portfolio)
        return _LegacyDealer.quote(self, orders, m, p)

    def on_fill(self, fill, portfolio, exchange=None):
        if hasattr(_LegacyDealer, "on_fill"):
            m = self._r3_mkt
            p = self._r3_view(m, portfolio)[1] if m else portfolio
            return _LegacyDealer.on_fill(self, fill, p, exchange)
        return None

    def hedge(self, market, portfolio):
        if not self._r3_on:
            return _LegacyDealer.hedge(self, market, portfolio)
        try:
            self._r3.update(market)
            self._r3_mkt = market
            return self._r3.hedge(market, portfolio)
        except Exception:  # noqa: BLE001
            return []
