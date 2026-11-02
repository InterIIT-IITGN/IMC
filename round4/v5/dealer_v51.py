"""iit_3089 Round 4 dealer (Raj V5): local-residual gap book, exchange-referenced quotes, funded flow.

Built by round4/v5/build.py: MODEL = published settlement rules (compiled) + statistics of the TRAINING rows
0..1800 only. Runtime imports: math, numpy, rfq.sdk. No file, network or persistent state.

Gap book: every formula product's exchange price = its own formula on its direct parents' exchange prices
(rand() at its mean) + a local residual that reverts (AR(1), phi ~0.93). The expected move of every product over h
ticks follows from the residuals, so the book holds the products whose total gap will close, sized by an
executable-lot optimiser under the live limits (during-session limits, end limits in the closing window). The
reversion speed is re-estimated online from the session's own residuals, so a session where gaps stop reverting
(or carry a persistent offset) stops paying fees for churn and only holds the final convergence at settlement.

Quotes: a customer fill moves the book off its target and is traded back at the next exchange price plus a fee, so
the reservation price is the expected next exchange price +- the fee (minus the fee when the fill moves the book
toward its target). A learned estimate of the best rival price per bucket says what a win costs; quotes that clear
the reservation price are free volume, the rest are funded by a budget from the marked PnL, picked by
(order + notional benefit) / cost, and steered by the public order and notional tallies of every dealer.
"""
import math

import numpy as np
from rfq.sdk import round_quote

MODEL = None  # injected by round4/v5/build.py


class Dealer:
    def __init__(self, risk=1e-6, horizon=12., shock_weight=.05, closing_risk=10., capacity=1., band=1.,
                 sweeps=3, online=True, prior_ticks=300., demean=True, demean_ticks=400., phi_floor=.3,
                 impact=.06, impact_tau=25., flow_derived=.5,
                 base_edge=.01, smart_charge=.03, dumb_bonus=.01,
                 spend_fraction=.4, max_fraction=.5, seed_budget=50., reserve_sd=1., earned_weight=.5,
                 kappa_o=2., kappa_v=1.5, rank_target=1.15, giveup=.6, max_level_o=6., max_level_v=6.,
                 beat_z=1., probe=.15, max_concession=4., closing_hold=1., reg_decay=.995,
                 break_lo=.96, break_hi=.99, break_ticks=100.):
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
        self.base_edge = float(base_edge); self.smart_charge = float(smart_charge); self.dumb_bonus = float(dumb_bonus)
        self.spend_fraction = max(0., float(spend_fraction)); self.seed_budget = max(0., float(seed_budget))
        self.rank_target = float(rank_target); self.beat_z = float(beat_z); self.probe = float(probe)
        self.max_concession = float(max_concession); self.closing_hold = float(closing_hold)
        self.max_fraction = max(0., float(max_fraction)); self.reg_decay = min(1., max(.5, float(reg_decay))); self.giveup = float(giveup)
        self.kappa_o = max(0., float(kappa_o)); self.kappa_v = max(0., float(kappa_v))
        self.reserve_sd = max(0., float(reserve_sd)); self.earned_weight = min(1., max(0., float(earned_weight)))
        self.max_level_o = max(.1, float(max_level_o)); self.max_level_v = max(.1, float(max_level_v))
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
        self.wins = {}; self.notional = {}; self.spent = 0.
        self.learn = {}          # (i, sign) -> (ewma residual of the regression, count)
        self.reg = {}            # (q, typ) -> (X'X, X'y, y'y, n) of the rival-edge regression
        self.streak = {}         # (i, sign) -> consecutive wins (probe back after a run of wins)
        self.level = 1.; self.level_o = 1.; self.level_v = 1.; self.ntally = 0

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

    # ------------------------------------------------------------------ quotes
    def _rival_edge(self, i, sign, q, typ, sg):
        """Predicted best rival edge (price units, + = rival priced in its own favour vs the exchange price).

        Online ridge regression of the winning rival edge on [1, vol, signed gap] per (size, customer class), from
        the public winning prices of RFQs we lost; minus beat_z residual sds, plus a per-product residual mean."""
        x = np.array([1., self.vol[i], sg])
        st = self.reg.get((q, typ))
        if st is None or st[3] < 8:
            base = 0.
        else:
            xx, xy, yy, n = st
            beta = np.linalg.solve(xx + np.diag([1e-3, 1e-3, 1e-3]) * max(1., xx[0, 0]) * 1e-2, xy)
            fit = float(x @ beta)
            var = max(0., yy / xx[0, 0] - float(beta @ xy) / xx[0, 0])
            base = fit - self.beat_z * math.sqrt(var)
        loc = self.learn.get((i, sign))
        if loc is not None:
            m, cnt = loc
            base += (cnt / (cnt + 3.)) * m
        return base

    def quote(self, orders, market, portfolio):
        out = {o["order_id"]: None for o in orders if isinstance(o, dict) and "order_id" in o}
        try:
            if not self._observe(market):
                return out
            iv = market.get("interval_id")
            if iv != self.iv:
                self.iv = iv
                self.seen_prev = self.seen; self.seen = set()
                if isinstance(iv, int):
                    self.info = {k: v for k, v in self.info.items() if v[-1] >= iv - 1}
                self._control()
            self._flow(orders)
            pos = self._position(portfolio)
            self.last_pos = pos
            tgt = self.target if self.target is not None else pos
            a1 = self._move(1.)                                   # expected exchange move over the next tick
            # budget: share of the marked PnL (book marked at the formula value) less what was already spent
            value = float((portfolio or {}).get("pnl", 0.) or 0.) + float(np.dot(pos * self.mult, self.fair - self.p))
            reserve = self.reserve_sd * float(np.linalg.norm(self.N.T @ (pos * self.mult)))
            pf = portfolio or {}
            expected = self.earned - float(pf.get("fees_paid", 0.) or 0.) - float(pf.get("penalties_paid", 0.) or 0.)
            ew = self.earned_weight + (1. - self.earned_weight) * self.broken
            base = (1. - ew) * (value - reserve) + ew * expected
            frac = min(self.max_fraction, self.spend_fraction * self.level) * (1. - .75 * self.broken)
            budget = max(0., self.seed_budget + frac * max(0., base) - self.spent)
            recs = []
            batch = {}
            for o in orders:
                oid = o.get("order_id"); i = self.index.get(o.get("product_id")); side = o.get("side")
                if oid is None or i is None or side not in ("BUY", "SELL") or not self.tradable[i]:
                    continue
                q = float(o.get("quantity", 0.) or 0.)
                if not math.isfinite(q) or q <= 0:
                    continue
                sign = 1 if side == "BUY" else -1          # BUY: we sell at an ask; SELL: we buy at a bid
                key = (i, sign); used = batch.get(key, 0.) + q
                if used > max(10., 2. * max(self.hi[i], -self.lo[i])):
                    continue
                batch[key] = used
                typ = self.types.get(o.get("customer_id"), 0)
                good = min(q, max(0., (pos[i] - tgt[i]) if sign > 0 else (tgt[i] - pos[i])))
                fee_adj = self.fees[i] / self.mult[i] * (q - 2. * good) / q
                charge = self.smart_charge * self.vol[i] if typ > 0 else -self.dumb_bonus * self.vol[i] if typ < 0 else 0.
                # value of the unit: the next exchange price, as the book trades fills back. When gaps have stopped
                # reverting, fills are held to settlement (formula value), so the price is moved toward that value
                # on the adverse side only (never more generous than the exchange-referenced price)
                ref = self.p[i] + a1[i]
                if self.broken > 0:
                    ref += self.broken * sign * max(0., sign * (self.fair[i] - ref))
                reserve_px = ref + sign * (fee_adj + charge + self.base_edge)
                sg = sign * (self.fair[i] - self.p[i])
                rival_px = self.p[i] + sign * self._rival_edge(i, sign, q, typ, sg)
                tick = self.ticks[i]
                beat_px = rival_px - sign * tick
                streak = self.streak.get(key, 0)
                if streak >= 3:                                # won a run: probe back toward the rival price
                    beat_px += sign * self.probe * min(streak, 10) / 10. * max(tick, .1 * self.vol[i])
                margin = sign * (beat_px - reserve_px)        # profit per unit if we quote just inside the rival
                notional = q * self.p[i] * self.mult[i]
                recs.append([oid, i, side, q, sign, reserve_px, beat_px, margin, notional, typ, sg])
            # free wins first; then the RFQs whose score value (kappa_o per order + kappa_v per 1k notional, adapted per
            # ranking by the controller) covers their cost, best surplus first, inside the budget
            ko = self.kappa_o * self.level_o
            kv = self.kappa_v * self.level_v
            costs = []
            for r in recs:
                if r[7] >= 0:
                    r.append(0.)
                    continue
                conc = -r[7]
                if conc > self.max_concession * max(self.vol[r[1]], .05):
                    r.append(None)
                    continue
                cost = conc * r[3] * self.mult[r[1]]
                worth = ko + kv * r[8] / 1000.
                if cost > worth:
                    r.append(None)
                    continue
                r.append(cost)
                costs.append((worth / max(1e-9, cost), r))
            funded = set()
            remaining = budget
            for _, r in sorted(costs, key=lambda t: t[0], reverse=True):
                if r[-1] <= remaining:
                    funded.add(r[0]); remaining -= r[-1]
            for oid, i, side, q, sign, reserve_px, beat_px, margin, notional, typ, sg, cost in recs:
                if cost is not None and (cost == 0. or oid in funded):
                    px = beat_px
                else:
                    px = reserve_px                             # stand at break-even; wins only if rivals are worse
                if not (px > 0 and math.isfinite(px)):
                    continue
                px = float(round_quote(px, self.ticks[i], side))
                out[oid] = px
                self.info[oid] = (i, sign, q, typ, float(self.p[i]), float(reserve_px), float(self.mult[i]),
                                  float(sg), float(self.vol[i]), iv)
        except Exception:
            return {o["order_id"]: None for o in orders if isinstance(o, dict) and "order_id" in o}
        return out

    def _control(self):
        """Once per interval, per ranking: raise that ranking's spend weight while a rival leads it (by less than
        the give-up ratio for orders), lower it when comfortably ahead."""
        rivals = [k for k in self.wins if k != "us"]
        if not rivals:
            return
        ro = self.wins.get("us", 0) / max(1, max(self.wins[k] for k in rivals))
        rv = self.notional.get("us", 0.) / max(1., max(self.notional.get(k, 0.) for k in rivals))
        self.ntally += 1
        if rv < self.rank_target:
            self.level_v = min(self.max_level_v, self.level_v * 1.1)
        elif rv > 1.3 * self.rank_target:
            self.level_v = max(.1, self.level_v * .93)
        if ro < self.giveup and self.ntally > 15:
            self.level_o = max(.1, self.level_o * .9)
        elif ro < self.rank_target:
            self.level_o = min(self.max_level_o, self.level_o * 1.1)
        elif ro > 1.3 * self.rank_target:
            self.level_o = max(.1, self.level_o * .93)
        self.level = 1.

    def on_customer_result(self, result):
        try:
            info = self.info.pop(result.get("order_id"), None)
            traded = bool(result.get("traded"))
            winner = "us" if traded else result.get("winner")
            price = result.get("price")
            q = float(result.get("quantity", 0.) or 0.)
            if winner and price is not None:
                self.wins[winner] = self.wins.get(winner, 0) + 1
                mult = info[6] if info else 1.
                self.notional[winner] = self.notional.get(winner, 0.) + q * float(price) * mult
            if info is None or price is None:
                return
            i, sign, qq, typ, p0, res0, mult, sg, vol, _ = info
            key = (i, sign)
            if traded:
                self.spent += max(0., sign * (res0 - float(price))) * q * mult   # given away vs our break-even price
                self.streak[key] = self.streak.get(key, 0) + 1
                return
            self.streak[key] = 0
            if not winner:
                return
            edge = sign * (float(price) - p0)                 # rival's winning edge vs the exchange price
            x = np.array([1., vol, sg])
            xx, xy, yy, n = self.reg.get((qq, typ), (np.zeros((3, 3)), np.zeros(3), 0., 0))
            d = self.reg_decay
            self.reg[(qq, typ)] = (d * xx + np.outer(x, x), d * xy + x * edge, d * yy + edge * edge, n + 1)
            st = self.reg[(qq, typ)]
            if st[3] >= 8:
                beta = np.linalg.solve(st[0] + np.eye(3) * 1e-3 * max(1., st[0][0, 0]) * 1e-2, st[1])
                res = edge - float(x @ beta)
                m, c = self.learn.get((i, sign), (0., 0))
                self.learn[(i, sign)] = (.7 * m + .3 * res if c else res, c + 1)
        except Exception:
            pass
