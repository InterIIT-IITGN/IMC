"""strategy_r5_v2 (team 3089, Round 5): alpha book + ALPHA-PRICED customer flow held as extra inventory.

Concept (round5/harsh/README.md has the evidence). Different from harsh_r5_v2 in how customer flow is treated:
1. Same signal truth as the data: expected move of each product = remaining customer-impact drift of its base legs
   (mapped through the resolved formula) - formula gap (AR(1) reversion). Positions: +-limit in the sign of the
   expected move with a fee/noise hysteresis (expected PnL is linear in each position, limits are per product).
2. Customer fills are NOT limited by the position limits, only checked at interval boundaries, and fills happen right
   after a boundary. A fill in the direction the alpha book already wants is therefore extra exposure we can hold for
   most of the next interval (trimmed back to the limit `trim_tick` price updates into the interval, before the next
   check). Every RFQ is priced at its value to us: units x (expected move over the hold, if aligned; the one-tick move
   and the fee to undo it, if not) + shadow prices for orders and notional. Dumb customers' RFQs are aligned with their
   own impact, so the bot wins them at positive expected PnL; smart ones are bought only as cheap points.
3. Winning-subsidy distribution learnt online per (price bucket, size); the bid is the quantile that maximises
   expected value. Spend cap on the pure-points part tied to gross PnL.

Standard library + numpy + rfq.sdk only, no file I/O, every method wrapped in try/except.
"""
import math
import re

import numpy as np

try:
    from rfq.sdk import round_quote
except Exception:  # pragma: no cover
    round_quote = None

# ---- embedded constants (train rows 0-1800 only; round5/harsh/build_constants.py) ----
#@@CONSTANTS@@

# customer impact prior (train fit, round5/harsh/flow_fit.py): +1 smart, -1 dumb
TYPE_PRIOR = {"TC8R": 1.0, "BL2Y": 1.0, "PG1H": 1.0, "YK3S": -1.0, "VN9G": -1.0, "MW1V": -1.0}
SIZE_IMPACT = {2.0: 0.05, 4.0: 0.17, 10.0: 0.35}     # total move of each leg, in leg tick sd, over the impact life
TICKS = 10


def _parse_rules(text):
    rules = {}
    for line in text.strip().splitlines():
        pid, _, r = line.partition("|")
        pid, r = pid.strip(), r.strip()
        if not pid:
            continue
        if r == "LAST_PRICE":
            rules[pid] = None
            continue
        legs, const, rnd = {}, 0.0, None
        m = re.search(r"rand\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)", r)
        if m:
            rnd = (float(m.group(1)), float(m.group(2)))
            r = r[:m.start()] + "0" + r[m.end():]
        s = r.replace(" ", "")
        for sign, term in re.findall(r"([+-]?)([^+-]+)", s):
            sg = -1.0 if sign == "-" else 1.0
            if "P" in term:
                if "*" in term:
                    a, b = term.split("*")
                    coef, p = (float(a), b) if "P" not in a else (float(b), a)
                else:
                    coef, p = 1.0, term
                legs[p] = legs.get(p, 0.0) + sg * coef
            elif term:
                const += sg * float(term)
        if rnd:
            const += 0.5 * (rnd[0] + rnd[1])
        rules[pid] = (legs, const)
    return rules


class Dealer:
    def __init__(self, k_flow=1.2, k_gap=1.0, impact_ticks=30, slow_ticks=60, prior_slow=40.0, th_fee=1.5, th_gap=0.25, th_base=0.3,
                 size_frac=1.0, learn=True, prior_n=6.0, quote_on=True, lam_o=70.0, lam_v_bps=40.0,
                 lam_min=0.0, lam_max_o=200.0, lam_max_bps=200.0, rank_margin=0.10, lam_step=0.15,
                 spend_frac=0.30, spend_floor=0.0, warmup_intervals=1, ignore_spender=1.5, quote_edge=0.0,
                 min_samples=15, close_gap_only=True, hold=True, trim_tick=7,
                 trim_tick_hi=6, pen_hi=50.0, hold_mult=1.0):
        self.k_flow, self.k_gap, self.T = float(k_flow), float(k_gap), float(impact_ticks)
        self.T2, self.prior_slow = float(slow_ticks), float(prior_slow)
        self.th_fee, self.th_gap, self.th_base, self.size_frac = th_fee, th_gap, th_base, size_frac
        self.learn, self.prior_n = learn, prior_n
        self.quote_on, self.lam_o, self.lam_v = quote_on, lam_o, lam_v_bps / 1e4
        self.lam_o0, self.lam_v0 = self.lam_o, self.lam_v
        self.lam_min, self.lam_max_o, self.lam_max_v = lam_min, lam_max_o, lam_max_bps / 1e4
        self.rank_margin, self.lam_step = rank_margin, lam_step
        self.spend_frac, self.spend_floor, self.warmup = spend_frac, spend_floor, warmup_intervals
        self.ignore_spender, self.quote_edge, self.min_samples = ignore_spender, quote_edge, min_samples
        self.close_gap_only = close_gap_only
        self.hold, self.trim_tick, self.trim_tick_hi, self.pen_hi, self.hold_mult = hold, trim_tick, trim_tick_hi, pen_hi, hold_mult
        self.iv_ver = None
        self.ok = False
        try:
            self._setup()
            self.ok = True
        except Exception:
            self.ok = False

    # ------------------------------------------------------------------ setup
    def _setup(self):
        rules = _parse_rules(RULES)
        self.ids = list(rules)
        self.n = len(self.ids)
        self.idx = {p: i for i, p in enumerate(self.ids)}
        self.base_ids = [p for p in self.ids if rules[p] is None]
        self.nb = len(self.base_ids)
        bpos = {p: k for k, p in enumerate(self.base_ids)}
        W = np.zeros((self.n, self.nb)); c = np.zeros(self.n)
        done = set()

        def res(p):
            i = self.idx[p]
            if p in done:
                return
            r = rules[p]
            if r is None:
                W[i, bpos[p]] = 1.0
            else:
                legs, const = r
                c[i] = const
                for q, w in legs.items():
                    res(q)
                    j = self.idx[q]
                    W[i] += w * W[j]
                    c[i] += w * c[j]
            done.add(p)
        for p in self.ids:
            res(p)
        self.W, self.c = W, c
        self.S = np.sign(W)
        self.bidx = np.array([self.idx[p] for p in self.base_ids])
        self.is_base = np.zeros(self.n, bool); self.is_base[self.bidx] = True
        self.sigb = np.array([SIGB.get(p, 0.3) for p in self.base_ids])
        self.var_b = self.sigb ** 2
        self.gsd = np.array([GAPSD.get(p, 0.0) for p in self.ids])
        self.sign = np.zeros(self.n)              # bang-bang state per product
        self.flow = []                            # [(t0, V (m x nb) per customer slot)]
        self.cust = {}                            # id -> slot
        self.m = 24
        self.w0 = np.zeros(self.m)
        self.A = np.diag(np.r_[np.full(self.m, self.prior_n), np.full(self.m, self.prior_slow)])
        self.bvec = np.zeros(2 * self.m)
        self.w = np.zeros(self.m)          # fast-kernel weight per customer slot
        self.w2 = np.zeros(self.m)         # slow-kernel weight per customer slot
        for c_, v in TYPE_PRIOR.items():
            self._slot(c_)
        self.seen = set()
        self.oside = {}
        self.last_px = None; self.last_ver = None
        self.px_hist = {}
        self.specs = None
        self.t = 0
        # customer side
        self.bins = np.array([4.5, 5.0, 5.5, 6.0, 6.5, 7.0, 7.5, 8.0, 8.5, 9.0, 10.0, 11.0])
        self.sub = {}                             # (bin, size) -> list of winning subsidy bps
        self.tally = {}                           # dealer -> [orders, notional, spend]
        self.me = None
        self.my_o = 0; self.my_n = 0.0; self.spend = 0.0
        self.interval = 0
        self.pnl = 0.0
        self.order_val = {}

    def _slot(self, cid):
        s = self.cust.get(cid)
        if s is None:
            if len(self.cust) >= self.m:
                return None
            s = len(self.cust); self.cust[cid] = s
            v = TYPE_PRIOR.get(cid, 0.0)
            self.w0[s] = v; self.bvec[s] = self.A[s, s] * v; self.w[s] = v
        return s

    def _specs(self, market):
        if self.specs is not None:
            return
        P = market.get("products") or {}
        g = lambda k, d: np.array([float(P.get(p, {}).get(k) if P.get(p, {}).get(k) is not None else d) for p in self.ids])
        self.fee = g("fee_per_unit", 0.01)
        self.tick = g("tick_size", 0.01)
        il = g("interval_max_long", 10); ish = g("interval_max_short", 10)
        el = g("max_long", 5); es = g("max_short", 5)
        self.L_int = np.floor(np.minimum(il, ish) * self.size_frac)
        self.L_end = np.minimum(el, es)
        self.int_long, self.int_short = il, ish
        self.pen = g("breach_penalty_per_unit", 1.0)
        self.specs = P

    # ------------------------------------------------------------------ signal
    def _prices(self, market):
        pr = market.get("prices") or {}
        x = np.array([float(pr.get(p, np.nan)) for p in self.ids])
        if self.last_px is not None:
            bad = ~np.isfinite(x)
            x[bad] = self.last_px[bad]
        return x

    def _register(self, orders, t0):
        """New RFQs of an interval: per-customer-slot base-drift vectors (price units, full impact life)."""
        V = None
        for o in orders:
            oid = o.get("order_id")
            if oid in self.seen:
                continue
            self.seen.add(oid)
            i = self.idx.get(o.get("product_id"))
            if i is None:
                continue
            s = self._slot(str(o.get("customer_id")))
            if s is None:
                continue
            g = SIZE_IMPACT.get(float(o.get("quantity", 0)), 0.17 * float(o.get("quantity", 4)) / 4.0)
            sd = 1.0 if o.get("side") == "BUY" else -1.0
            self.oside[oid] = sd
            if V is None:
                V = np.zeros((self.m, self.nb))
            V[s] += sd * g * self.S[i]
        if V is not None:
            self.flow.append([t0, V * self.sigb])
            if len(self.seen) > 4000:
                self.seen = set(); self.oside = {}

    def _learn(self, x_new):
        """Ridge RLS of the last tick's base moves on the per-slot drift rates that were active."""
        if self.last_px is None or not self.learn:
            return
        dt = 1.0
        y = (x_new[self.bidx] - self.last_px[self.bidx]) / self.sigb
        Z = np.zeros((self.nb, 2 * self.m))
        for t0, V in self.flow:
            age = self.t - 1 - t0
            if 0 <= age < self.T2:
                Vs = (V / self.sigb).T
                if age < self.T:
                    Z[:, :self.m] += Vs / self.T
                Z[:, self.m:] += Vs / self.T2
        if not Z.any():
            return
        self.A += Z.T @ Z
        self.bvec += Z.T @ y
        try:
            th = np.linalg.solve(self.A, self.bvec)
            self.w, self.w2 = th[:self.m], th[self.m:]
        except Exception:
            pass

    def _remaining(self):
        R = np.zeros(self.nb)
        keep = []
        for f in self.flow:
            t0, V = f
            age = self.t - t0
            if age < self.T2 + 5:
                rem = max(0.0, 1.0 - age / self.T); rem2 = max(0.0, 1.0 - age / self.T2)
                if rem > 0 or rem2 > 0:
                    R += rem * (self.w @ V) + rem2 * (self.w2 @ V)
                keep.append(f)
        self.flow = keep[-int(self.T2 / TICKS + 3):]
        return R

    def _alpha(self, x):
        fair = self.W @ x[self.bidx] + self.c
        gap = x - fair
        gap[self.is_base] = 0.0
        R = self._remaining()
        drift = self.W @ R
        return self.k_flow * drift - self.k_gap * gap, gap, drift

    # ------------------------------------------------------------------ API
    def on_market(self, market, portfolio, exchange=None):
        try:
            if not self.ok:
                return
            self._specs(market)
            k = int(market.get("interval_id") or 0)
            if k != self.interval:
                self.interval = k
                self.iv_ver = market.get("price_version")
                self._controller(portfolio)
        except Exception:
            pass

    def _tick(self, market):
        ver = market.get("price_version")
        if ver == self.last_ver:
            return self.last_px
        x = self._prices(market)
        self.t += 1
        self._learn(x)
        self.last_px = x; self.last_ver = ver
        self.px_hist[ver] = x
        if len(self.px_hist) > 30:
            for v in sorted(self.px_hist)[:-20]:
                self.px_hist.pop(v, None)
        return x

    def quote(self, orders, market, portfolio):
        out = {}
        try:
            if not self.ok:
                return out
            self._specs(market)
            x = self._tick(market)
            self._register(orders, self.t)
            if not self.quote_on or self.interval <= self.warmup:
                return out
            alpha, gap, drift = self._alpha(x)
            step1 = drift / self.T - 0.07 * gap          # expected move over the next tick
            h = self.trim_tick + 1
            moveh = self.k_flow * self.W @ self._remaining_window(1, h + 1) - (1 - 0.93 ** (h + 1)) * gap
            pos = portfolio.get("positions", {}) if portfolio else {}
            for o in orders:
                q = self._price_rfq(o, x, step1, pos, moveh)
                if q is not None:
                    out[o["order_id"]] = q
        except Exception:
            pass
        return out

    def _bucket(self, p, qty):
        b = int(np.searchsorted(self.bins, math.log(max(p, 1e-6))))
        return (b, int(qty))

    def _remaining_window(self, a, b):
        """Expected base drift between a and b ticks from now (linear impact profile)."""
        R = np.zeros(self.nb)
        for t0, V in self.flow:
            age = self.t - t0
            lo = min(max(age + a, 0.0), self.T); hi = min(max(age + b, 0.0), self.T)
            if hi > lo:
                R += (hi - lo) / self.T * (self.w @ V)
            lo = min(max(age + a, 0.0), self.T2); hi = min(max(age + b, 0.0), self.T2)
            if hi > lo:
                R += (hi - lo) / self.T2 * (self.w2 @ V)
        return R

    def _price_rfq(self, o, x, step1, pos, moveh):
        i = self.idx.get(o.get("product_id"))
        if i is None:
            return None
        P = x[i]; q = float(o.get("quantity", 0)); buy = o.get("side") == "BUY"
        if not (P > 0) or q <= 0:
            return None
        tick = self.tick[i]
        # rebalancing cost (fee) + the one-tick expected move against the inventory we take on
        dd = -1.0 if buy else 1.0                                     # our side: +1 we buy
        aligned = self.hold and self.sign[i] * dd > 0 and not self.is_base[i] or (self.hold and self.is_base[i] and self.sign[i] * dd > 0)
        if aligned:
            unit = self.hold_mult * dd * moveh[i] - self.fee[i]       # held to the trim, then undone at the fee
        else:
            unit = -self.fee[i] - max(0.0, -dd * step1[i])
        V = self.lam_o + self.lam_v * q * P + q * unit
        if V <= 0:
            return None
        b, sz = self._bucket(P, q)
        hist = list(self.sub.get((b, sz), ())[-400:])
        if len(hist) < self.min_samples:                              # thin cell: pool the neighbouring price buckets
            hist = hist + list(self.sub.get((b - 1, sz), ())[-200:]) + list(self.sub.get((b + 1, sz), ())[-200:])
        if len(hist) < self.min_samples:
            return None
        arr = np.sort(np.asarray(hist)) * P / 1e4                     # winning subsidy per unit (price units)
        best, best_s = 0.0, None
        n = len(arr)
        for pq in (0.15, 0.3, 0.45, 0.6, 0.75, 0.85, 0.93, 0.98):
            s = arr[min(n - 1, int(pq * n))] + tick
            ev = pq * (V - q * s)
            if ev > best:
                best, best_s = ev, s
        if best_s is None:
            return None
        price = P - best_s if buy else P + best_s
        if price <= tick:
            return None
        if round_quote:
            return round_quote(price, tick, "BUY" if buy else "SELL")
        return round(price / tick) * tick

    def hedge(self, market, portfolio):
        trades = []
        try:
            if not self.ok:
                return trades
            self._specs(market)
            x = self._tick(market)
            if "active_orders" in market and market.get("active_orders"):
                self._register(market["active_orders"], self.t)
            self.pnl = float(portfolio.get("pnl", 0.0)) if portfolio else 0.0
            alpha, gap, drift = self._alpha(x)
            closing = bool(market.get("closing"))
            th = self.th_fee * self.fee + self.th_gap * self.gsd
            thb = self.th_fee * self.fee + self.th_base * self.sigb_full()
            th = np.where(self.is_base, thb, th)
            if closing:
                # settlement: formula products settle at the formula (capture -gap), bases at the last price
                a = -gap if self.close_gap_only else alpha
                s = np.where(a > self.fee, 1.0, np.where(a < -self.fee, -1.0, self.sign))
                s[self.is_base] = self.sign[self.is_base]
                self.sign = s
                L = self.L_end
            else:
                self.sign = np.where(alpha > th, 1.0, np.where(alpha < -th, -1.0, self.sign))
                L = self.L_int
            target = self.sign * L
            pos = portfolio.get("positions", {}) if portfolio else {}
            cur = np.array([float(pos.get(p, 0.0)) for p in self.ids])
            if self.hold and not closing:
                try:
                    j = int(market.get("price_version")) - int(self.iv_ver)
                except Exception:
                    j = 99
                tt = np.where(self.pen > self.pen_hi, self.trim_tick_hi, self.trim_tick)
                keep = (j < tt) & (self.sign != 0) & (cur * self.sign > np.abs(target))
                target = np.where(keep, cur, target)
            d = np.round(target - cur)
            for i in np.nonzero(d)[0]:
                q = abs(float(d[i]))
                if q >= 1:
                    trades.append((self.ids[i], "BUY" if d[i] > 0 else "SELL", q))
        except Exception:
            return []
        return trades

    def sigb_full(self):
        v = np.zeros(self.n)
        v[self.bidx] = self.sigb
        return v

    # ------------------------------------------------------------------ customers
    def on_fill(self, fill, portfolio=None, exchange=None):
        try:
            if fill.get("source") == "customer" or fill.get("counterparty") == "customer":
                self.me = fill.get("dealer_id", self.me)
        except Exception:
            pass

    def on_customer_result(self, result):
        try:
            if not self.ok:
                return
            pid = result.get("product_id"); i = self.idx.get(pid)
            if i is None:
                return
            k = int(result.get("interval_id") or 0)
            ref = self.px_hist.get(k * TICKS)
            if ref is None:
                ref = self.last_px
            if ref is None:
                return
            P = float(ref[i]); q = float(result.get("quantity") or 0.0)
            if not result.get("winner"):
                # nobody quoted inside the customer's limit (>= 0.05 from the reference): a quote 0.04 inside wins
                if P > 0 and q > 0:
                    h = self.sub.setdefault(self._bucket(P, q), [])
                    h.append(-0.04 / P * 1e4)
                    if len(h) > 800:
                        del h[:400]
                return
            pr = float(result.get("price") or 0.0)
            if not (P > 0 and pr > 0 and q > 0):
                return
            # customer side is not in the result: the winner gave a price through the reference in the customer's
            # favour, so |ref - price| is the subsidy (prices above/below by more than a few % are ignored)
            sd = self.oside.get(result.get("order_id"))
            if sd is None:
                return
            s = (P - pr) if sd > 0 else (pr - P)
            if abs(s) / P > 0.2:
                return
            key = self._bucket(P, q)
            h = self.sub.setdefault(key, [])
            h.append(s / P * 1e4)
            if len(h) > 800:
                del h[:400]
            w = result.get("winner")
            if result.get("traded"):
                self.me = w
                self.my_o += 1; self.my_n += q * pr; self.spend += q * s
            else:
                t = self.tally.setdefault(w, [0, 0.0, 0.0])
                t[0] += 1; t[1] += q * pr; t[2] += q * s
        except Exception:
            pass

    def _controller(self, portfolio):
        """Once per interval. lam_o / lam_v are fixed shadow prices (price units per order and per unit of notional):
        an RFQ is bought only when its expected points value beats its expected subsidy. When we are already ahead of
        the best plausibly-eligible rival by the margin, the shadow price decays (no need to pay for a rank we hold);
        a hard spend cap tied to the alpha book's gross PnL is the backstop."""
        if not self.tally:
            return
        gross = self.pnl + self.spend
        cap = self.spend_frac * max(0.0, gross) + self.spend_floor
        live = [v for v in self.tally.values() if v[2] <= self.ignore_spender * max(gross, 1.0)]
        top_o = max([v[0] for v in live], default=0)
        top_n = max([v[1] for v in live], default=0.0)
        ahead_o = self.my_o > (1 + self.rank_margin) * top_o and self.interval > 10
        ahead_n = self.my_n > (1 + self.rank_margin) * top_n and self.interval > 10
        dn = math.exp(-self.lam_step)
        self.lam_o = self.lam_o * dn if ahead_o else self.lam_o0
        self.lam_v = self.lam_v * dn if ahead_n else self.lam_v0
        if self.spend > cap:
            self.lam_o = 0.0; self.lam_v = 0.0
