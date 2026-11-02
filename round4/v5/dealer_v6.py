"""iit_3089 Round 4 dealer (V6): V5.1 gap book + Harsh v1's flow engine with exchange-referenced quotes.

Built by round4/v5/build.py: MODEL = published settlement rules (compiled) + statistics of the TRAINING rows
0..1800 only. Runtime imports: math, numpy, rfq.sdk. No file, network or persistent state.

Book (from V5.1): every formula product's exchange price = its own formula on its direct parents' exchange prices
(rand() at its mean) + a local residual that reverts (AR(1), phi ~0.93); expected moves follow from the residuals,
re-estimated online (a regime guard stops intraday reversion bets when the session's gaps stop reverting); a
smart / dumb customer-impact forecast; executable-lot optimiser inside the live limits, near risk-neutral sizing.

Quotes (Harsh v1's engine, `round4/strategies/harsh_r4_v1.py`, used with permission of the team): a learned
clearing-price regression per bucket and per product, a per-order cash subsidy plus a volatility-scaled subsidy funded
by a share of the marked PnL, allocation of the budget to the RFQs with the best order + notional value per unit of
cost, and a rank controller against the best rival's public order / notional tallies. Reference price = the exchange
price (exchange_weight 1): a fill is traded back on the exchange, so that is its cost basis.
"""
import math

import numpy as np
from rfq.sdk import round_quote

MODEL = None  # injected by round4/v5/build.py


class Dealer:
    def __init__(self, risk=1e-6, horizon=12., shock_weight=.05, closing_risk=10., capacity=1., band=1.,
                 sweeps=3, online=True, prior_ticks=300., demean=True, demean_ticks=400., phi_floor=.3,
                 impact=.06, impact_tau=25., flow_derived=.5, break_lo=.96, break_hi=.99, break_ticks=100.,
                 closing_hold=1., earned_weight=.5, reserve_sd=1.,
                 subsidy_order=0., subsidy_volume=.4, spend_fraction=.4, seed_budget=0., learn=True,
                 exchange_weight=1., rank_target=1.10, normalized=True, subsidy_cash=8., auction=True,
                 auction_pad=1., allocate=True, local=True, volume_priority=3.):
        m = MODEL
        self.ids = tuple(m["ids"]); self.n = len(self.ids)
        self.index = {k: i for i, k in enumerate(self.ids)}
        n = self.n
        self.A = np.zeros((n, n))
        for i, ps in enumerate(m["parents"]):
            for j, v in ps:
                self.A[i, j] = v
        self.M = np.linalg.inv(np.eye(n) - self.A)          # p = M (roots, const + residual)
        self.cl = np.array(m["const"], dtype=float)
        self.W = np.zeros((n, 30)); self.N = np.zeros((n, 30))
        for i, row in enumerate(m["W"]):
            for j, v in row: self.W[i, j] = v
        for i, row in enumerate(m["N"]):
            for j, v in row: self.N[i, j] = v
        self.c = np.array(m["c"], dtype=float)
        self.sig = np.array(m["sigma"], dtype=float)
        self.phi0 = np.ones(n); self.phi0[30:] = m["phi"]
        self.lvar = np.full(n, 1e-4); self.lvar[30:] = m["loc_var"]
        self.tvar = np.array(m["tot_var"], dtype=float)
        self.types = {k: (1 if v == "smart" else -1 if v == "dumb" else 0) for k, v in m["types"].items()}
        self.phi_med = float(np.median(self.phi0[30:]))
        # parameters
        self.risk = max(1e-9, float(risk)); self.h = max(1., float(horizon))
        self.shock_weight = max(0., float(shock_weight)); self.closing_risk = max(0., float(closing_risk))
        self.capacity = min(1., max(0., float(capacity))); self.band = max(0., float(band))
        self.sweeps = max(1, min(10, int(sweeps)))
        self.online = bool(online); self.prior_ticks = max(1., float(prior_ticks))
        self.demean = bool(demean); self.demean_ticks = max(1., float(demean_ticks))
        self.phi_floor = float(phi_floor)
        self.closing_hold = float(closing_hold)
        self.earned_weight = min(1., max(0., float(earned_weight))); self.reserve_sd = max(0., float(reserve_sd))
        # Harsh v1 flow engine parameters
        self.subsidy_order = float(subsidy_order); self.subsidy_volume = float(subsidy_volume)
        self.spend_fraction = max(0., float(spend_fraction)); self.seed_budget = max(0., float(seed_budget))
        self.learn = bool(learn); self.exchange_weight = min(1., max(0., float(exchange_weight)))
        self.rank_target = float(rank_target); self.normalized = bool(normalized)
        self.subsidy_cash = max(0., float(subsidy_cash)); self.auction = bool(auction)
        self.auction_pad = max(0., float(auction_pad)); self.allocate = bool(allocate); self.local = bool(local)
        self.volume_priority = max(0., float(volume_priority))
        self.impact = max(0., float(impact)); self.tau = max(1., float(impact_tau)); self.flow_derived = min(1., max(0., float(flow_derived)))
        self.pend = np.zeros(30); self.seen = set(); self.seen_prev = set()
        self.break_lo = float(break_lo); self.break_hi = max(self.break_lo + 1e-6, float(break_hi))
        self.break_ticks = max(1., float(break_ticks)); self.broken = 0.
        # state
        self.pv = None; self.p = None; self.vol = None; self.a1_prev = None; self.last_pos = None
        self.mult_prev = None; self.earned = 0.; self.e = np.zeros(n); self.prev_e = None
        self.sxy = np.zeros(n); self.sxx = np.zeros(n); self.se = np.zeros(n); self.ne = 0
        self.dxy = 0.; self.dxx = 0.; self.prev_x = None; self.w_dm = 0.
        self.phi = self.phi0.copy()
        self.spec_key = None; self.target = None
        self.info = {}; self.iv = None
        self.wins = {}; self.notionals = {}; self.spent = 0.
        self.auction_stats = {}; self.clearing = {}; self.local_quotes = {}
        self.level = .65; self.control_iv = None; self.behind = True; self.order_ratio = 1.; self.volume_ratio = 1.

    # ------------------------------------------------------------------ market state
    def _specs(self, market):
        specs = market.get("products", {}) or {}
        if specs is self.spec_key or specs == self.spec_key:
            return
        self.spec_key = specs
        n = self.n

        def arr(name, default):
            return np.array([float((specs.get(k, {}) or {}).get(name, default) or 0.) for k in self.ids])
        self.ehi = arr("max_long", 0.); self.elo = -arr("max_short", 0.)
        self.hi = arr("interval_max_long", 0.); self.lo = -arr("interval_max_short", 0.)
        for i, k in enumerate(self.ids):
            s = specs.get(k, {}) or {}
            if s.get("interval_max_long") is None: self.hi[i] = self.ehi[i]
            if s.get("interval_max_short") is None: self.lo[i] = self.elo[i]
        self.lots = np.maximum(1e-8, arr("lot_size", 1.)); self.ticks = np.maximum(1e-8, arr("tick_size", .01))
        self.mult = np.maximum(1e-8, arr("multiplier", 1.))
        self.ffee = arr("fee_per_unit", 0.); self.rfee = arr("fee_rate", 0.)
        self.tradable = np.array([bool((specs.get(k, {}) or {}).get("tradable_against_exchange", False)) for k in self.ids])
        self.target = None

    def _observe(self, market):
        px = market.get("prices", {}) or {}
        vals = [px.get(k) for k in self.ids]
        if any(v is None or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0 for v in vals):
            return False
        self._specs(market)
        p = np.asarray(vals, dtype=float)
        pv = market.get("price_version")
        if self.p is None or pv != self.pv or not np.array_equal(p, self.p):
            gap_versions = (pv - self.pv) if isinstance(pv, int) and isinstance(self.pv, int) else 1
            self.p = p; self.pv = pv
            e = p - self.A @ p - self.cl
            e[:30] = 0.
            x = e - self.se / max(1, self.ne)               # residual around its running session mean
            if self.online and self.prev_e is not None and gap_versions == 1:
                self.sxy += self.prev_e * e; self.sxx += self.prev_e * self.prev_e
                if self.prev_x is not None and self.ne > 20:
                    self.dxy += float(np.dot(self.prev_x[30:], x[30:])); self.dxx += float(np.dot(self.prev_x[30:], self.prev_x[30:]))
            self.prev_x = x
            if gap_versions >= 1:
                self.pend *= math.exp(-min(100, gap_versions) / self.tau)
            if self.a1_prev is not None and self.last_pos is not None and gap_versions >= 1:
                self.earned += float(np.dot(self.last_pos * self.mult_prev, self.a1_prev))
            self.prev_e = e; self.e = e
            self.se += e; self.ne += 1
            self._update_phi()
            self.fair = self.W @ p[:30] + self.c
            self.sd = p[:30] * self.sig
            self.load = self.W * self.sd
            self.vol = np.maximum(.01, np.linalg.norm(self.load, axis=1))
            self.a1_prev = self._move(1.)
            self.mult_prev = getattr(self, "mult", None)
        self.fees = self.ffee + self.rfee * self.p * self.mult
        if self.mult_prev is None:
            self.mult_prev = self.mult
        return True

    def _update_phi(self):
        if not self.online or self.ne < 5:
            return
        # pooled reversion speed of the live session, then per product shrunk toward (train phi + pooled shift)
        k = self.prior_ticks
        pooled = float(self.sxy[30:].sum() / max(1e-12, self.sxx[30:].sum())) if self.sxx[30:].sum() > 0 else self.phi_med
        wt = min(1., self.ne / k)
        prior = np.clip(self.phi0 + wt * (pooled - self.phi_med), self.phi_floor, .9995)
        v = self.lvar
        phi = (self.sxy + k * v * prior) / (self.sxx + k * v)
        self.phi = np.clip(phi, self.phi_floor, .9995)
        self.phi[:30] = 1.
        # regime guard on the residuals around their session means: they revert (~0.93) in training and around a
        # persistent offset; they do not when the gaps random-walk. 0 = normal, 1 = gaps have stopped reverting.
        pd = self.dxy / self.dxx if self.dxx > 0 else self.phi_med
        g = min(1., max(0., (pd - self.break_lo) / (self.break_hi - self.break_lo)))
        self.broken = g * min(1., self.ne / self.break_ticks)
        # remove a persistent session offset only while the residuals revert around it (a walking gap closes in full
        # at settlement, so its running mean must not be subtracted)
        self.w_dm = 1. - g

    def _resid(self):
        """Local residuals used for forecasting; a persistent session offset is removed when demean is on."""
        if not self.demean or self.w_dm <= 0:
            return self.e
        return self.e - self.w_dm * self.se / (self.ne + self.demean_ticks)

    def _flow(self, orders):
        """Smart / dumb RFQs (published labels) push their product's formula value their way / against them; the
        expected move is spread over the base legs by variance share and realised over ~impact_tau ticks."""
        if not self.impact:
            return
        for o in orders:
            oid = o.get("order_id")
            if oid is None or oid in self.seen or oid in self.seen_prev:
                continue
            self.seen.add(oid)
            typ = self.types.get(o.get("customer_id"), 0)
            i = self.index.get(o.get("product_id"))
            if not typ or i is None or o.get("side") not in ("BUY", "SELL"):
                continue
            w = self.W[i]
            var = w * w * self.sd * self.sd
            tot = float(var.sum())
            if tot <= 0:
                continue
            sd_int = math.sqrt(10. * tot)
            sgn = (1. if o["side"] == "BUY" else -1.) * typ
            # leg k moves by share_k / w_k of the product's move (w_k * move_k sums to the product move)
            share = np.where(np.abs(w) > 1e-12, var / tot / np.where(np.abs(w) > 1e-12, w, 1.), 0.)
            self.pend += sgn * self.impact * (1. - self.broken) * sd_int * share

    def _impact_move(self, h):
        f = self.pend * (1. - math.exp(-h / self.tau))
        out = self.flow_derived * (self.W @ f)
        out[:30] = f
        return out

    def _move(self, h, book=False):
        """Expected exchange-price move of every product over h ticks: residual reversion + customer impact
        (for the book, impact on the formula products is weighted by flow_derived; quotes see the full move)."""
        m = self.M @ ((self.phi ** h - 1.) * self._resid())
        if self.impact:
            m = m + (self._impact_move(h) if book else self.W @ (self.pend * (1. - math.exp(-h / self.tau))))
        return m

    def _alpha(self, h, closing):
        """Expected price change per unit of each product (position value) over h ticks, or to settlement."""
        e = self._resid()
        if closing:
            # settlement = formula: the whole residual chain closes; a persistent part (demeaned out) does not
            out = -(self.M @ e) * self.closing_hold
            if self.impact:
                out = out + self._impact_move(h)
            return out
        return self._move(h, book=True)

    # ------------------------------------------------------------------ book
    def _optimise(self, market, pos):
        closing = bool(market.get("closing"))
        lo = self.elo.copy() if closing else self.lo * self.capacity
        hi = self.ehi.copy() if closing else self.hi * self.capacity
        fz = ~self.tradable
        lo[fz] = pos[fz]; hi[fz] = pos[fz]
        h = 2. if closing else self.h
        alpha = self._alpha(h, closing) * self.mult
        F = np.concatenate((math.sqrt(h) * self.load, math.sqrt(1. if closing else self.shock_weight) * self.N), axis=1)
        F = F * self.mult[:, None]
        cov = F @ F.T
        cov.flat[::self.n + 1] += np.maximum(.0025, self.tvar * (1. if closing else .2)) * self.mult ** 2
        r = cov * self.risk * (self.closing_risk if closing else 1.)
        diag = np.maximum(np.diag(r), 1e-12)
        q = np.clip(pos, lo, hi)
        grad = alpha - r @ q
        for _ in range(self.sweeps):
            for i in range(self.n):
                if fz[i]:
                    continue
                centre = q[i] + grad[i] / diag[i]
                d = centre - pos[i]
                want = pos[i] + math.copysign(max(0., abs(d) - self.fees[i] / diag[i]), d)
                want = min(hi[i], max(lo[i], want))
                a = math.floor(want / self.lots[i] + 1e-9) * self.lots[i]
                best = q[i]; gain = 0.
                for trial in (a, a + self.lots[i]):
                    if trial < lo[i] - 1e-8 or trial > hi[i] + 1e-8:
                        continue
                    mv = trial - q[i]
                    val = grad[i] * mv - .5 * diag[i] * mv * mv - self.fees[i] * (abs(trial - pos[i]) - abs(q[i] - pos[i]))
                    if val > gain + 1e-9:
                        gain = val; best = trial
                ch = best - q[i]
                if ch:
                    q[i] = best; grad -= ch * r[:, i]
        return q, lo, hi

    def hedge(self, market, portfolio):
        try:
            if not self._observe(market):
                return self._flatten(market, portfolio)
            pos = self._position(portfolio)
            self.last_pos = pos
            target, lo, hi = self._optimise(market, pos)
            self.target = target
            closing = bool(market.get("closing"))
            trades = []
            for i, k in enumerate(self.ids):
                if not self.tradable[i]:
                    continue
                d = target[i] - pos[i]
                qty = math.floor((abs(d) + 1e-8) / self.lots[i]) * self.lots[i]
                breach = pos[i] > hi[i] + 1e-8 or pos[i] < lo[i] - 1e-8
                if qty and (closing or breach or qty >= max(self.lots[i], self.band)):
                    pri = (2 if breach else 1 if abs(target[i]) < abs(pos[i]) else 0, qty * self.p[i])
                    trades.append((pri, (k, "BUY" if d > 0 else "SELL", float(qty))))
            trades.sort(key=lambda t: t[0], reverse=True)
            return [t[1] for t in trades[:200]]
        except Exception:
            try:
                return self._flatten(market, portfolio)
            except Exception:
                return []

    def _position(self, portfolio):
        pos = (portfolio or {}).get("positions", {}) or {}
        return np.array([float(pos.get(k, 0.) or 0.) for k in self.ids])

    @staticmethod
    def _flatten(market, portfolio):
        out = []
        for k, p in ((portfolio or {}).get("positions", {}) or {}).items():
            s = (market.get("products", {}) or {}).get(k, {}) or {}
            if not s.get("tradable_against_exchange", False) or not isinstance(p, (int, float)) or not math.isfinite(p):
                continue
            lot = float(s.get("lot_size", 1.) or 1.)
            q = math.floor((abs(p) + 1e-8) / lot) * lot
            if q:
                out.append((k, "SELL" if p > 0 else "BUY", q))
        return out[:200]

    # ------------------------------------------------------------------ quotes (Harsh v1 engine)
    def quote(self, orders, market, portfolio):
        out = {o["order_id"]: None for o in orders if isinstance(o, dict) and "order_id" in o}
        try:
            if not self._observe(market):
                return out
            iv = market.get("interval_id", 0)
            if iv != self.iv:
                self.iv = iv
                self.seen_prev = self.seen; self.seen = set()
                self.info = {k: v for k, v in self.info.items() if v[-1] == iv or (isinstance(iv, int) and v[-1] == iv - 1)}
            self._flow(orders)
            rivals = [k for k in self.wins if k != "us"]
            if self.control_iv != iv:
                self.control_iv = iv
                if rivals:
                    bo = max(1, max(self.wins[k] for k in rivals))
                    bv = max(1., max(self.notionals.get(k, 0.) for k in rivals))
                    self.order_ratio = self.wins.get("us", 0) / bo
                    self.volume_ratio = self.notionals.get("us", 0.) / bv
                    ratio = min(self.order_ratio, self.volume_ratio)
                    self.behind = ratio < self.rank_target
                    self.level = min(1.5, max(.05, self.level + (.08 if ratio < self.rank_target
                                                                 else -.04 if ratio > 1.3 * self.rank_target else 0)))
            pos = self._position(portfolio)
            self.last_pos = pos
            value = float((portfolio or {}).get("pnl", 0.) or 0.) + float(np.dot(pos * self.mult, self.fair - self.p))
            reserve = 2. * float(np.linalg.norm(self.N.T @ (pos * self.mult)))
            pf = portfolio or {}
            expected = self.earned - float(pf.get("fees_paid", 0.) or 0.) - float(pf.get("penalties_paid", 0.) or 0.)
            ew = self.earned_weight + (1. - self.earned_weight) * self.broken
            base = (1. - ew) * (value - reserve) + ew * expected
            budget = max(0., self.seed_budget + self.spend_fraction * (1. - .75 * self.broken) * max(0., base) - self.spent)
            records = []; batch = {}
            for o in orders:
                oid = o.get("order_id"); i = self.index.get(o.get("product_id")); side = o.get("side")
                if oid is None or i is None or not self.tradable[i] or side not in ("BUY", "SELL"):
                    continue
                q = float(o.get("quantity", 0.) or 0.)
                if not math.isfinite(q) or q <= 0:
                    continue
                sign = 1 if side == "BUY" else -1
                typ = self.types.get(o.get("customer_id"), 0)
                bucket = (i < 30, typ, side, q if self.auction else q <= 4)
                edge = self.fees[i] / self.mult[i] + .015 + .015 * max(0, typ) * self.vol[i]
                desired = self.level * ((self.subsidy_order / q + self.subsidy_volume) * self.vol[i] + self.subsidy_cash / q)
                if self.auction and self.learn and bucket in self.auction_stats:
                    mx, my, mxx, mxy, n = self.auction_stats[bucket]
                    if n >= 8:
                        slope = max(-15., min(2., (mxy - mx * my) / max(1e-6, mxx - mx * mx)))
                        learned = (my + slope * (self.vol[i] * q - mx)) / q
                        competitive = max(0., edge - learned + self.ticks[i] + self.auction_pad / q)
                        desired = competitive if self.behind else min(desired, competitive)
                elif self.learn and bucket in self.clearing:
                    learned, n = self.clearing[bucket]
                    if n >= 4:
                        if self.normalized:
                            learned *= self.vol[i]
                        desired = min(desired, max(0., edge - learned + self.ticks[i]))
                if self.local and self.learn:
                    entry = self.local_quotes.get((i, sign, q))
                    if entry is not None:
                        previous, oldvol, n = entry
                        learned = previous * self.vol[i] / max(.01, oldvol)
                        competitive = max(0., edge - learned + self.ticks[i] + self.auction_pad / q)
                        desired = competitive if self.behind else min(desired, competitive)
                ref = (1 - self.exchange_weight) * self.fair[i] + self.exchange_weight * self.p[i]
                key = (i, sign); used = batch.get(key, 0.) + q
                if used > max(10., 2 * max(self.hi[i], -self.lo[i])):
                    continue
                batch[key] = used
                records.append((oid, i, side, q, sign, ref, edge, max(0., desired), bucket))
            cost = sum(v[7] * v[3] * self.mult[v[1]] for v in records)
            scale = min(1., budget / max(1e-9, cost))
            funded = None
            if self.allocate and self.auction:
                mean_notional = sum(v[3] * v[5] * self.mult[v[1]] for v in records) / max(1, len(records))
                ow = 1. / (.25 + min(2., self.order_ratio)); vw = 1. / (.25 + min(2., self.volume_ratio))
                vw *= self.volume_priority if self.volume_priority > 0 else 1.

                def worth(v):
                    benefit = ow + vw * v[3] * v[5] * self.mult[v[1]] / max(1., mean_notional)
                    return benefit / max(1e-9, v[7] * v[3] * self.mult[v[1]])
                remaining = budget; funded = set()
                for v in sorted(records, key=worth, reverse=True):
                    need = v[7] * v[3] * self.mult[v[1]]
                    if need <= remaining + 1e-8:
                        funded.add(v[0]); remaining -= need
            for oid, i, side, q, sign, ref, edge, desired, bucket in records:
                fraction = scale if funded is None else (1. if oid in funded else 0.)
                price = ref + sign * (edge - fraction * desired)
                if price > 0 and math.isfinite(price):
                    out[oid] = float(round_quote(price, self.ticks[i], side))
                    self.info[oid] = (sign, ref, bucket, float(self.mult[i]), float(self.vol[i]), i, iv)
        except Exception:
            return {o["order_id"]: None for o in orders if isinstance(o, dict) and "order_id" in o}
        return out

    def on_customer_result(self, result):
        try:
            info = self.info.pop(result.get("order_id"), None)
            winner = "us" if result.get("traded") else result.get("winner")
            price = result.get("price")
            if info is None or not winner or price is None:
                return
            sign, ref, bucket, mult, vol, i, _ = info
            q = float(result.get("quantity", 0.) or 0.)
            edge = sign * (float(price) - ref)
            self.wins[winner] = self.wins.get(winner, 0) + 1
            self.notionals[winner] = self.notionals.get(winner, 0.) + q * float(price) * mult
            if winner == "us":
                self.spent += max(0., -edge) * q * mult
            else:
                key = (i, sign, q); old = self.local_quotes.get(key, (edge, vol, 0))
                self.local_quotes[key] = (edge, vol, old[2] + 1)
                x = vol * q; y = edge * q
                mx, my, mxx, mxy, n = self.auction_stats.get(bucket, (x, y, x * x, x * y, 0))
                self.auction_stats[bucket] = (.9 * mx + .1 * x, .9 * my + .1 * y, .9 * mxx + .1 * x * x, .9 * mxy + .1 * x * y, n + 1)
                if self.normalized:
                    edge /= vol
                old, n = self.clearing.get(bucket, (edge, 0))
                self.clearing[bucket] = (.8 * old + .2 * edge, n + 1)
        except Exception:
            pass
