"""price_01_undercut: undercut the recent clearing level by one tick.

Price = the level_q-quantile of the last `window` observed clearing prices for this product and size
(offsets against the exchange price or the formula, whichever frame has less dispersion) minus
`undercut_ticks`. Our own wins count as the clearing level plus `probe_ticks`, so a win nudges us up and a
loss pulls us under the rival. Declines when that price is not at least the floor above reservation, or
is outside the customers' hidden-limit range. Falls back to v4 pricing until `min_samples` are seen.

Everything except the price choice is identical to kalp_r2_v4 (formula fair value, VPIN / flow-alpha /
per-customer toxicity, dead-zone product skew + factor skew, batch awareness, worst-case budget,
penalty guard only). See round2/candidates/price_README.md.
"""
from bisect import bisect_left, bisect_right
from collections import deque
import math

from rfq.sdk import round_quote

W = {"A": (1.0, 0.0), "B": (0.0, 1.0), "C": (2.0, 0.0), "D": (0.0, 2.0), "E": (2.0, 2.0)}
PRODUCTS = ("A", "B", "C", "D", "E")
NULL_ABS_IMB = math.sqrt(2 / math.pi)        # E|N(0,1)|: normalised imbalance of random flow
INF = float("inf")


def fair_values(prices):
    a, b = prices["A"], prices["B"]
    return {"A": a, "B": b, "C": 2 * a, "D": 2 * b, "E": 2 * a + 2 * b}


class Dealer:
    def __init__(self, total_intervals=20, sig_a=0.32, sig_b=0.197, horizon=10,
                 min_edge=0.012, kappa=0.4, kappa_factor=0.0, ramp=6, oversub=1.0,
                 dead_zone=0.5, gamma=5e-5, factor_mode="two", batch_iter=3, batch_mix=0.5, quad=False,
                 factor_hedge_band=None,
                 hidden_lo=0.03, hidden_hi=0.30, prior_n=12, prior_w=4.0, max_samples=160,
                 flow_alpha=True, flow_shrink=25.0, cust_score=True, cust_n0=8.0, cust_mult=1.0,
                 vpin_widen=0.5, vpin_decay=0.15, vpin_gate=1.15, gate_t=1.0, penalty_guard=True,
                 window=12, level_q=0.5, undercut_ticks=1, probe_ticks=2, min_samples=6):
        self.N = total_intervals
        self.sig = {"A": sig_a, "B": sig_b}                     # per-update move sd of the factors
        self.H = horizon                                        # markout horizon, updates
        self.min_edge = min_edge                                # per unit, x product vol (A units)
        self.kappa, self.kappa_f = kappa, kappa_factor          # skew strength (x product vol per full limit)
        self.ramp, self.oversub = ramp, oversub
        self.h_lo, self.h_hi = hidden_lo, hidden_hi
        self.prior_n, self.prior_w, self.max_samples = prior_n, prior_w, max_samples
        self.km_cache = {}
        self.flow_alpha, self.flow_shrink = flow_alpha, flow_shrink
        self.vpin_gate, self.gate_t = vpin_gate, gate_t
        self.cust_on, self.cust_n0, self.cust_mult = cust_score, cust_n0, cust_mult
        self.vpin_widen, self.vpin_decay = vpin_widen, vpin_decay
        self.penalty_guard = penalty_guard
        # product skew starts only past dead_zone x effective limit, so the product limits get used;
        # risk is controlled at factor level: reservation shift = gamma x factor exposure x factor
        # variance over the rest of the session (Avellaneda-Stoikov). factor_mode "one" applies it only
        # where it makes a quote more conservative (never gives edge away to unwind)
        self.dead_zone, self.gamma, self.factor_mode = dead_zone, gamma, factor_mode
        # batch awareness: all RFQs of an interval match at once, so price each against the exposure
        # expected after this match (current + batch_mix x expected fills), re-solved batch_iter times;
        # quad adds the variance a fill itself adds (0.5 gamma T sigma^2 w^2 q per unit)
        self.batch_iter, self.batch_mix, self.quad = batch_iter, batch_mix, quad
        # OFF by default (team rule: no hedging). If set, trade A / B on the exchange to keep each factor's
        # exposure within +-band. Exists only to measure what hedging would buy.
        self.factor_hedge_band = factor_hedge_band
        self.first_version = None

        self.hist = {}                      # price_version -> (A, B)
        self.last_version = 0
        self.interval = None
        self.orders = {}                    # order_id -> order (current and recent)
        self.mid_at = {}                    # order_id -> (exchange price, fair) at the latest quote
        self.my_quote = {}                  # order_id -> our latest price
        self.cur_ids = []
        self.pending = deque()              # (match_version, [(cid, product, side_sign, qty)], imb)
        self.cust = {}                      # customer_id -> [sum_z, n]
        self.reg = {"A": [0.0, 0.0], "B": [0.0, 0.0]}   # sum xy, sum xx (flow alpha regression)
        self.vpin = {"A": NULL_ABS_IMB, "B": NULL_ABS_IMB}
        self.imb = {"A": 0.0, "B": 0.0}
        # rival clearing offsets, per (product, size): deque of (offset vs mid, offset vs fair) in vol units
        self.rival = {}
        self.stats = {"won": 0, "lost": 0, "expired": 0}
        self.window, self.level_q, self.undercut_ticks = window, level_q, undercut_ticks
        self.probe_ticks, self.min_samples = probe_ticks, min_samples

    # ------------------------------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------------------------------
    def vol(self, k):
        wa, wb = W[k]
        return math.sqrt((wa * self.sig["A"]) ** 2 + (wb * self.sig["B"]) ** 2) / self.sig["A"]

    def sig_h(self, k):
        wa, wb = W[k]
        return math.sqrt(self.H * ((wa * self.sig["A"]) ** 2 + (wb * self.sig["B"]) ** 2))

    def limits(self, product, closing_cap):
        lo = product.get("interval_max_long", product.get("max_long"))
        so = product.get("interval_max_short", product.get("max_short"))
        el, es = product.get("max_long"), product.get("max_short")
        big = 1e9
        lo = big if lo is None else lo
        so = big if so is None else so
        el = lo if el is None else el
        es = so if es is None else es
        return (el, es) if closing_cap else (lo, so), (el, es), (lo, so)

    @staticmethod
    def _gate(x, x0, span=1.0):
        """0 below x0, rising linearly to 1 at x0 + span."""
        return min(1.0, max(0.0, (x - x0) / span))

    def eff_limit(self, iv, inter, end):
        """Skew reference: interval limit, tightening linearly to the end limit over the last `ramp` intervals."""
        start = self.N - self.ramp
        if iv <= start:
            return inter
        f = min(1.0, (iv - start) / max(1, self.ramp))
        return inter + f * (end - inter)

    # ------------------------------------------------------------------------------------------
    # learning
    # ------------------------------------------------------------------------------------------
    def _observe_prices(self, market):
        v = market.get("price_version", 0)
        p = market["prices"]
        if "A" in p and "B" in p:
            self.hist[v] = (p["A"], p["B"])
        self.last_version = max(self.last_version, v)
        # resolve markouts whose horizon has passed
        while self.pending and self.pending[0][0] + self.H <= self.last_version:
            mv, rfqs, imb = self.pending.popleft()
            a0 = self.hist.get(mv)
            a1 = self.hist.get(self.last_version)
            if a0 is None or a1 is None:
                continue
            f0 = fair_values({"A": a0[0], "B": a0[1]})
            f1 = fair_values({"A": a1[0], "B": a1[1]})
            for fac, i in (("A", 0), ("B", 1)):
                y = (a1[i] - a0[i]) / (self.sig[fac] * math.sqrt(self.H))
                x = imb[fac]
                self.reg[fac][0] += x * y
                self.reg[fac][1] += x * x
            for cid, k, s, q in rfqs:
                z = s * (f1[k] - f0[k]) / self.sig_h(k)
                c = self.cust.setdefault(cid, [0.0, 0])
                c[0] += z
                c[1] += 1
        if len(self.hist) > 400:
            for old in sorted(self.hist)[:-300]:
                del self.hist[old]

    def _new_interval(self, market, orders):
        iv = market.get("interval_id")
        if iv == self.interval:
            return
        # close the previous interval: its RFQs were matched at the version before this market
        if self.interval is not None and self.cur_ids:
            mv = market.get("price_version", self.last_version) - 1
            rfqs = []
            for oid in self.cur_ids:
                o = self.orders.get(oid)
                if o:
                    rfqs.append((o.get("customer_id"), o["product_id"], 1 if o["side"] == "BUY" else -1, o["quantity"]))
            self.pending.append((mv, rfqs, dict(self.imb)))
        self.interval = iv
        self.cur_ids = [o["order_id"] for o in orders]
        for o in orders:
            self.orders[o["order_id"]] = o
        if len(self.orders) > 600:
            keep = set(self.cur_ids)
            for oid in list(self.orders)[:-300]:
                if oid not in keep:
                    self.orders.pop(oid, None)
                    self.mid_at.pop(oid, None)
                    self.my_quote.pop(oid, None)
        # VPIN-style normalised imbalance of this interval's customer flow, per factor (+ = customers buy)
        for fac, i in (("A", 0), ("B", 1)):
            num = den = 0.0
            for o in orders:
                w = W.get(o["product_id"], (0.0, 0.0))[i]
                if w:
                    s = 1 if o["side"] == "BUY" else -1
                    num += s * o["quantity"] * w
                    den += (o["quantity"] * w) ** 2
            x = num / math.sqrt(den) if den > 0 else 0.0
            self.imb[fac] = x
            self.vpin[fac] = (1 - self.vpin_decay) * self.vpin[fac] + self.vpin_decay * abs(x)

    def on_customer_result(self, result):
        try:
            oid = result.get("order_id")
            o = self.orders.get(oid)
            expired = result.get("status") == "expired"
            if expired:
                self.stats["expired"] += 1
            elif result.get("traded"):
                self.stats["won"] += 1
            else:
                self.stats["lost"] += 1
            if not o or oid not in self.mid_at:
                return
            k = o["product_id"]
            mid, fair = self.mid_at[oid]
            v = self.vol(k)
            sgn = 1 if o["side"] == "BUY" else -1       # ask side: higher price = worse for the customer
            key = (k, int(o["quantity"]))
            dq = self.rival.setdefault(key, deque(maxlen=self.max_samples))
            if expired:
                # no rival quote was acceptable to the customer: no binding rival (an event at +inf)
                dq.append((INF, INF, False))
            else:
                price = result["price"]
                # if we won, the best rival was at least as bad as our price: right-censored there
                dq.append((sgn * (price - mid) / v, sgn * (price - fair) / v, bool(result.get("traded"))))
            self.km_cache.pop(key, None)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------------------------------
    # quoting
    # ------------------------------------------------------------------------------------------
    def _km(self, samples):
        """Weighted Kaplan-Meier survival of the best rival offset: returns (thresholds, S) with
        S[i] = P(rival offset > thresholds[i]); P(rival > x) = S at the last threshold <= x."""
        pts = sorted(samples)                    # (value, censored, weight)
        n = sum(w for _, _, w in pts)
        ts, ss = [], []
        surv = 1.0
        i = 0
        while i < len(pts):
            t = pts[i][0]
            d = c = 0.0
            while i < len(pts) and pts[i][0] == t:
                if pts[i][1]:
                    c += pts[i][2]
                else:
                    d += pts[i][2]
                i += 1
            if d > 0 and n > 0 and t < INF:
                surv *= max(0.0, 1.0 - d / n)
                ts.append(t)
                ss.append(surv)
            n -= d + c
        return ts, ss

    def _rival_model(self, k, q):
        key = (k, q)
        hit = self.km_cache.get(key)
        if hit:
            return hit
        dq = self.rival.get(key) or ()
        prior = []
        if self.prior_n > 1:
            w = self.prior_w / self.prior_n
            prior = [(-0.10 + 0.25 * i / (self.prior_n - 1), False, w) for i in range(self.prior_n)]
        frame = "mid"
        exact = [x for x in dq if not x[2] and x[0] < INF]
        if len(exact) >= 15:
            def var(v):
                m = sum(v) / len(v)
                return sum((x - m) ** 2 for x in v) / len(v)
            if var([x[1] for x in exact]) < var([x[0] for x in exact]):
                frame = "fair"
        j = 0 if frame == "mid" else 1
        samples = [(x[j], x[2], 1.0) for x in dq] + prior
        ts, ss = self._km(samples)
        self.km_cache[key] = (ts, ss, frame)
        return self.km_cache[key]

    def _p_hidden(self, off_abs):
        if off_abs <= self.h_lo:
            return 1.0
        if off_abs >= self.h_hi:
            return 0.0
        return (self.h_hi - off_abs) / (self.h_hi - self.h_lo)

    def _ev_best(self, o, r, floor_edge, mid, fair, tick):
        """v4's price: maximise (p - r) * P(win) for one RFQ, in our-favour sign convention."""
        k = o["product_id"]
        q = int(o["quantity"])
        v = self.vol(k)
        sgn = 1 if o["side"] == "BUY" else -1
        ts, ss, frame = self._rival_model(k, q)
        ref = mid if frame == "mid" else fair
        floor = r + sgn * floor_edge
        cands = {floor}
        for t in ts:
            cands.add(ref + sgn * t * v - sgn * tick)          # one tick better than that rival level
        for i in range(1, 10):                                 # points on the hidden-limit curve
            cands.add(mid + sgn * (self.h_lo + (self.h_hi - self.h_lo) * i / 10))
        best, best_ev, best_pw = None, 0.0, 0.0
        for p in cands:
            e = sgn * (p - r)
            if e < floor_edge - 1e-12:
                continue
            x = sgn * (p - ref) / v
            idx = bisect_right(ts, x + 1e-12) - 1
            beat = ss[idx] if idx >= 0 else 1.0                # P(best rival worse than x)
            pw = beat * self._p_hidden(sgn * (p - mid))
            ev = e * pw
            if ev > best_ev:
                best, best_ev, best_pw = p, ev, pw
        return best, best_ev, best_pw


    # ------------------------------------------------------------------------------------------
    # pricing-family helpers
    # ------------------------------------------------------------------------------------------
    def _pw(self, o, p, mid, fair, ts=None, ss=None, frame=None):
        """P(we win) at price p: P(best rival worse than us) x P(customer's hidden limit allows p)."""
        k = o["product_id"]
        q = int(o["quantity"])
        v = self.vol(k)
        sgn = 1 if o["side"] == "BUY" else -1
        if ts is None:
            ts, ss, frame = self._rival_model(k, q)
        ref = mid if frame == "mid" else fair
        x = sgn * (p - ref) / v
        idx = bisect_right(ts, x + 1e-12) - 1
        beat = ss[idx] if idx >= 0 else 1.0
        return beat * self._p_hidden(sgn * (p - mid))

    def _candidates(self, o, r, floor_edge, mid, fair, tick, ts, frame):
        """Price grid: the floor, one tick better than each learned rival level, the hidden-limit curve."""
        k = o["product_id"]
        v = self.vol(k)
        sgn = 1 if o["side"] == "BUY" else -1
        ref = mid if frame == "mid" else fair
        cands = {r + sgn * floor_edge}
        for t in ts:
            cands.add(ref + sgn * t * v - sgn * tick)
        for i in range(1, 10):
            cands.add(mid + sgn * (self.h_lo + (self.h_hi - self.h_lo) * i / 10))
        return cands

    def _quantile_price(self, o, r, floor_edge, mid, fair, tick, target, bias=0.0):
        """Most dealer-favourable price whose win probability is still >= target (a quantile of the
        learned rival distribution). Declines if even the tightest feasible price cannot get near target."""
        k = o["product_id"]
        q = int(o["quantity"])
        v = self.vol(k)
        sgn = 1 if o["side"] == "BUY" else -1
        ts, ss, frame = self._rival_model(k, q)
        best = fb = None
        best_e, fb_pw = -1.0, -1.0
        for p in self._candidates(o, r, floor_edge, mid, fair, tick, ts, frame):
            e = sgn * (p - r)
            if e < floor_edge - 1e-12:
                continue
            pw = self._pw(o, p, mid, fair, ts, ss, frame)
            if pw >= target - 1e-12 and e > best_e:
                best, best_e = p, e
            if pw > fb_pw:
                fb, fb_pw = p, pw
        if best is None:
            if fb is None or fb_pw < self.fallback_frac * target:
                return None, 0.0, 0.0
            best = fb
        p = best
        if bias:
            p2 = p - sgn * bias * v
            if sgn * (p2 - r) < floor_edge:
                p2 = r + sgn * floor_edge
            p = p2
        e = sgn * (p - r)
        pw = self._pw(o, p, mid, fair, ts, ss, frame)
        return p, e * pw, pw

    def _recent_level(self, k, q, frame, tick):
        dq = self.rival.get((k, q))
        if not dq:
            return None, 0
        j = 0 if frame == "mid" else 1
        v = self.vol(k)
        vals = []
        for x in list(dq)[-self.window:]:
            if x[j] >= INF:
                continue
            val = x[j]
            if x[2]:                                   # our own win: clearing level was our price; probe upward
                val += self.probe_ticks * tick / v
            vals.append(val)
        if not vals:
            return None, 0
        vals.sort()
        return vals[min(len(vals) - 1, int(self.level_q * len(vals)))], len(vals)

    def _best_price(self, o, r, floor_edge, mid, fair, tick):
        k = o["product_id"]
        q = int(o["quantity"])
        v = self.vol(k)
        sgn = 1 if o["side"] == "BUY" else -1
        ts, ss, frame = self._rival_model(k, q)
        level, n = self._recent_level(k, q, frame, tick)
        if level is None or n < self.min_samples:
            return self._ev_best(o, r, floor_edge, mid, fair, tick)
        ref = mid if frame == "mid" else fair
        p = ref + sgn * level * v - sgn * tick * self.undercut_ticks
        if sgn * (p - mid) >= self.h_hi - tick or sgn * (p - r) < floor_edge:
            return None, 0.0, 0.0
        pw = self._pw(o, p, mid, fair, ts, ss, frame)
        return p, sgn * (p - r) * pw, pw

    def quote(self, orders, market, portfolio):
        try:
            return self._quote(orders, market, portfolio)
        except Exception:  # noqa: BLE001
            return {}

    def _quote(self, orders, market, portfolio):
        self._observe_prices(market)
        self._new_interval(market, orders)
        prices = market["prices"]
        fair = fair_values(prices)
        products = market["products"]
        pos = portfolio.get("positions", {})
        iv = market.get("interval_id") or 1
        final = iv >= self.N

        # factor exposure and the variance it carries to settlement
        xa = sum(W[k][0] * pos.get(k, 0.0) for k in W)
        xb = sum(W[k][1] * pos.get(k, 0.0) for k in W)
        v_now = market.get("price_version", 1)
        if self.first_version is None:
            self.first_version = v_now
        t_rem = max(1.0, self.N * 10 + 4 - (v_now - self.first_version))
        risk_a = self.gamma * t_rem * self.sig["A"] ** 2 * xa
        risk_b = self.gamma * t_rem * self.sig["B"] ** 2 * xb

        # VPIN widening and flow alpha (per factor, in price units of the factor)
        widen = 1.0
        if self.vpin_widen:
            ex = max(0.0, max(self.vpin.values()) / NULL_ABS_IMB - 1.0)
            widen = 1.0 + self.vpin_widen * ex
        shift = {"A": 0.0, "B": 0.0}
        if self.flow_alpha:
            for fac in ("A", "B"):
                sxy, sxx = self.reg[fac]
                beta = sxy / (sxx + self.flow_shrink)
                if beta > 0:
                    # act only on evidence: the regression's t-stat (y is a unit-variance move under
                    # uninformed flow, so t = sxy / sqrt(sxx)) or a VPIN well above its random-flow level
                    t = sxy / math.sqrt(sxx) if sxx > 0 else 0.0
                    g = max(self._gate(t, self.gate_t),
                            self._gate(self.vpin[fac] / NULL_ABS_IMB, self.vpin_gate, 0.5))
                    shift[fac] = g * beta * self.imb[fac] * self.sig[fac] * math.sqrt(self.H)

        quad_unit = {k: 0.5 * self.gamma * t_rem * ((W[k][0] * self.sig["A"]) ** 2 + (W[k][1] * self.sig["B"]) ** 2)
                     for k in W} if self.quad else {k: 0.0 for k in W}
        xa0, xb0 = xa, xb
        for _ in range(max(1, self.batch_iter)):
            cand, exp_a, exp_b = self._price_batch(orders, market, prices, fair, products, pos, iv, final,
                                                   risk_a, risk_b, shift, widen, quad_unit, xa, xb)
            xa = xa0 + self.batch_mix * exp_a
            xb = xb0 + self.batch_mix * exp_b
            risk_a = self.gamma * t_rem * self.sig["A"] ** 2 * xa
            risk_b = self.gamma * t_rem * self.sig["B"] ** 2 * xb
        return self._allocate(cand, pos, products)

    def _price_batch(self, orders, market, prices, fair, products, pos, iv, final, risk_a, risk_b, shift,
                     widen, quad_unit, xa, xb):
        cand = []
        exp_a = exp_b = 0.0
        for o in orders:
            k = o["product_id"]
            if k not in fair or k not in products:
                continue
            prod = products[k]
            tick = prod.get("tick_size", 0.01)
            cap, end, inter = self.limits(prod, final)
            v = self.vol(k)
            p_k = pos.get(k, 0.0)
            # skew: positive skew lowers our reservation (we are long, want to sell)
            el = self.eff_limit(iv, inter[0] if p_k >= 0 else inter[1], end[0] if p_k >= 0 else end[1])
            u = p_k / max(1.0, el)
            excess = max(0.0, abs(u) - self.dead_zone) / max(1e-9, 1.0 - self.dead_zone)
            skew = self.kappa * v * self.sig["A"] * math.copysign(excess, u)
            sgn = 1 if o["side"] == "BUY" else -1
            fs = W[k][0] * risk_a + W[k][1] * risk_b
            if self.factor_mode == "two" or sgn * (-fs) > 0:
                skew += fs
            if self.kappa_f:
                # factor exposure as a share of the factor's interval capacity (A + 2C + 2E limits: 100+100+80)
                skew += self.kappa_f * self.sig["A"] * (W[k][0] * xa / 280.0 + W[k][1] * xb / 280.0) * 4
            tox = W[k][0] * shift["A"] + W[k][1] * shift["B"]
            if self.cust_on:
                c = self.cust.get(o.get("customer_id"))
                if c and c[1]:
                    score = c[0] / (c[1] + self.cust_n0)
                    if score > 0:
                        g = self._gate(c[0] / math.sqrt(c[1]), self.gate_t)
                        tox += g * sgn * score * self.sig_h(k) * self.cust_mult
            r = fair[k] + tox - skew + sgn * quad_unit[k] * o["quantity"]
            floor_edge = self.min_edge * v * self.sig["A"] / 0.32 * widen
            self.mid_at[o["order_id"]] = (prices[k], fair[k])
            p, ev, pw = self._best_price(o, r, floor_edge, prices[k], fair[k], tick)
            cand.append((ev * o["quantity"], o, p, cap))
            if p is not None and ev > 0:
                d = -sgn * o["quantity"] * pw                 # expected change of our position
                exp_a += d * W[k][0]
                exp_b += d * W[k][1]
        return cand, exp_a, exp_b

    def _allocate(self, cand, pos, products):
        # worst-case budget per product side, best expected profit first
        room = {}
        quotes = {}
        cand.sort(key=lambda c: -c[0])
        for ev, o, p, cap in cand:
            k = o["product_id"]
            oid = o["order_id"]
            if p is None or ev <= 0 or p <= 0:
                quotes[oid] = None
                continue
            buy_side = o["side"] == "SELL"          # customer sells -> we buy
            key = (k, buy_side)
            if key not in room:
                p_k = pos.get(k, 0.0)
                room[key] = (cap[0] - p_k) if buy_side else (cap[1] + p_k)
                room[key] *= self.oversub
            if o["quantity"] > room[key] + 1e-9:
                quotes[oid] = None
                continue
            room[key] -= o["quantity"]
            tick = products[k].get("tick_size", 0.01)
            quotes[oid] = round_quote(p, tick, o["side"])
        for oid, price in quotes.items():
            if price is not None:
                self.my_quote[oid] = price
            else:
                self.my_quote.pop(oid, None)
        return quotes

    # ------------------------------------------------------------------------------------------
    # no hedging: only the penalty guard
    # ------------------------------------------------------------------------------------------
    def _factor_hedge(self, market, portfolio):
        pos = portfolio.get("positions", {})
        out = []
        for fac, i in (("A", 0), ("B", 1)):
            x = sum(W[k][i] * pos.get(k, 0.0) for k in W)
            band = self.factor_hedge_band
            if abs(x) <= band:
                continue
            q = math.floor(abs(x) - band)
            prod = market["products"].get(fac, {})
            lim = prod.get("interval_max_long", prod.get("max_long")) or 1e9
            p_f = pos.get(fac, 0.0)
            if x > 0:
                q = min(q, max(0.0, lim + p_f))
                if q >= 1:
                    out.append((fac, "SELL", float(q)))
            else:
                q = min(q, max(0.0, lim - p_f))
                if q >= 1:
                    out.append((fac, "BUY", float(q)))
        return out

    def hedge(self, market, portfolio):
        try:
            self._observe_prices(market)
            if not self.penalty_guard:
                return []
            closing = bool(market.get("closing"))
            out = []
            if self.factor_hedge_band is not None and not closing:
                out += self._factor_hedge(market, portfolio)
            for k, p_k in portfolio.get("positions", {}).items():
                prod = market["products"].get(k)
                if not prod or not prod.get("tradable_against_exchange", True):
                    continue
                cap, end, inter = self.limits(prod, closing)
                lot = prod.get("lot_size", 1) or 1
                if p_k > cap[0]:
                    q = math.ceil((p_k - cap[0]) / lot - 1e-9) * lot
                    out.append((k, "SELL", float(q)))
                elif p_k < -cap[1]:
                    q = math.ceil((-cap[1] - p_k) / lot - 1e-9) * lot
                    out.append((k, "BUY", float(q)))
            return out
        except Exception:  # noqa: BLE001
            return []
