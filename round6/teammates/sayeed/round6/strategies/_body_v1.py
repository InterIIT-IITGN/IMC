
# ----------------------------------------------------------------------------------------------------------------
# helpers (rfq.sdk versions are used when the live kit provides them)
# ----------------------------------------------------------------------------------------------------------------
try:
    from rfq.sdk import round_quote as _round_quote
except Exception:  # pragma: no cover
    _round_quote = None
try:
    from rfq.sdk import risk_groups as _risk_groups
except Exception:  # pragma: no cover
    _risk_groups = None
try:
    from rfq.sdk import breach_count as _breach_count
except Exception:  # pragma: no cover
    _breach_count = None
try:
    from rfq.sdk import price_events as _price_events
except Exception:  # pragma: no cover
    _price_events = None
try:
    from rfq.sdk import round_info as _round_info
except Exception:  # pragma: no cover
    _round_info = None


def round_quote(price, tick, side):
    if _round_quote is not None:
        try:
            return _round_quote(price, tick, side)
        except Exception:
            pass
    t = float(tick)
    n = math.ceil(price / t - 1e-9) if side == "BUY" else math.floor(price / t + 1e-9)
    return round(n * t, 10)


def parse_rules(text):
    out = {}
    for item in text.split(";"):
        if not item:
            continue
        p, f = item.split("=")
        terms = {}
        for t in f.split("+"):
            w, q = t.split("*")
            terms[q] = terms.get(q, 0.0) + float(w)
        out[p] = terms
    return out


def parse_groups(text):
    out = []
    for item in text.split(";"):
        if not item:
            continue
        head, nums = item.split("|")
        gid, ws = head.split("=")
        weights = {}
        for t in ws.split(","):
            w, q = t.split("*")
            weights[q] = float(w)
        il, lim, mr, pen, mrp = (float(x) for x in nums.split(","))
        out.append({"group_id": gid, "weights": weights, "interval_limit": il, "limit": lim, "max_risk": mr,
                    "breach_penalty_per_unit": pen, "max_risk_penalty_per_unit": mrp})
    return out


SQRT_2_PI = math.sqrt(2.0 / math.pi)


class Dealer:
    def __init__(self, w_alpha=1.0, edge_bps=1.0, through_max_bps=40.0, skew_bps=6.0, unwind_w=0.0,
                 cap_frac=0.9, hedge_frac=0.95, end_intervals=6, end_frac=0.9,
                 horizon=5, prior_strength=600.0, new_prior_strength=40.0, learn=True,
                 book=False, book_gamma=2.0, book_frac=0.8, book_min=2, book_formula=False,
                 vol_scale=1.0, fair_mode="own", limit_hi_bps=25.0, order_bonus=0.0, vol_bonus_bps=0.0,
                 alpha_now=True, max_order_frac=1.0, event_scale=0.0, quote_smart=True, roster=None):
        self.w_alpha = w_alpha            # weight of the expected move in the reservation price
        self.edge_bps = edge_bps          # margin added to the reservation price (bps of fair)
        self.through_max_bps = through_max_bps  # never quote more than this through fair
        self.skew_bps = skew_bps          # inventory skew: bps of fair at full interval-limit usage
        self.unwind_w = unwind_w          # share of the cost of unwinding on the exchange priced into the quote
        self.cap_frac = cap_frac          # quote only while the worst case stays inside cap_frac x interval limit
        self.hedge_frac = hedge_frac      # trade back inside hedge_frac x interval limit
        self.end_intervals = end_intervals  # last intervals: work toward the session limits
        self.end_frac = end_frac
        self.horizon = horizon            # customer information horizon (intervals)
        self.prior_strength = prior_strength
        self.new_prior_strength = new_prior_strength
        self.learn = learn
        self.book = book                  # exchange alpha book on independent products
        self.book_gamma = book_gamma      # impact cost multiplier (entry + exit)
        self.book_frac = book_frac        # alpha-book position cap as a fraction of the interval limit
        self.book_min = book_min          # minimum lots per alpha trade
        self.book_formula = book_formula
        self.vol_scale = vol_scale
        self.fair_mode = fair_mode        # "own": screen less our own estimated impact; "screen"
        self.limit_hi_bps = limit_hi_bps  # customers never accept more than this away from fair
        self.order_bonus = order_bonus    # value of one filled order (currency), for the points
        self.vol_bonus_bps = vol_bonus_bps  # value of filled notional (bps), for the points
        self.alpha_now = alpha_now        # include the rest of the current interval's expected move
        self.max_order_frac = max_order_frac
        self.event_scale = event_scale
        self.quote_smart = quote_smart
        self.roster = dict(ROSTER_R6 if roster is None else roster)
        self.ready = False
        self.failed = 0

    # ------------------------------------------------------------------------------------------------------------
    def _setup(self, market):
        prods = sorted(market["products"])
        self.prods = prods
        self.ix = {p: i for i, p in enumerate(prods)}
        n = len(prods)
        rules = {p: f for p, f in parse_rules(RULES_R6).items() if p in self.ix}
        if any(q not in self.ix for f in rules.values() for q in f):
            rules = {}
        indep = [p for p in prods if p not in rules]
        self.indep = indep
        self.iix = {p: k for k, p in enumerate(indep)}
        m = len(indep)
        self.is_ind = np.array([p not in rules for p in prods])
        self.ind_rows = np.array([self.ix[p] for p in indep])
        depth = {}

        def dep(p):
            if p not in depth:
                depth[p] = 0 if p not in rules else 1 + max(dep(q) for q in rules[p])
            return depth[p]

        for p in prods:
            dep(p)
        W = np.zeros((n, m))
        for p in sorted(prods, key=lambda p: depth[p]):
            i = self.ix[p]
            if p not in rules:
                W[i, self.iix[p]] = 1.0
            else:
                for q, w in rules[p].items():
                    W[i] += w * W[self.ix[q]]
        self.W = W
        self.D = np.zeros((n, n))
        for p, f in rules.items():
            for q, w in f.items():
                self.D[self.ix[p], self.ix[q]] = w
        spec = market["products"]
        g = lambda key, d: np.array([float(spec[p].get(key, d) if spec[p].get(key, d) is not None else d) for p in prods])
        self.tick = g("tick_size", 0.01); self.lot = g("lot_size", 1.0)
        self.liq = g("liquidity", 1e9); self.hl = g("impact_half_life", 10.0)
        self.fee = g("fee_rate", 0.0); self.fee_u = g("fee_per_unit", 0.0)
        self.il = g("interval_max_long", 1e9); self.ish = g("interval_max_short", 1e9)
        self.sl = g("max_long", 1e9); self.ssh = g("max_short", 1e9)
        self.mr = g("max_risk", 1e9)
        self.tradable = np.array([bool(spec[p].get("tradable_against_exchange", True)) for p in prods])
        groups = None
        try:
            if _risk_groups is not None:
                groups = _risk_groups(market)
        except Exception:
            groups = None
        if not groups:
            groups = market.get("groups") or market.get("risk_groups") or parse_groups(GROUPS_R6)
        groups = [gr for gr in groups if all(p in self.ix for p in gr.get("weights", {}))]
        self.G = np.zeros((len(groups), n))
        for k, gr in enumerate(groups):
            for p, w in gr["weights"].items():
                self.G[k, self.ix[p]] = float(w)
        self.g_il = np.array([float(gr.get("interval_limit", 1e9)) for gr in groups])
        self.g_l = np.array([float(gr.get("limit", 1e9)) for gr in groups])
        self.g_mr = np.array([float(gr.get("max_risk", 1e9)) for gr in groups])
        self.groups_of = [np.nonzero(self.G[:, i])[0] for i in range(n)]
        vol = np.array([VOL_BPS_R6.get(p, 30.0) for p in indep]) / 1e4 * self.vol_scale
        self.var_row = vol ** 2                      # per-row log variance of each independent leg
        self.var_int = 10.0 * self.var_row           # per interval
        info = {}
        try:
            info = _round_info(market) if _round_info is not None else (market.get("round") or {})
        except Exception:
            info = market.get("round") or {}
        self.n_int = int(info.get("NUM_INTERVALS", 400) or 400)
        self.max_breaches = int(info.get("MAX_BREACHES", 10) or 10)
        self.BUF = 32
        self.A = np.zeros((self.BUF, m))              # expected log return of each leg during interval (mod BUF)
        self.seen = set()
        self.last_k = None
        self.row = 0                                   # rows into the current interval (capped at 9)
        self.own_I = np.zeros(n)                       # our own outstanding log impact
        self.own_dec = 0.5 ** (0.5 / self.hl)
        self.fair = None
        self.prev_fair_ind = None
        self.pending = []                              # (resolve interval, cust, product idx, sign, log fair at k)
        self.cstats = {}                               # cust -> [agree, n]
        self.beta = None
        self.events = []
        self.ready = True

    # ------------------------------------------------------------------------------------------------------------
    def _prices(self, market):
        px = market["prices"]
        return np.array([float(px.get(p, np.nan)) for p in self.prods])

    def _update(self, market, portfolio):
        """Clock, own-impact decay, fair prices, expected-move buffer housekeeping."""
        k = int(market.get("interval_id", 0) or 0)
        if k != self.last_k:
            if self.last_k is not None:
                for kk in range(self.last_k, k):        # interval(s) finished: clear their slot
                    self.A[kk % self.BUF] = 0.0
                if self.row < 9:
                    self.own_I *= self.own_dec ** (9 - self.row)
                self.own_I *= self.own_dec
            self.last_k = k
            self.row = 0
            self._resolve(k)
        screen = self._prices(market)
        if self.fair_mode == "screen":
            fair = screen
        else:
            fair = screen * np.exp(-self.own_I)
        bad = ~np.isfinite(fair) | (fair <= 0)
        if bad.any() and self.fair is not None:
            fair[bad] = self.fair[bad]
        self.fair = fair
        self.screen = screen
        fi = fair[self.ind_rows]
        self.beta = self.W * fi[None, :] / np.maximum(fair[:, None], 1e-9)
        self.var_p = (self.beta ** 2) @ self.var_int        # per-interval log variance of every product
        return k

    def _tick(self):
        """Called once per hedge() call: advance the row clock (capped) and decay our own impact."""
        if self.row < 9:
            self.row += 1
            self.own_I *= self.own_dec

    def _x(self, cust):
        x0 = self.roster.get(cust)
        st = self.cstats.get(cust)
        if x0 is None:
            x0, s = 0.5, self.new_prior_strength
        else:
            s = self.prior_strength
        if not self.learn or st is None:
            return x0
        return (x0 * s + st[0]) / (s + st[1])

    def _resolve(self, k):
        if not self.pending or self.fair is None:
            return
        keep = []
        lf = np.log(np.maximum(self.fair, 1e-12))
        for item in self.pending:
            if item[0] <= k:
                _, c, i, s, l0 = item
                d = lf[i] - l0
                if d != 0:
                    st = self.cstats.setdefault(c, [0.0, 0.0])
                    st[0] += 1.0 if (d > 0) == (s > 0) else 0.0
                    st[1] += 1.0
            else:
                keep.append(item)
        self.pending = keep

    def _ingest(self, orders, k):
        """Add the information of new RFQs to the expected-move buffer."""
        new = [o for o in orders if o["order_id"] not in self.seen]
        if not new:
            return
        idx = []; amp = []
        lf = np.log(np.maximum(self.fair, 1e-12))
        for o in new:
            self.seen.add(o["order_id"])
            i = self.ix.get(o["product_id"])
            if i is None:
                continue
            c = o.get("customer_id")
            s = 1.0 if o["side"] == "BUY" else -1.0
            a = 2.0 * self._x(c) - 1.0
            if self.learn:
                self.pending.append((k + self.horizon, c, i, s, lf[i]))
            if a == 0.0:
                continue
            idx.append(i); amp.append(s * a)
        if len(self.seen) > 200000:
            self.seen = set(o["order_id"] for o in orders)
        if not idx:
            return
        idx = np.array(idx); amp = np.array(amp)
        B = self.beta[idx]                                   # (r, m)
        vp = np.maximum(self.var_p[idx], 1e-12)
        e5 = amp * SQRT_2_PI * np.sqrt(self.horizon * vp)     # expected log move of the product over the horizon
        proj = B * self.var_int[None, :] / vp[:, None] * e5[:, None]
        tot = proj.sum(0) / self.horizon
        for kk in range(k, k + self.horizon):
            self.A[kk % self.BUF] += tot

    def _expected(self, k, from_now=False):
        """Expected log return of each independent leg from the end of interval k (or from now) to the horizon,
        truncated at settlement (one interval after the last)."""
        last = min(k + self.horizon, self.n_int + 1)
        M = np.zeros(len(self.indep))
        for kk in range(k + 1, last + 1):
            M += self.A[kk % self.BUF]
        if from_now:
            M += self.A[k % self.BUF] * max(0.0, (10 - self.row) / 10.0)
        elif self.alpha_now:
            M += self.A[k % self.BUF] * max(0.0, (9 - self.row) / 10.0) * 0.0
        return M

    # ------------------------------------------------------------------------------------------------------------
    def quote(self, orders, market, portfolio):
        try:
            return self._quote(orders, market, portfolio)
        except Exception:
            self.failed += 1
            return {o.get("order_id"): None for o in orders} if isinstance(orders, list) else {}

    def _limits(self, k, closing=False):
        end = closing or k > self.n_int - self.end_intervals
        if end:
            # interval checkpoint still applies; tighten toward the session limit as the end approaches
            left = max(self.n_int - k, 0)
            w = left / max(self.end_intervals, 1)
            lo = self.end_frac * self.sl * (1 - w) + self.cap_frac * self.il * w
            sh = self.end_frac * self.ssh * (1 - w) + self.cap_frac * self.ish * w
            return np.minimum(lo, self.cap_frac * self.il), np.minimum(sh, self.cap_frac * self.ish)
        return self.cap_frac * np.minimum(self.il, self.mr), self.cap_frac * np.minimum(self.ish, self.mr)

    def _quote(self, orders, market, portfolio):
        if not orders:
            return {}
        if not self.ready:
            self._setup(market)
        k = self._update(market, portfolio)
        self._ingest(orders, k)
        if _breach_count is not None:
            try:
                if _breach_count(portfolio) >= self.max_breaches - 1:
                    return {o["order_id"]: None for o in orders}
            except Exception:
                pass
        posd = portfolio.get("positions", {})
        pos = np.array([float(posd.get(p, 0.0)) for p in self.prods])
        M = self._expected(k)
        mp = self.beta @ M                                     # expected log return of every product to the horizon
        lim_l, lim_s = self._limits(k)
        fair = self.fair
        rows = []
        for o in orders:
            i = self.ix.get(o["product_id"])
            if i is None or not np.isfinite(fair[i]):
                rows.append(None); continue
            q = float(o["quantity"])
            buy = o["side"] == "BUY"
            d = -q if buy else q                               # our position change if filled
            f = fair[i]
            x = self._x(o.get("customer_id"))
            if not self.quote_smart and x > 0.52:
                rows.append(None); continue
            V = f * (1.0 + self.w_alpha * mp[i])
            L = self.il[i] if d > 0 else self.ish[i]
            skew = self.skew_bps * 1e-4 * f * (pos[i] + d / 2.0) / max(L, 1.0)
            R = V - skew
            hc = f * (self.fee[i] + (q + 1.0) / (2.0 * self.liq[i])) + self.fee_u[i]
            bonus = self.order_bonus / q + f * self.vol_bonus_bps * 1e-4
            if buy:
                px = R + self.unwind_w * hc + f * self.edge_bps * 1e-4 - bonus
                px = max(px, f * (1 - self.through_max_bps * 1e-4))
                if px > f * (1 + self.limit_hi_bps * 1e-4):
                    rows.append(None); continue
                gain = f * (1 + self.limit_hi_bps * 1e-4) - px
            else:
                px = R - self.unwind_w * hc - f * self.edge_bps * 1e-4 + bonus
                px = min(px, f * (1 + self.through_max_bps * 1e-4))
                if px < f * (1 - self.limit_hi_bps * 1e-4):
                    rows.append(None); continue
                gain = px - f * (1 - self.limit_hi_bps * 1e-4)
            # value of the fill to us vs its reservation, for capacity priority
            val = (px - (R + self.unwind_w * hc)) if buy else ((R - self.unwind_w * hc) - px)
            rows.append((o["order_id"], i, d, px, val, buy))
        # capacity: worst case (all same-direction quotes fill) inside the limits, best value first
        order_idx = sorted([j for j, r in enumerate(rows) if r is not None], key=lambda j: -rows[j][4])
        up = np.zeros(len(self.prods)); dn = np.zeros(len(self.prods))
        gup = np.zeros(len(self.g_il)); gdn = np.zeros(len(self.g_il))
        gpos = self.G @ pos
        g_lim = self.cap_frac * np.minimum(self.g_il, self.g_mr)
        out = {o["order_id"]: None for o in orders}
        for j in order_idx:
            oid, i, d, px, val, buy = rows[j]
            if d > 0:
                if pos[i] + up[i] + d > lim_l[i]:
                    continue
            else:
                if pos[i] - dn[i] + d < -lim_s[i]:
                    continue
            ok = True
            gs = self.groups_of[i]
            for gk in gs:
                c = self.G[gk, i] * d
                if c > 0 and gpos[gk] + gup[gk] + c > g_lim[gk]:
                    ok = False; break
                if c < 0 and gpos[gk] - gdn[gk] + c < -g_lim[gk]:
                    ok = False; break
            if not ok:
                continue
            if d > 0:
                up[i] += d
            else:
                dn[i] -= d
            for gk in gs:
                c = self.G[gk, i] * d
                if c > 0:
                    gup[gk] += c
                else:
                    gdn[gk] -= c
            out[oid] = round_quote(px, self.tick[i], "BUY" if buy else "SELL")
        return out

    # ------------------------------------------------------------------------------------------------------------
    def hedge(self, market, portfolio):
        try:
            return self._hedge(market, portfolio)
        except Exception:
            self.failed += 1
            return []

    def _trade(self, trades, i, qty, pos):
        q = float(int(abs(qty) / self.lot[i]) * self.lot[i])
        if q <= 0 or not self.tradable[i]:
            return
        side = "BUY" if qty > 0 else "SELL"
        trades.append((self.prods[i], side, q))
        # our own impact (log), capped loosely
        self.own_I[i] += (q if qty > 0 else -q) / self.liq[i]
        pos[i] += q if qty > 0 else -q

    def _hedge(self, market, portfolio):
        if not self.ready:
            self._setup(market)
        k = self._update(market, portfolio)
        self._tick()
        closing = bool(market.get("closing"))
        posd = portfolio.get("positions", {})
        pos = np.array([float(posd.get(p, 0.0)) for p in self.prods])
        trades = []
        if closing:
            # trade inside the session limits (end checkpoint)
            tl, ts = self.end_frac * self.sl, self.end_frac * self.ssh
        else:
            lim_l, lim_s = self._limits(k)
            tl = np.minimum(self.hedge_frac * self.il, lim_l / self.cap_frac * self.hedge_frac)
            ts = np.minimum(self.hedge_frac * self.ish, lim_s / self.cap_frac * self.hedge_frac)
        over = np.nonzero((pos > tl + 1e-9) | (pos < -ts - 1e-9))[0]
        for i in over:
            if pos[i] > tl[i]:
                self._trade(trades, i, -(pos[i] - np.floor(tl[i])), pos)
            else:
                self._trade(trades, i, (-pos[i] - np.floor(ts[i])), pos)
        # group limits: bring each group inside hedge_frac x its interval limit (session limit when closing)
        if len(self.g_il):
            glim = (self.end_frac * self.g_l) if closing else self.hedge_frac * np.minimum(self.g_il, self.g_mr)
            gpos = self.G @ pos
            for gk in np.nonzero(np.abs(gpos) > glim + 1e-9)[0]:
                ex = abs(gpos[gk]) - glim[gk]
                sgn = 1.0 if gpos[gk] > 0 else -1.0
                # reduce the member with the largest contribution in the group's direction
                members = [i for i in np.nonzero(self.G[gk])[0] if self.G[gk, i] * pos[i] * sgn > 0]
                members.sort(key=lambda i: -abs(self.G[gk, i] * pos[i]))
                for i in members:
                    if ex <= 1e-9:
                        break
                    w = abs(self.G[gk, i])
                    units = min(abs(pos[i]), math.ceil(ex / w))
                    self._trade(trades, i, -units if pos[i] > 0 else units, pos)
                    ex -= units * w
        if self.book and not closing and self.row <= 1:
            self._book(trades, pos, k)
        return trades

    def _book(self, trades, pos, k):
        """Cost-aware exchange alpha: per independent leg, move toward k_liq x (m - fee) / gamma."""
        M = self._expected(k, from_now=True)
        mp = self.beta @ M
        cand = self.ind_rows if not self.book_formula else np.arange(len(self.prods))
        lim_l, lim_s = self._limits(k)
        for i in cand:
            m_ = mp[i]
            fe = self.fee[i]
            if abs(m_) <= fe:
                continue
            tgt = self.liq[i] * (abs(m_) - fe) / self.book_gamma
            tgt = math.copysign(min(tgt, self.book_frac * (lim_l[i] if m_ > 0 else lim_s[i])), m_)
            dq = tgt - pos[i]
            if m_ > 0 and dq >= self.book_min:
                self._trade(trades, i, dq, pos)
            elif m_ < 0 and dq <= -self.book_min:
                self._trade(trades, i, dq, pos)

    def on_customer_result(self, result):
        return None
