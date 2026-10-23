"""hyb_10_lowfee_hedger: v4 plus a light factor hedge, built to cost as little in fees as possible.

Exchange trading: YES (light factor hedge). Once per interval, right after the match's fills, look at the
factor exposures X_A = A + 2C + 2E and X_B = B + 2D + 2E. Only if |X| > hedge_band, trade it back to
hedge_target, in the cheapest instrument:
  - E first when X_A and X_B have the same sign (one E unit removes 2 of each for 0.03: 0.0075 per
    factor unit, the cheapest route and the fewest limit units);
  - otherwise C (for A-factor) and D (for B-factor): 2 factor units per unit traded, so half the limit
    use of trading A or B for the same 0.01 per factor unit;
  - A / B only for what is left or when the others have no room.
Every trade is clipped to the interval limits (no rejections). gamma (v4's factor skew) is lower
because the hedge, not the skew, carries the tail.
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


class _V4:
    def __init__(self, total_intervals=20, sig_a=0.32, sig_b=0.197, horizon=10,
                 min_edge=0.02, kappa=0.4, kappa_factor=0.0, ramp=6, oversub=1.0,
                 dead_zone=0.5, gamma=5e-5, factor_mode="two", batch_iter=3, batch_mix=0.5, quad=False,
                 factor_hedge_band=None,
                 hidden_lo=0.03, hidden_hi=0.30, prior_n=12, prior_w=4.0, max_samples=160,
                 flow_alpha=True, flow_shrink=25.0, cust_score=True, cust_n0=8.0, cust_mult=1.0,
                 vpin_widen=0.5, vpin_decay=0.15, vpin_gate=1.15, gate_t=1.0, penalty_guard=True):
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
        self.skip = set()                   # products we decline to quote (set by subclasses)
        self._theta = 1.0                   # win-probability exponent in the price objective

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

    def _best_price(self, o, r, floor_edge, mid, fair, tick):
        """Price maximising (p - r) * P(win) for one RFQ, in our-favour sign convention."""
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
            ev = e * (pw ** self._theta)
            if ev > best_ev:
                best, best_ev, best_pw = p, ev, pw
        return best, best_ev, best_pw

    def _pre_price(self, k, o, floor_edge, v):
        """Hook: per-RFQ minimum edge (called before pricing)."""
        return floor_edge

    def _reserve(self, k, o, r, fair, v):
        """Hook: per-RFQ reservation price."""
        return r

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
            if k in self.skip:
                cand.append((0.0, o, None, cap))
                continue
            floor_edge = self._pre_price(k, o, floor_edge, v)
            r = self._reserve(k, o, r, fair[k], v)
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


class Dealer(_V4):
    def __init__(self, total_intervals=20,
                 sig_a=0.32,
                 sig_b=0.197,
                 horizon=10,
                 min_edge=0.02,
                 kappa=0.4,
                 kappa_factor=0.0,
                 ramp=6,
                 oversub=1.0,
                 dead_zone=0.5,
                 gamma=2e-05,
                 factor_mode='two',
                 batch_iter=3,
                 batch_mix=0.5,
                 quad=False,
                 factor_hedge_band=None,
                 hidden_lo=0.03,
                 hidden_hi=0.3,
                 prior_n=12,
                 prior_w=4.0,
                 max_samples=160,
                 flow_alpha=True,
                 flow_shrink=25.0,
                 cust_score=True,
                 cust_n0=8.0,
                 cust_mult=1.0,
                 vpin_widen=0.5,
                 vpin_decay=0.15,
                 vpin_gate=1.15,
                 gate_t=1.0,
                 penalty_guard=True,
                 hedge_band=70.0,
                 hedge_target=25.0):
        _V4.__init__(self, total_intervals=total_intervals, sig_a=sig_a, sig_b=sig_b, horizon=horizon, min_edge=min_edge, kappa=kappa, kappa_factor=kappa_factor, ramp=ramp, oversub=oversub, dead_zone=dead_zone, gamma=gamma, factor_mode=factor_mode, batch_iter=batch_iter, batch_mix=batch_mix, quad=quad, factor_hedge_band=factor_hedge_band, hidden_lo=hidden_lo, hidden_hi=hidden_hi, prior_n=prior_n, prior_w=prior_w, max_samples=max_samples, flow_alpha=flow_alpha, flow_shrink=flow_shrink, cust_score=cust_score, cust_n0=cust_n0, cust_mult=cust_mult, vpin_widen=vpin_widen, vpin_decay=vpin_decay, vpin_gate=vpin_gate, gate_t=gate_t, penalty_guard=penalty_guard)
        self.hedge_band, self.hedge_target = hedge_band, hedge_target
        self._last_hedge_iv = None
        self.hedge_units = 0.0

    def _room(self, pos, products, k, side, closing):
        prod = products.get(k, {})
        cap, end, inter = self.limits(prod, closing)
        p = pos.get(k, 0.0)
        return max(0.0, (cap[0] - p) if side == "BUY" else (cap[1] + p))

    def _factor_trades(self, market, pos, closing):
        products = market["products"]
        xa = sum(W[k][0] * pos.get(k, 0.0) for k in W)
        xb = sum(W[k][1] * pos.get(k, 0.0) for k in W)
        ra = (abs(xa) - self.hedge_target) if abs(xa) > self.hedge_band else 0.0
        rb = (abs(xb) - self.hedge_target) if abs(xb) > self.hedge_band else 0.0
        if ra <= 0 and rb <= 0:
            return []
        sa = -1 if xa > 0 else 1           # trade direction that removes exposure (+1 BUY)
        sb = -1 if xb > 0 else 1
        out = []

        def trade(k, sign, q):
            side = "BUY" if sign > 0 else "SELL"
            q = math.floor(min(q, self._room(pos, products, k, side, closing)))
            if q >= 1:
                out.append((k, side, float(q)))
                pos[k] = pos.get(k, 0.0) + sign * q
                self.hedge_units += q
            return max(0, q)

        if ra > 0 and rb > 0 and sa == sb:
            q = trade("E", sa, min(ra, rb) / 2.0)
            ra -= 2 * q
            rb -= 2 * q
        for fac, r, s, big, small in (("A", ra, sa, "C", "A"), ("B", rb, sb, "D", "B")):
            if r < 1:
                continue
            q = trade(big, s, r / 2.0)
            r -= 2 * q
            if r >= 1:
                trade(small, s, r)
        return out

    def hedge(self, market, portfolio):
        try:
            self._observe_prices(market)
            closing = bool(market.get("closing"))
            pos = dict(portfolio.get("positions", {}))
            iv = market.get("interval_id")
            out = []
            if not closing and iv != self._last_hedge_iv:
                self._last_hedge_iv = iv
                out += self._factor_trades(market, pos, closing)
            if self.penalty_guard:
                for k, p_k in pos.items():
                    prod = market["products"].get(k)
                    if not prod or not prod.get("tradable_against_exchange", True):
                        continue
                    cap, end, inter = self.limits(prod, closing)
                    lot = prod.get("lot_size", 1) or 1
                    if p_k > cap[0]:
                        out.append((k, "SELL", float(math.ceil((p_k - cap[0]) / lot - 1e-9) * lot)))
                    elif p_k < -cap[1]:
                        out.append((k, "BUY", float(math.ceil((-cap[1] - p_k) / lot - 1e-9) * lot)))
            return out
        except Exception:  # noqa: BLE001
            return []
