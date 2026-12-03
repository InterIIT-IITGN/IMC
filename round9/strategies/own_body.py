"""Round 9 dealer, team 3089.

1. FAIR    50 leg prices fitted robustly to all 300 screens (settlement formulas). What a screen shows beyond its fair is
           dealers' impact X, tracked per product with its half-life. Between two price ticks the fair cannot move.
2. SIGNAL  a customer is right with probability x about the sign of its product's fair move over H intervals. For an RFQ whose
           product has already moved by X0, with Y ~ N(0, sY^2) still to come: P(s | X0) = 1/2 + s d (Phi(X0 / sY) - 1/2), d = 2x - 1,
           E[Y | s, X0] = s d sY phi(X0 / sY) / P(s | X0). Spread over the legs, summed over the RFQs of the last H intervals.
3. EXCHANGE  one rule at every moment: gain of one unit = expected move - impact on the screen - charge for using the limit.
           Trade what beats fee + margin, in small slices: some at the open, the rest through the interval.
4. QUOTES  the best rival edge is modelled online as a smooth function of order size, customer class and our signal, with an
           empirical residual distribution; the quote maximises (edge + move + relief + points) x P(win) x P(accepted).
5. LIMITS  everything in flight counts at its worst case against the interval limits of products and groups.
"""
import math
import os
import time
import traceback

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_v] = "1"

import numpy as np  # noqa: E402

try:
    from rfq.sdk import risk_groups, round_quote
except Exception:  # pragma: no cover
    risk_groups = None

    def round_quote(price, tick, side):
        n = math.ceil(price / tick - 1e-9) if side == "BUY" else math.floor(price / tick + 1e-9)
        return round(n * tick, 10)

# <<< CONSTANTS
RULES = {}
LEG_VOL = {}
ROSTER = {}
# >>> CONSTANTS

LN2 = math.log(2.0)
PHI0 = 1.0 / math.sqrt(2.0 * math.pi)
Z = np.linspace(-3.0, 3.0, 49)            # candidate edges, in units of the rival spread around its centre
HB = np.linspace(-5.0, 5.0, 81)           # residual histogram bins


def phi(z):
    return PHI0 * np.exp(-0.5 * z * z)


def cdf(z):
    return 0.5 * (1.0 + np.tanh(0.851 * z))


class Dealer:
    def __init__(self, horizon=5, alpha_scale=1.0, known_n=500.0, neutral_n=4000.0, unknown_n=300.0,
                 # exchange
                 open_on=True, open_margin=4.0, open_eta=0.33, open_lots=60,
                 flow_on=True, slice_margin=5.0, slice_eta=0.25, slice_lots=6, slice_every=0.4, slice_from=0.3,
                 slice_until=4.7, x_fade=0.6, inv_bps=12.0, lim_frac=0.5, cap=0.985,
                 # customers
                 quote_on=True, q_alpha=1.3, relief_bps=8.0, v_order=5.0, v_flow=18.0, share=0.30, per_interval=40.0,
                 lam0=1.2, lam_max=4.0, lam_min=0.15, max_pay_bps=600.0, accept_lo=3.0, accept_hi=25.0, quote_every=0.2,
                 # fair
                 fit_s0=3.0, fit_x=0.10, fit_c=3.0, fit_iter=4,
                 # close
                 end_intervals=3, last_trade=1,
                 # options (off by default = own_base)
                 toxic_bps=None, ack_fix=False):
        # toxic_bps  no points bonus for an RFQ whose expected move against us is worse than this (bps): only its edge, move
        #            and inventory relief can make it worth quoting (live R8: 28 % of our notional was in RFQs worse than
        #            -30 bps, which cost -56 bps)
        # ack_fix    exchange orders in flight are released per batch (acks come back in the order batches were sent), not
        #            all at once by whichever ack arrives first; anything older than 1.5 s still lapses
        for k, v in list(locals().items()):
            if k != "self":
                setattr(self, k, v)
        self.pend = []                    # ack_fix: [time sent, [(product, signed lots), ...]] per batch, oldest first
        self.H = int(horizon)
        self.ready = False
        self.errors = 0
        self.last_error = None
        self.lam = float(lam0)
        self.cost = 0.0                   # what our customer fills are expected to have cost so far
        self.n_quotes = self.n_wins = self.n_slices = 0

    # ------------------------------------------------------------------ setup
    def _setup(self, market):
        sp = market["products"]
        self.ids = list(sp)
        self.n = n = len(self.ids)
        self.ix = {p: i for i, p in enumerate(self.ids)}
        rules = {p: r for p, r in RULES.items() if p in self.ix and all(q in self.ix for q in r)}
        legs = [p for p in self.ids if p not in rules]
        lc = {p: j for j, p in enumerate(legs)}
        self.nl = len(legs)
        memo = {}

        def expand(p):
            if p not in memo:
                row = np.zeros(len(legs))
                if p in rules:
                    for q, w in rules[p].items():
                        row = row + w * expand(q)
                else:
                    row[lc[p]] = 1.0
                memo[p] = row
            return memo[p]
        self.W = np.array([expand(p) for p in self.ids])
        self.li = np.array([self.ix[p] for p in legs])
        self.var = np.array([(LEG_VOL.get(p, 91.0) * 1e-4) ** 2 for p in legs])      # per interval

        def col(k, default):
            return np.array([float(default if sp[p].get(k) is None else sp[p][k]) for p in self.ids])
        big = 1e9
        self.tick = col("tick_size", 0.01)
        self.k = np.maximum(col("liquidity", 6000.0), 1.0)
        self.hl = np.maximum(col("impact_half_life", 12.0), 0.5)
        self.fee = col("fee_rate", 0.0002)
        self.iL, self.iS = col("interval_max_long", big), col("interval_max_short", big)
        self.sL, self.sS = np.minimum(col("max_long", big), self.iL), np.minimum(col("max_short", big), self.iS)
        self.lim = np.maximum(1.0, 0.5 * (self.iL + self.iS))
        groups = []
        try:
            groups = (risk_groups(market) if risk_groups else market.get("groups")) or []
        except Exception:
            groups = market.get("groups") or []
        self.gi, self.gs, self.g_of = [], [], [[] for _ in range(n)]
        G = []
        for g in groups:
            row = np.zeros(n)
            for p, w in g["weights"].items():
                if p in self.ix and w:
                    row[self.ix[p]] = float(w)
                    self.g_of[self.ix[p]].append((len(G), float(w)))
            G.append(row)
            il = g.get("interval_limit")
            sl = g.get("limit")
            self.gi.append(big if il is None else float(il))
            self.gs.append(min(self.gi[-1], big if sl is None else float(sl)))
        self.G = np.array(G) if G else np.zeros((0, n))
        self.Gp, self.Gn = np.maximum(self.G, 0.0), np.minimum(self.G, 0.0)
        self.gi, self.gs = np.array(self.gi), np.array(self.gs)
        rd = market.get("round") or {}
        self.n_int = rd.get("NUM_INTERVALS")
        self.settle = float(rd.get("SETTLE_DELAY_INTERVALS", 1) or 1)
        self.max_b = int(rd.get("MAX_BREACHES", 10) or 10)
        self.L = None
        self.X = np.zeros(n)
        self.y = None
        self.S = None
        self.ver = None
        self.t = None
        self.slot = None
        self.kint = None
        self.hist = {}                    # interval -> RFQs: (product index, side, customer index) and log fair at its open
        self.open_lf = {}
        self.open_L = {}
        self.pred = {}
        self.cust = {}
        self.gain_num = self.gain_den = 0.0
        self.gain = 1.0
        self.up_q, self.dn_q = np.zeros(n), np.zeros(n)          # our quotes, if all of them fill
        self.up_p, self.dn_p = np.zeros(n), np.zeros(n)          # exchange orders in flight
        self.t_p = 0.0
        self.t_slice = self.t_quote = 0.0
        self.quoted = None
        self.book_k = None
        self.live = {}
        self.live_k = None
        self.rec = {}
        self.rq = None
        self.batch = []
        # rival model: ridge regression with forgetting, centre ~ a size curve plus class, signal and tightness
        self.nf = 8
        self.th0 = np.array([1.0, 0.0, 0.0, 8.0, -8.0, -6.0, 0.0, 0.0])
        self.Pr = np.diag([60.0, 60.0, 0.3, 0.3, 0.3, 0.6, 0.3, 0.3])
        self.A = np.zeros((self.nf, self.nf))
        self.b = np.zeros(self.nf)
        self.th = self.th0.copy()
        self.spread = 1.0
        hz = phi(HB)
        self.hist_z = 60.0 * hz / hz.sum()
        self._surv()
        self.ready = True
        try:
            import gc
            gc.collect()
            gc.freeze()
        except Exception:
            pass

    def _surv(self):
        c = np.cumsum(self.hist_z)
        self.S_z = np.interp(Z, HB, 1.0 - (c - 0.5 * self.hist_z) / c[-1])

    # ------------------------------------------------------------------ 1. fair and impact
    def _prices(self, market):
        px = market["prices"]
        return np.fromiter((px[p] for p in self.ids), dtype=float, count=self.n)

    def _update(self, market, new_interval=False):
        """Take a price version in: split what moved into fair (ticks) and impact."""
        ver = market.get("price_version")
        k = int(market.get("interval_id", 0))
        if self.y is not None and ver == self.ver and k == self.kver and not new_interval:
            return
        S = self._prices(market)
        if not np.all(S > 0):
            return
        y = np.log(S)
        now = time.time()
        isec = float(market.get("interval_seconds") or 5.0)
        ca = market.get("closes_at")
        self.frac = 0.0 if ca is None else min(1.0, max(0.0, 1.0 - (float(ca) - now) / isec))
        dt = 0.0 if self.t is None else max(0.0, min(30.0, now - self.t))
        if self.L is None:
            self.L = S[self.li].copy()
            self._fit(y, np.zeros(self.n), 1.0, 0)
        else:
            same = int(np.count_nonzero(S[self.li] == self.S[self.li]))
            first = ca is not None and self.frac < 0.09 and k == self.kver      # the first tick comes at 0.1 of the interval
            tick = new_interval or (same < 0.25 * self.nl and not first)
            if not tick:
                self.X += y - self.y              # the fair did not move: all of it is impact
            else:
                self._fit(y, self.X * np.exp(-LN2 * dt / self.hl), max(1.0, dt / 0.5), 1)
                self.t = now
        if self.t is None:
            self.t = now
        self.y, self.S, self.ver, self.kver = y, S, ver, k
        self.F = self.W @ self.L
        self.lF = np.log(self.F)

    def _fit(self, y, X, ticks, warm):
        """Legs from all screens: z = y - X - log(W L) = B dL + noise. Cauchy weights; screens that carry a lot of tracked
        impact start with less weight; a weak prior keeps each leg's move in line with its own volatility."""
        L = self.L
        for it in range(self.fit_iter if warm else 8):
            F = self.W @ L
            r = y - X - np.log(F)
            B = self.W * (L[None, :] / F[:, None])
            w = 1.0 / ((self.fit_s0 * 1e-4) ** 2 + (self.fit_x * X) ** 2)
            if it > 0:
                w = w / (1.0 + (r / (self.fit_c * 1e-4)) ** 2)
            M = (B * w[:, None]).T @ B
            M[np.diag_indices_from(M)] += (1.0 / (self.var * 0.1 * ticks * 9.0) if it == 0 and warm else 1e-6 * np.trace(M) / self.nl)
            step = np.linalg.solve(M, B.T @ (w * r))
            L = L * np.exp(np.clip(step, -0.2, 0.2))
        self.L = L
        self.X = y - np.log(self.W @ L)

    # ------------------------------------------------------------------ 2. signal
    def _acc(self, c):
        h, n = self.cust.get(c, (0.0, 0.0))
        x = ROSTER.get(c)
        if x is None:
            x, s = 0.5, self.unknown_n
        else:
            s = self.neutral_n if abs(x - 0.5) < 0.02 else self.known_n
        return (x * s + h) / (s + n)

    def _new_interval(self, market):
        k = int(market.get("interval_id", 0))
        self.kint = k
        F, L = self.F, self.L
        self.beta = self.W * (L[None, :] / F[:, None])
        self.vp = (self.beta ** 2) @ self.var
        self.open_lf[k] = self.lF.copy()
        self.open_L[k] = np.log(L)
        H = self.H
        old = self.hist.get(k - H)
        if old is not None and (k - H) in self.open_lf:
            pi, sd, cs = old
            hit = sd * (self.lF[pi] - self.open_lf[k - H][pi]) > 0
            for c, h in zip(cs, hit.tolist()):
                rec = self.cust.setdefault(c, [0.0, 0.0])
                rec[0] += h
                rec[1] += 1.0
            D = self.pred.get(k - H)
            if D is not None:                          # does the signal earn what it predicts this session?
                mv = np.log(L) - self.open_L[k - H]
                self.gain_num += float((D * mv / self.var).sum()) / H
                self.gain_den += float((D * D / self.var).sum()) / H
                w0 = 1.0 / 0.3 ** 2
                self.gain = min(1.2, max(0.2, (w0 + self.gain_num) / (w0 + self.gain_den)))
        orders = market.get("active_orders") or []
        if orders:
            pi = np.array([self.ix[o["product_id"]] for o in orders])
            sd = np.array([1.0 if o["side"] == "BUY" else -1.0 for o in orders])
            self.hist[k] = (pi, sd, [o["customer_id"] for o in orders])
        for d in (self.hist, self.open_lf, self.open_L, self.pred):
            for j in [j for j in d if j < k - H - 1]:
                del d[j]
        self.xs = {j: np.array([self._acc(c) for c in v[2]]) for j, v in self.hist.items() if j > k - H}
        self.pred[k] = self._legs(0.0, only=k)
        for j in [j for j in self.rec if j < k - 2]:
            del self.rec[j]
        self._learn()

    def _legs(self, elapsed, only=None):
        """Expected log move of every leg from now on (elapsed = share of the current interval gone, 1 = at the match)."""
        out = np.zeros(self.nl)
        k, H = self.kint, self.H
        left = 1e9 if self.n_int is None else max(0.0, self.n_int - k + 1 - elapsed + self.settle)
        for j, (pi, sd, _) in self.hist.items():
            if only is not None and j != only:
                continue
            rem = H - (k - j) - elapsed
            if rem <= 0.01 or j not in self.open_lf or j not in self.xs:
                continue
            d = self.alpha_scale * (2.0 * self.xs[j] - 1.0)
            vp = self.vp[pi]
            sY = np.sqrt(vp * rem)
            z = (self.lF[pi] - self.open_lf[j][pi]) / sY
            P = np.clip(0.5 + sd * d * (cdf(z) - 0.5), 0.2, 0.8)
            m = sd * d * sY * phi(z) / P
            if left < rem:
                m = m * (left / rem)
            out += self.beta[pi].T @ (m / vp)
        return out * self.var

    def _alpha(self, elapsed):
        return self.gain * (self.beta @ self._legs(elapsed))

    # ------------------------------------------------------------------ 5. limits
    def _pos(self, portfolio):
        P = portfolio.get("positions") or {}
        return np.fromiter((float(P.get(p, 0.0)) for p in self.ids), dtype=float, count=self.n)

    def _ending(self, market):
        return bool(market.get("closing")) or (self.n_int is not None and self.n_int - int(market.get("interval_id", 0)) < self.end_intervals)

    def _room(self, pos, ending, quotes=True):
        if self.ack_fix:
            now = time.time()
            del self.pend[:-50]                       # an ack that never came must not leave the queue growing
            self.up_p[:] = 0.0
            self.dn_p[:] = 0.0
            for t, items in self.pend:
                if now - t <= 1.5:
                    for i, q in items:
                        if q > 0:
                            self.up_p[i] += q
                        else:
                            self.dn_p[i] -= q
        elif time.time() - self.t_p > 1.5:
            self.up_p[:] = 0.0
            self.dn_p[:] = 0.0
        up, dn = pos + self.up_p, pos - self.dn_p
        if quotes:
            up, dn = up + self.up_q, dn - self.dn_q
        cL, cS, cG = (self.sL, self.sS, self.gs) if ending else (self.iL, self.iS, self.gi)
        gu = self.Gp @ up + self.Gn @ dn
        gd = self.Gp @ dn + self.Gn @ up
        return up.tolist(), dn.tolist(), gu.tolist(), gd.tolist(), (self.cap * cL).tolist(), (self.cap * cS).tolist(), (self.cap * cG).tolist()

    def _take(self, i, s, q, R, whole):
        """Units of side s (+1 buy) of product i that fit: at most q (all or nothing if `whole`); books them."""
        up, dn, gu, gd, cL, cS, cG = R
        room = cL[i] - up[i] if s > 0 else cS[i] + dn[i]
        for g, w in self.g_of[i]:
            a = abs(w)
            room = min(room, ((cG[g] - gu[g]) if w * s > 0 else (cG[g] + gd[g])) / a)
        if whole:
            # a fill that only reduces exposure is always fine
            if room < q and not (s * (dn[i] if s > 0 else up[i]) <= -q and all(
                    (gu[g] + abs(w) * q <= max(cG[g], 0.0)) if w * s > 0 else (gd[g] - abs(w) * q >= -max(cG[g], 0.0)) for g, w in self.g_of[i])):
                return 0
            n = q
        else:
            n = int(min(q, math.floor(room + 1e-9)))
            if n < 1:
                return 0
        if s > 0:
            up[i] += n
        else:
            dn[i] -= n
        for g, w in self.g_of[i]:
            if w * s > 0:
                gu[g] += abs(w) * n
            else:
                gd[g] -= abs(w) * n
        return n

    # ------------------------------------------------------------------ 3. exchange
    def _trades(self, market, portfolio, alpha, margin, eta, lots):
        pos = self._pos(portfolio)
        ending = self._ending(market)
        # impact against us counts in full; impact in our favour (fading the crowd) at x_fade: live R8 a push is mostly followed by
        # the fair, so a screen that looks mispriced against the crowd is only partly so
        ag = np.where(alpha * self.X >= 0, np.where(np.abs(alpha) >= np.abs(self.X), self.X, np.sign(self.X) * (np.abs(alpha) + self.x_fade * (np.abs(self.X) - np.abs(alpha)))), self.x_fade * self.X)
        edge = alpha - ag - self.inv_bps * 1e-4 * np.clip(pos / self.lim, -1.0, 1.0)
        net = np.abs(edge) - self.fee - margin * 1e-4
        size = np.minimum(np.floor(eta * self.k * net), lots)
        want = np.nonzero(size >= 1)[0]
        if not len(want):
            return []
        R = self._room(pos, ending)
        sg = np.sign(edge)
        order = want[np.argsort(-(size * net * self.S)[want])]
        out = []
        for i in order.tolist():
            s = sg[i]
            n = self._take(i, s, int(size[i]), R, False)
            if n < 1:
                continue
            if s > 0:
                self.up_p[i] += n
            else:
                self.dn_p[i] += n
            out.append({"product_id": self.ids[i], "side": "BUY" if s > 0 else "SELL", "quantity": n,
                        "limit_price": float(self.S[i] * math.exp(s * self.lim_frac * net[i]))})
        if out:
            self.t_p = time.time()
            if self.ack_fix:
                self.pend.append([self.t_p, [(self.ix[o["product_id"]], o["quantity"] if o["side"] == "BUY" else -o["quantity"])
                                             for o in out]])
        return out

    def _stop(self, portfolio):
        return int(portfolio.get("breach_count", portfolio.get("breaches", 0)) or 0) >= self.max_b - 2

    def on_market(self, market, portfolio, exchange=None):
        try:
            if not self.ready:
                self._setup(market)
            k = int(market.get("interval_id", 0))
            new = k != self.kint
            self._update(market, new_interval=new)
            if not new or market.get("closing"):
                return []
            self._new_interval(market)
            self.up_p[:] = 0.0
            self.dn_p[:] = 0.0
            if not self.open_on or self._stop(portfolio) or (self.n_int is not None and self.n_int - k < self.last_trade):
                return []
            out = self._trades(market, portfolio, self._alpha(0.0), self.open_margin, self.open_eta, self.open_lots)
            self.up_q[:] = 0.0                       # last interval's quotes are settled by the time hedge() runs
            self.dn_q[:] = 0.0
            return [{"type": "trades", "trades": out}] if out else []
        except Exception:
            self._oops()
            return []

    def hedge(self, market, portfolio):
        try:
            if not self.ready:
                self._setup(market)
            k = int(market.get("interval_id", 0))
            self._update(market, new_interval=k != self.kint and not market.get("closing"))
            if k != self.kint and not market.get("closing"):
                self._new_interval(market)
            pos = self._pos(portfolio)
            ending = self._ending(market)
            fix = self._repair(pos, ending, bool(market.get("closing")))
            if fix:
                if self.ack_fix:
                    self.pend.append([time.time(), []])   # its ack must not release another batch
                return fix
            if not self.flow_on or market.get("closing") or self._stop(portfolio) or self.n_int is not None and self.n_int - k < self.last_trade:
                return []
            now = time.time()
            el = self.frac * float(market.get("interval_seconds") or 5.0)
            if now - self.t_slice < self.slice_every or not self.slice_from <= el <= self.slice_until:
                return []
            self.t_slice = now
            out = self._trades(market, portfolio, self._alpha(self.frac), self.slice_margin, self.slice_eta, self.slice_lots)
            self.n_slices += len(out)
            return out
        except Exception:
            self._oops()
            return []

    def _repair(self, pos, ending, closing):
        """Back inside the limits that count next: the interval limits, or the session limits at the end."""
        cL, cS, cG = (self.sL, self.sS, self.gs) if ending else (self.iL, self.iS, self.gi)
        want = np.clip(pos, -cS, cL)
        gp = self.G @ want
        for g in np.nonzero(np.abs(gp) > cG)[0].tolist():
            for _ in range(10):
                v = float(self.G[g] @ want)
                over = abs(v) - cG[g]
                if over <= 1e-9:
                    break
                part = self.G[g] * want * np.sign(v)
                i = int(part.argmax())
                if part[i] <= 0:
                    break
                want[i] -= np.sign(want[i]) * min(abs(want[i]), math.ceil(over / abs(self.G[g, i])))
        want = np.trunc(want)
        step = pos - want
        if not np.any(step):
            return []
        if ending and not closing:
            step = np.sign(step) * np.ceil(np.abs(step) / 3.0)        # spread the cut over a few updates
        return [(self.ids[i], "SELL" if step[i] > 0 else "BUY", int(abs(step[i]))) for i in np.nonzero(np.abs(step) >= 1)[0].tolist()]

    def on_ack(self, ack):
        try:
            a = ack or {}
            for x in a.get("executions") or ():            # our own impact is known exactly
                i = self.ix.get(x.get("product_id")) if self.ready else None
                b4, af = x.get("price_before"), x.get("price_after")
                if i is not None and b4 and af and self.y is not None:
                    v = math.log(float(af) / float(b4))
                    self.X[i] += v
                    self.y[i] += v
            if "executions" in a or (a.get("status") == "rejected" and a.get("code") not in ("STALE_QUOTE", "UNKNOWN_ORDER")):
                if self.ack_fix:
                    if self.pend:
                        self.pend.pop(0)
                else:
                    self.up_p[:] = 0.0
                    self.dn_p[:] = 0.0
        except Exception:
            self._oops()

    # ------------------------------------------------------------------ 4. customers
    def _features(self, notional, cls, a, tight):
        u = np.log(np.maximum(notional, 20.0))
        m0 = -np.exp(5.52 - 0.46 * (u - 4.6))                  # live R8: about -250 bps at 100, -80 at 1,200, -22 at 20,000
        v = (u - 7.3) / 2.0
        sm, du = (cls > 0).astype(float), (cls < 0).astype(float)
        return np.stack([m0, m0 * v, np.ones_like(u), sm, du, np.clip(a / 20.0, -4.0, 4.0), tight, v * 10.0], axis=1), 0.45 * np.abs(m0) + 8.0

    def _learn(self):
        """Last interval's results: winners' edges (exact) and, where we won, the rival's expected edge given it was worse."""
        if not self.batch:
            return
        rows = self.batch
        self.batch = []
        X = np.array([r[0] for r in rows])
        s0 = np.array([r[1] for r in rows])
        e = np.array([r[2] for r in rows])
        cens = np.array([r[3] for r in rows])
        sg = s0 * self.spread
        mu = X @ self.th
        z = (e - mu) / sg
        tail = np.maximum(1.0 - cdf(z), 0.02)
        e = np.where(cens, mu + sg * np.minimum(phi(z) / tail, 4.0), e)
        z = np.clip((e - mu) / sg, -4.0, 4.0)
        y = mu + z * sg
        w = np.where(cens, 0.4, 1.0) * (20.0 / s0) ** 2
        f = 0.985
        self.A = f * self.A + (X * w[:, None]).T @ X
        self.b = f * self.b + X.T @ (w * y)
        self.th = np.linalg.solve(self.A + self.Pr * 40.0, self.b + self.Pr @ self.th0 * 40.0)
        self.spread = float(np.clip(0.97 * self.spread + 0.03 * self.spread * np.mean(np.abs(z)) / 0.8, 0.4, 3.0))
        j = np.clip(np.rint((z - HB[0]) / (HB[1] - HB[0])).astype(int), 0, len(HB) - 1)
        self.hist_z = 0.99 * self.hist_z + np.bincount(j, weights=np.where(cens, 0.4, 1.0), minlength=len(HB))
        self._surv()

    def quote(self, orders, market, portfolio):
        try:
            return self._quote(orders, market, portfolio)
        except Exception:
            self._oops()
            return {}

    def _quote(self, orders, market, portfolio):
        if not self.ready:
            self._setup(market)
        k = int(market.get("interval_id", 0))
        self._update(market, new_interval=k != self.kint)
        if k != self.kint:
            self._new_interval(market)
        if not orders or not self.quote_on:
            return {}
        if self.live_k != k:
            self.live, self.live_k = {}, k
        if self._stop(portfolio):
            out = {o: None for o in self.live}
            self.live = {}
            return out
        if self.quoted != k:                              # this call comes before the last match's fills are known
            self.quoted = k
            self._ctrl(portfolio)
            return {}
        now = time.time()
        if now - self.t_quote < self.quote_every and self.frac < 0.85:
            return {}
        self.t_quote = now
        rq = self.rq
        if rq is None or rq[0] != k or rq[1] != len(orders):
            pi = np.array([self.ix[o["product_id"]] for o in orders])
            sd = np.array([1.0 if o["side"] == "BUY" else -1.0 for o in orders])
            qty = np.array([float(o["quantity"]) for o in orders])
            x = np.array([ROSTER.get(o["customer_id"], 0.5) for o in orders])
            cls = np.where(x > 0.52, 1, np.where(x < 0.48, -1, 0))
            rq = self.rq = (k, len(orders), pi, sd, qty, cls, [o["order_id"] for o in orders])
        _, m, pi, sd, qty, cls, oid = rq
        pos = self._pos(portfolio)
        f = self.F[pi]
        nt = qty * f
        d = -sd * qty
        alpha = -sd * self._alpha(1.0)[pi] * 1e4
        relief = -self.relief_bps * np.sign(d) * (pos[pi] + 0.5 * d) / self.lim[pi]
        bonus = self.lam * (self.v_flow + self.v_order / nt * 1e4)
        if self.toxic_bps is not None:
            bonus = np.where(alpha < -float(self.toxic_bps), 0.0, bonus)
        value = self.q_alpha * alpha + relief + bonus
        X, s0 = self._features(nt, cls, alpha, np.minimum(qty / self.lim[pi], 1.0))
        mu = X @ self.th
        sg = s0 * self.spread
        E = np.clip(mu[:, None] + sg[:, None] * Z[None, :], -self.max_pay_bps, self.accept_hi)
        zz = (E - mu[:, None]) / sg[:, None]
        pw = np.interp(zz.ravel(), Z, self.S_z).reshape(E.shape)
        pa = np.clip((self.accept_hi - E) / (self.accept_hi - self.accept_lo), 0.0, 1.0)
        sc = (E + value[:, None]) * pw * pa
        j = sc.argmax(1)
        ar = np.arange(m)
        best, e = sc[ar, j] * nt / 1e4, E[ar, j]
        order = np.argsort(-best)
        self.up_q[:] = 0.0
        self.dn_q[:] = 0.0
        R = self._room(pos, self._ending(market), quotes=False)
        new, rec = {}, {}
        for a in order.tolist():
            if best[a] <= 0.0:
                break
            i = int(pi[a])
            s = 1 if d[a] > 0 else -1
            if not self._take(i, s, float(qty[a]), R, True):
                continue
            if s > 0:
                self.up_q[i] += qty[a]
            else:
                self.dn_q[i] += qty[a]
            px = round_quote(float(f[a] * math.exp(sd[a] * e[a] * 1e-4)), float(self.tick[i]), "BUY" if sd[a] > 0 else "SELL")
            if px > 0:
                new[oid[a]] = px
                rec[oid[a]] = sd[a] * math.log(px / f[a]) * 1e4
        out = {o: p for o, p in new.items() if self.live.get(o) != p}
        for o in self.live:
            if o not in new:
                out[o] = None
        self.live = new
        self.rec[k] = {oid[a]: (float(sd[a]), float(f[a]), X[a], float(s0[a]), float(alpha[a]), float(nt[a]), rec.get(oid[a])) for a in range(m)}
        self.n_quotes += len(out)
        return out

    def _ctrl(self, portfolio):
        pnl = float(portfolio.get("pnl") or 0.0)
        profit = max(0.0, pnl + self.cost)
        if self.cost < self.share * profit + self.per_interval * self.kint:
            self.lam = min(self.lam_max, self.lam * 1.06)
        else:
            self.lam = max(self.lam_min, self.lam * 0.92)

    def on_customer_result(self, result):
        try:
            r = self.rec.get(int(result.get("interval_id", -1)))
            r = r.get(result.get("order_id")) if r else None
            if r is None:
                return
            sd, f, x, s0, alpha, nt, mine = r
            px = result.get("price")
            if result.get("traded") and mine is not None:
                self.n_wins += 1
                self.cost -= (mine + alpha) * nt / 1e4
                self.batch.append((x, s0, mine, True))
            elif result.get("status") == "filled" and px:
                self.batch.append((x, s0, max(-900.0, min(60.0, sd * math.log(float(px) / f) * 1e4)), False))
            else:
                self.batch.append((x, s0, self.accept_lo, True))
        except Exception:
            self._oops()

    def _oops(self):
        self.errors += 1
        self.last_error = traceback.format_exc()
