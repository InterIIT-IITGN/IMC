
# ----------------------------------------------------------------------------------------------------------------
# helpers (rfq.sdk versions are used when the live kit provides them)
# ----------------------------------------------------------------------------------------------------------------
import operator

_GET_PCS = operator.itemgetter("product_id", "customer_id", "side")
_GET_PQSC = operator.itemgetter("product_id", "quantity", "side", "customer_id")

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


def tick_fraction(tick):
    """A tick as an exact decimal fraction (num, den), den = 10^d, as the sdk's Decimal(str(tick)); NaN if it has none."""
    try:
        from decimal import Decimal
        td = Decimal(str(tick))
        ex = td.as_tuple().exponent
        den = 10 ** (-ex) if ex < 0 else 1
        num = td * den
        if num != num.to_integral_value():
            return float("nan"), float("nan")
        return float(int(num)), float(den)
    except Exception:
        return float("nan"), float("nan")


def round_quotes(px, tick, tnum, tden, buy):
    """round_quote over arrays (list of floats), the same values as the sdk's Decimal rounding: the float quotient
    px / tick is within ~1e-8 of the exact decimal one, so unless it lies within 1e-6 of an integer its ceiling / floor
    is the sdk's tick count, and count x num / den is the correctly rounded float of count x Decimal(tick). The rare
    near-integer quotients (and anything non-finite) go through round_quote itself."""
    if _round_quote is not None:
        try:
            y = px / tick
            n = np.where(buy, np.ceil(y), np.floor(y))
            out = ((n * tnum) / tden).tolist()
            near = ~(np.abs(y - np.rint(y)) > 1e-6 + 1e-13 * np.abs(y))
            if near.any():
                pl = px.tolist(); tl = tick.tolist(); bl = buy.tolist()
                for j in np.nonzero(near)[0].tolist():
                    out[j] = round_quote(pl[j], tl[j], "BUY" if bl[j] else "SELL")
            return out
        except Exception:
            pass
    return [round_quote(p, t, "BUY" if b else "SELL") for p, t, b in zip(px.tolist(), tick.tolist(), buy.tolist())]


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
    def __init__(self,
                 # --- reservation price
                 w_alpha=1.0, skew_bps=6.0, unwind_w=0.0, through_max_bps=40.0, limit_hi_bps=25.0, lim_lo_bps=3.0,
                 # --- margin: competitive learner (Kaplan-Meier on rival quotes) or fixed edge
                 learner=True, edge_bps=2.0, grid_lo=-40, grid_hi=40, prior_n=20.0, prior_lo=-5.0, prior_hi=15.0,
                 forget=0.9995, tie_win=0.5, min_value_bps=0.0,
                 # --- points: value of a filled order (currency) and of notional (bps)
                 order_bonus=0.0, vol_bonus_bps=0.0,
                 # --- limits
                 cap_frac=0.9, hedge_frac=0.95, end_intervals=6, end_frac=0.9,
                 # --- signal
                 horizon=4, prior_strength=600.0, new_prior_strength=40.0, learn=True, vol_scale=1.0, alpha_scale=1.0,
                 roster=None,
                 # --- exchange alpha book
                 book=True, book_gamma=2.0, book_frac=0.8, book_min=2, book_formula=False, book_rows=(0,), book_lambda=0.5, book_chunks=3,
                 # --- hedging mode: "limits" (only for limits) or "flatten" (every fill hedged at once)
                 hedge_mode="limits",
                 # --- fair value: "own" (screen less tracked impact), "blend" (formula products: mix with legs formula) or
                 #     "hybrid" (anchor every product on robust formula-implied legs; tracked fair may deviate by hyb_clip_bps)
                 fair_mode="own", blend=0.5, hyb_clip_bps=4.0, hyb_gap_bps=2.0, hyb_iters=3, hyb_huber=2.5, hyb_leg_w=0.1,
                 # --- events: scale capacity on products exposed to an announced window; event_mode "informed" = customers'
                 #     sides include the event jump (the RFQ signal is scaled up and lands on the event leg), "off" = diffusion only
                 event_scale=1.0, event_pad=0, event_mode="off", event_j2=2.0,
                 # --- fade: trade against other dealers' impact when the screen is beyond fair x e^(m +- (fee + margin))
                 fade=False, fade_margin_bps=5.0, fade_k=1.0, fade_min=2, fade_until=2,
                 # --- impact tracking: price changes without a new price_version are dealers' impact
                 impact_track=True, book_vs_screen=True,
                 # --- horizon profile: expected move per lag learned online (prior: flat over `horizon`)
                 profile_learn=True, profile_lags=10, profile_prior=60.0,
                 # --- signal gate: from gate_from intervals on, the expected move is scaled by
                 #     clip((t - gate_t0) / gate_w, 0, 1), t = cumulative t-statistic of realised returns on the RFQ
                 #     signal from the profile learner. Informed customers: t > 5 within ~40 intervals, gate 1. Uninformed
                 #     customers, no alpha live: t ~ N(0, 1), the gate closes and the bot stops trading noise. None = off
                 gate_from=15, gate_t0=1.0, gate_w=1.5,
                 # --- book controller: every row-0 book execution is marked against fair `horizon` intervals later
                 #     (net of the price paid and the fee). From bk_from intervals on, the book is scaled by
                 #     clip((t - bk_t0) / bk_w, bk_floor, 1), t = running total / its sd. Solo the book earns and t
                 #     grows; in a crowd racing the same signal the impact eats the alpha, t ~ 0 and the book shrinks
                 #     to bk_floor (it keeps sampling, so it reopens if the crowd thins). None = off
                 bk_from=20, bk_t0=0.0, bk_w=2.0, bk_floor=0.25,
                 # --- impact decay: expected decay of a trade with a lognormal half-life (sigma hl_sigma); 0 = exponential
                 hl_sigma=0.4, impact_ages=240, unc_z=1.0,
                 # --- crowd: others' impact in our signal's direction, relative to our own book trading
                 crowd_w=0.0, crowd_alpha=0.1, crowd_max=8.0,
                 # --- bonus budget: realised flow PnL (fill vs fair `horizon` intervals later) may fall at most
                 #     bonus_budget per interval below zero; beyond that the bonuses fade out (None = off)
                 bonus_budget=None, budget_band=20.0,
                 # --- raj_r7: customer-aware bonuses. The order/volume bonus is scaled by the customer's LEARNED accuracy x:
                 #     x >= smart_cut -> smart_mult (default 0: never subsidise informed flow against us),
                 #     x <= dumb_cut -> dumb_mult; None = off (Kalp's uniform bonus)
                 smart_cut=None, smart_mult=0.0, dumb_cut=None, dumb_mult=1.0,
                 # --- latency: at an interval's first row only ingest the RFQs (no quotes), so book orders leave sooner
                 fast_row0=True,
                 # --- live runner: send the row-0 alpha book from on_market(), the first callback after a match
                 #     (before quote(), the fills and one on_customer_result() per RFQ); hedge() then only adds what the
                 #     customer fills changed
                 early_book=True,
                 # --- flow-share controller (points: half the round's points are customer volume and orders). If our
                 #     share of all RFQs (EWMA) is below share_target, the order/volume bonuses grow by share_gain per
                 #     interval up to boost_max; above it they ease back to 1. Hard budget: the realised flow PnL (marked
                 #     5 intervals later) may lose at most bonus_budget per interval + loss_frac x the positive running PnL
                 share_target=None, share_gain=0.15, boost_max=5.0, share_mem=0.7, loss_frac=0.0,
                 # --- only the last quote before the match counts, and {} keeps our quotes: mid-interval price updates
                 #     skip the re-quote (so hedge()'s fade trades go out sooner) until row quote_from_row, or until
                 #     quote_time_frac of the interval has passed on the wall clock (0 = re-quote on every update)
                 quote_from_row=7, quote_time_frac=0.6):
        self.w_alpha = w_alpha; self.skew_bps = skew_bps; self.unwind_w = unwind_w
        self.through_max_bps = through_max_bps; self.limit_hi_bps = limit_hi_bps; self.lim_lo_bps = lim_lo_bps
        self.learner = learner; self.edge_bps = edge_bps
        self.E = np.arange(grid_lo, grid_hi + 1, 1.0)
        self.E0 = float(self.E[0]); self.nE = len(self.E)
        self.prior_n, self.prior_lo, self.prior_hi = prior_n, prior_lo, prior_hi
        self.forget = forget; self.tie_win = tie_win; self.min_value_bps = min_value_bps
        self.order_bonus = order_bonus; self.vol_bonus_bps = vol_bonus_bps
        self.cap_frac = cap_frac; self.cap_frac0 = cap_frac; self.hedge_frac = hedge_frac; self.end_intervals = end_intervals; self.end_frac = end_frac
        self.horizon = horizon; self.prior_strength = prior_strength; self.new_prior_strength = new_prior_strength
        self.learn = learn; self.vol_scale = vol_scale; self.alpha_scale = alpha_scale
        self.roster = dict(ROSTER_R7 if roster is None else roster)
        self.book = book; self.book_gamma = book_gamma; self.book_frac = book_frac; self.book_min = book_min
        self.book_formula = book_formula; self.book_rows = tuple(book_rows)
        self.book_lambda = book_lambda    # book orders: average fill at most fair x e^(lambda (|m| - fee)); None = no limit
        self.book_chunks = book_chunks    # split each book order into this many limit-priced chunks
        self.expect_pos = None
        self.hedge_mode = hedge_mode
        self.fair_mode = fair_mode; self.blend = blend
        self.hyb_clip = hyb_clip_bps * 1e-4; self.hyb_gap = hyb_gap_bps * 1e-4; self.hyb_iters = int(hyb_iters)
        self.hyb_huber = hyb_huber; self.hyb_leg_w = hyb_leg_w; self.legs_hat = None
        self.event_scale = event_scale; self.event_pad = event_pad
        self.event_mode = event_mode; self.event_j2 = event_j2
        self.fade = fade; self.fade_margin = fade_margin_bps * 1e-4; self.fade_k = fade_k; self.fade_min = fade_min
        self.fade_until = int(fade_until); self.screen = None
        self.impact_track = impact_track; self.book_vs_screen = book_vs_screen
        self.profile_learn = profile_learn; self.J = max(int(profile_lags), int(horizon))
        self.profile_prior = profile_prior
        self.gate_from = gate_from; self.gate_t0 = gate_t0; self.gate_w = gate_w; self.sig_gate = 1.0; self.sig_t = 0.0
        self.bk_from = bk_from; self.bk_t0 = bk_t0; self.bk_w = bk_w; self.bk_floor = bk_floor
        self.book_scale = 1.0; self.bk_t = 0.0; self.bk_sum = 0.0; self.bk_var = 0.0; self.bk_n = 0; self.bk_pending = []
        self.hl_sigma = hl_sigma; self.AGES = int(impact_ages); self.unc_z = unc_z
        self.crowd_w = crowd_w; self.crowd_alpha = crowd_alpha; self.crowd_max = crowd_max
        self.crowd = 0.0; self.c_others = None; self.c_own = 0.0; self.c_sign = None; self.c_pend = None
        self.bonus_budget = bonus_budget; self.budget_band = budget_band
        self.smart_cut = smart_cut; self.smart_mult = smart_mult; self.dumb_cut = dumb_cut; self.dumb_mult = dumb_mult
        self.fast_row0 = fast_row0
        self.early_book = early_book; self.om_k = None; self.om_base = None; self.cust_delta = None
        self.om_pending = False; self.om_int = None
        # our trade batches sent but not yet acknowledged (FIFO, the exchange acks in order): [{i: signed qty}, time sent,
        # acks still due, is the on_market() batch]. The runner calls quote() and on_market() while they are in flight, and
        # the portfolio it passes does not include them yet: limits must count them (worst case: all, or none, fill)
        self.infl = []
        self._hk = None; self.pend_b = None; self.pend_s = None; self.seq_books = 0
        self.quote_from_row = quote_from_row; self.quote_time_frac = quote_time_frac
        self.t_int = 0.0; self.int_secs = 5.0; self.quoted_k = None
        self._gc = None
        try:                                # no garbage-collector pauses between a market and our book: collections
            import gc                       # run in the housekeeping of each interval instead
            gc.disable()
            self._gc = gc
        except Exception:
            self._gc = None
        self.share_target = share_target; self.share_gain = share_gain; self.boost_max = boost_max
        self.share_mem = share_mem; self.loss_frac = loss_frac
        self.boost = 1.0; self.share = None; self.n_res = 0; self.n_won = 0; self.pnl_now = 0.0
        self.flow_pnl = 0.0; self.fl_pending = []; self.bmul = 1.0; self.k0 = None
        self.c_prior = np.array([SQRT_2_PI / math.sqrt(horizon) if j < horizon else 0.0 for j in range(self.J)])
        self.c = self.c_prior.copy()
        self.p_num = np.zeros(self.J); self.p_den = np.zeros(self.J); self.p_ints = 0
        self.p_hist = {}                  # interval -> (product idx, signal units, sigma_p)
        self.lf_start = {}                # interval -> log fair at its first call
        self.km = {}; self.surv = {}; self.qlog = {}
        self.ready = False
        self.failed = 0
        self.checked = False; self.static_sig = None
        # deferred work: the bookkeeping of the last on_market() / hedge() batch, done at the start of the next callback
        # (after the runner has the trades), and the impact parts on_market() does not need (_imp_full)
        self._post = None; self._imp_lazy = None; self._seen_k = {}; self._q_k = None; self._q_live = set()
        # quote() constants (same expressions as the per-call ones they replace)
        self._cust_ok = np.clip((self.limit_hi_bps - self.E) / max(self.limit_hi_bps - self.lim_lo_bps, 1e-9), 0.0, 1.0)
        self._thr_ok = self.E >= -self.through_max_bps
        self._Pb = 1.0 + 1.0 * self.E * 1e-4
        self._Ps = 1.0 + -1.0 * self.E * 1e-4
        try:
            self._presetup()
        except Exception:
            self.ready = False
        if self._gc is not None:
            try:                            # everything alive now (module, specs, setup) is permanent: the per-interval
                self._gc.collect()          # collections only scan what the session creates
                self._gc.freeze()
            except Exception:
                pass

    SIG_FIELDS = ("tick_size", "lot_size", "liquidity", "impact_half_life", "fee_rate", "fee_per_unit", "interval_max_long", "interval_max_short", "max_long", "max_short", "max_risk")

    def _sig(self, products, groups):
        out = []
        for q in sorted(products):
            v = products[q] or {}
            out.append((q,) + tuple(float(v.get(f) or 0.0) for f in self.SIG_FIELDS))
        gs = tuple(sorted((str(g.get("group_id")), float(g.get("interval_limit") or 0.0), float(g.get("max_risk") or 0.0),
                           len(g.get("weights") or {})) for g in (groups or [])))
        return tuple(out), gs

    def _presetup(self):
        """The one-off setup from the embedded specs, inside Dealer() (10 s budget) rather than the first callback."""
        try:
            S = SPECS_R7
        except NameError:
            return
        flds = [f for f in S if f != "ids"]
        products = {q: {f: S[f][j] for f in flds} for j, q in enumerate(S["ids"])}
        self._setup({"products": products, "groups": None, "round": {}, "events": []})
        self.static_sig = self._sig(products, parse_groups(GROUPS_R7))

    def _ensure(self, market):
        """First market: check the live products and groups match the embedded ones (else a full setup), then read
        the session's own information (length, breaches, events)."""
        if not self.ready:
            self._setup(market); self.checked = True
            return
        if self.checked:
            return
        self.checked = True
        try:
            groups = market.get("groups")
            same = self.static_sig is not None and self._sig(market.get("products") or {}, groups or parse_groups(GROUPS_R7)) == self.static_sig
        except Exception:
            same = False
        if not same:
            self._setup(market)
        else:
            self._market_info(market)

    # ------------------------------------------------------------------------------------------------------------
    def _setup(self, market):
        prods = sorted(market["products"])
        self.prods = prods
        self.ix = {p: i for i, p in enumerate(prods)}
        n = len(prods)
        rules = {p: f for p, f in parse_rules(RULES_R7).items() if p in self.ix}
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
        spec = market["products"]

        def g(key, d):
            out = []
            for p in prods:
                v = spec[p].get(key, d)
                out.append(float(d if v is None else v))
            return np.array(out)

        self.tick = g("tick_size", 0.01); self.lot = g("lot_size", 1.0)
        self.liq = g("liquidity", 1e9); self.hl = g("impact_half_life", 10.0)
        self.fee = g("fee_rate", 0.0); self.fee_u = g("fee_per_unit", 0.0)
        self.il = g("interval_max_long", 1e9); self.ish = g("interval_max_short", 1e9)
        self.sl = g("max_long", 1e9); self.ssh = g("max_short", 1e9)
        self.mr = g("max_risk", 1e9)
        self.tradable = np.array([bool(spec[p].get("tradable_against_exchange", True)) for p in prods])
        # Python-float copies for the scalar code (_trade, quote()'s sequential pass): same values, no numpy scalars
        self.il_l = self.il.tolist(); self.ish_l = self.ish.tolist(); self.mr_l = self.mr.tolist()
        self.liq_l = self.liq.tolist(); self.lot_l = self.lot.tolist(); self.tradable_l = self.tradable.tolist()
        self.fee_l = self.fee.tolist()
        tf = [tick_fraction(t) for t in self.tick.tolist()]
        self.tnum = np.array([a for a, _ in tf]); self.tden = np.array([b for _, b in tf])
        self.eye_reg = 1e-9 * np.eye(len(indep))
        groups = None
        try:
            if _risk_groups is not None:
                groups = _risk_groups(market)
        except Exception:
            groups = None
        if not groups:
            groups = market.get("groups") or market.get("risk_groups") or parse_groups(GROUPS_R7)
        groups = [gr for gr in groups if all(p in self.ix for p in gr.get("weights", {}))]
        self.G = np.zeros((len(groups), n))
        for k, gr in enumerate(groups):
            for p, w in gr["weights"].items():
                self.G[k, self.ix[p]] = float(w)
        self.g_il = np.array([float(gr.get("interval_limit", 1e9)) for gr in groups])
        self.g_l = np.array([float(gr.get("limit", 1e9)) for gr in groups])
        self.g_mr = np.array([float(gr.get("max_risk", 1e9)) for gr in groups])
        self.groups_of = [np.nonzero(self.G[:, i])[0] for i in range(n)]
        self.groups_w = [[(int(g), float(self.G[g, i])) for g in self.groups_of[i]] for i in range(n)]
        self.G_rows = [self.G[g] for g in range(len(groups))]          # row views for the per-trade group dot products
        self.capg_mr = (0.999 * self.g_mr).tolist(); self._capg_c = None
        self.Gp = np.maximum(self.G, 0.0); self.Gm = np.maximum(-self.G, 0.0)
        vol = np.array([VOL_BPS_R7.get(p, 30.0) for p in indep]) / 1e4 * self.vol_scale
        self.var_int = 10.0 * vol ** 2
        self.BUF = 32
        self.A = np.zeros((self.BUF, m))               # expected log return of each leg during interval (mod BUF)
        self.Aev = np.zeros((self.BUF, m))             # expected event jump landing at the START of interval (mod BUF)
        self.seen = set()
        self.last_k = None
        self.row = 0
        self.own_I = np.zeros(n)                       # estimated outstanding log impact (ours, + others' if tracked)
        # impact by birth row (ring of AGES rows) and its expected remaining fraction by age
        self.Rimp = np.zeros((n, self.AGES)); self.grow = 0
        self.tick_secs = 0.5                           # seconds per price row (10 rows per interval; the live
        self._decay_tables(self.tick_secs)             # interval_seconds re-derives it in _market_info)
        self.I_sd = np.zeros(n)
        self.own_only = np.zeros(n)                    # impact of our own trades only (same decay model)
        self.Rown = np.zeros((n, self.AGES))
        self.last_version = None; self.exp_screen = None; self.k_version = None
        self.vscale = 1.0; self.vacc = 0.0; self.last_k_seen = None
        self.fair = None
        self.pending = []
        self.cstats = {}; self._xs = {}
        # direct-legs formula for the blended fair (n x n: only built for fair_mode "blend")
        self.D = None
        if self.fair_mode == "blend":
            self.D = np.zeros((n, n))
            for p, f in rules.items():
                for q, w in f.items():
                    self.D[self.ix[p], self.ix[q]] = w
        self.gap = np.zeros(n)                         # EWMA of log(price / legs formula) for formula products
        self._market_info(market)
        self.ready = True

    def _decay_tables(self, tick_secs):
        """Expected remaining fraction (and its variance) of a trade's impact by age in rows, for a lognormal
        half-life (seconds) around the published mean. Rows are tick_secs apart."""
        ages = np.arange(self.AGES) * float(tick_secs)
        if self.hl_sigma > 0:
            z, w = np.polynomial.hermite_e.hermegauss(15)
            w = w / w.sum()
            h = self.hl[:, None] * np.exp(self.hl_sigma * z[None, :] - self.hl_sigma ** 2 / 2)   # n x nodes
            # in blocks of products (identical values; peak memory 1.4 MB instead of 8.6 MB for the n x nodes x ages cube)
            Fdec = np.empty((len(self.hl), self.AGES)); Vdec = np.empty_like(Fdec)
            for a in range(0, len(self.hl), 25):
                dec = 0.5 ** (ages[None, None, :] / h[a:a + 25, :, None])
                Fdec[a:a + 25] = np.einsum('k,nka->na', w, dec)
                Vdec[a:a + 25] = np.maximum(np.einsum('k,nka->na', w, dec ** 2) - Fdec[a:a + 25] ** 2, 0.0)
            del dec
        else:
            Fdec = 0.5 ** (ages[None, :] / self.hl[:, None])
            Vdec = np.zeros_like(Fdec)
        # column j of the ring holds age (grow - j) mod AGES: reversed + doubled tables turn that gather into a slice
        self.FR2 = np.ascontiguousarray(np.concatenate([Fdec[:, ::-1], Fdec[:, ::-1]], axis=1))
        self.VR2 = np.ascontiguousarray(np.concatenate([Vdec[:, ::-1], Vdec[:, ::-1]], axis=1))
        self.own_dec = 0.5 ** (float(tick_secs) / self.hl)

    def _market_info(self, market):
        """The session's own information: length, max breaches, announced events, seconds per price row."""
        try:                                # the live interval length (10 price rows per interval in every round kit)
            secs = float(market.get("interval_seconds") or 0.0)
            if secs > 0:
                ts = secs / 10.0
                if abs(ts - self.tick_secs) > 1e-3 * self.tick_secs:
                    self.tick_secs = ts
                    self._decay_tables(ts)
        except Exception:
            pass
        info = {}
        try:
            info = _round_info(market) if _round_info is not None else (market.get("round") or {})
        except Exception:
            info = market.get("round") or {}
        self.n_int = int(info.get("NUM_INTERVALS", 400) or 400)
        self.max_breaches = int(info.get("MAX_BREACHES", 10) or 10)
        # events: exposure of each product to each announced event leg
        self.events = []
        try:
            evs = _price_events(market) if _price_events is not None else (market.get("events") or [])
        except Exception:
            evs = market.get("events") or []
        for e in evs or []:
            p = e.get("product_id")
            if p in self.iix:
                self.events.append((self.iix[p], int(e.get("first_interval", 0)), int(e.get("last_interval", 0)),
                                    float(e.get("mean_abs_pct", 0.0))))

    # ------------------------------------------------------------------------------------------------------------
    def _arr(self, d, default):
        """Values of a {product: number} dict in self.prods order. The exchange sends every product in order, so one
        fromiter replaces 300 lookups; anything else takes the per-product path."""
        n = len(self.prods)
        if d is not None and len(d) == n:
            try:
                if list(d) == self.prods:
                    return np.fromiter(d.values(), dtype=float, count=n)
            except Exception:
                pass
        g = (d or {}).get
        return np.array([float(g(q, default)) for q in self.prods])

    def _house(self, hk, portfolio):
        """Per-interval housekeeping that the alpha book does not need: customer-accuracy stats, realised flow PnL,
        the flow-share controller and budget, the horizon-profile learner. on_market() defers it to the next call."""
        k, lfair = hk
        self._resolve(k)
        if self.fl_pending and self.fair is not None:
            keep = []
            for item in self.fl_pending:
                if item[0] <= k:
                    _, ii, sq, pr = item
                    if np.isfinite(self.fair[ii]):
                        self.flow_pnl += sq * (self.fair[ii] - pr)
                else:
                    keep.append(item)
            self.fl_pending = keep
        if self.bk_pending and self.fair is not None:
            keep = []
            for item in self.bk_pending:
                if item[0] <= k:
                    _, ii, sq, pr, fee = item
                    f = self.fair[ii]
                    if np.isfinite(f):
                        self.bk_sum += sq * (f - pr) - fee
                        self.bk_var += (sq * pr) ** 2 * float(self.var_p[ii]) * self.horizon
                        self.bk_n += 1
                else:
                    keep.append(item)
            self.bk_pending = keep
        if self.bk_from is not None and self.k0 is not None and k - self.k0 >= int(self.bk_from) and self.bk_var > 0:
            self.bk_t = self.bk_sum / math.sqrt(self.bk_var)
            self.book_scale = min(1.0, max(float(self.bk_floor), (self.bk_t - self.bk_t0) / max(self.bk_w, 1e-9)))
        if self.share_target is not None and self.n_res > 0:
            r = self.n_won / self.n_res
            self.share = r if self.share is None else self.share_mem * self.share + (1 - self.share_mem) * r
            if self.share < self.share_target:
                self.boost = min(self.boost_max, self.boost * (1.0 + self.share_gain))
            else:
                self.boost = max(1.0, self.boost * (1.0 - 0.5 * self.share_gain))
        self.n_res = 0; self.n_won = 0
        if self.bonus_budget:
            try:
                pv = portfolio.get("pnl")
                if pv is None:
                    pv = float(portfolio.get("cash", 0.0))
                    if self.fair is not None:
                        posd = portfolio.get("positions", {})
                        pv += sum(float(q) * float(self.fair[self.ix[p]]) for p, q in posd.items()
                                  if p in self.ix and np.isfinite(self.fair[self.ix[p]]))
                self.pnl_now = float(pv)
            except Exception:
                pass
            allow = self.bonus_budget * (k - self.k0) + self.loss_frac * max(self.pnl_now, 0.0)
            slack = self.flow_pnl + allow
            fade = 1.0 if slack >= 0 else max(0.0, 1.0 + slack / (self.bonus_budget * self.budget_band))
            self.bmul = self.boost * fade
        else:
            self.bmul = self.boost
        if self.profile_learn and lfair is not None:
            self._learn_profile(k, lfair)
        if self._gc is not None:
            try:
                self._gc.collect(2 if k % 25 == 0 else 1)
            except Exception:
                pass

    def _update(self, market, portfolio, fast=False):
        k = int(market.get("interval_id", 0) or 0)
        try:                                # max-risk breaches so far: from the 3rd, use 5% less of every cap per breach
            nb = int(_breach_count(portfolio)) if _breach_count is not None else int(portfolio.get("breach_count", 0) or 0)
            self.cap_frac = self.cap_frac0 * max(0.6, 1.0 - 0.05 * max(nb - 2, 0))
        except Exception:
            pass
        ver = market.get("price_version")
        try:
            ver = int(ver) if ver is not None else None
        except Exception:
            ver = None
        new_interval = k != self.last_k
        if new_interval:
            self.expect_pos = None             # customer fills land at the match: start a new reconciliation
            if self.last_k is not None:
                for kk in range(self.last_k, k):
                    self.A[kk % self.BUF] = 0.0
                    self.Aev[kk % self.BUF] = 0.0
            self.last_k = k
            if self.forget < 1.0:
                for a in self.km.values():
                    a[0] *= self.forget; a[1] *= self.forget
                self.surv = {}
            if len(self.qlog) > 20000:
                self.qlog = {}
        screen = self._arr(market["prices"], np.nan)
        # clock and impact decay: by price_version steps when available, else by calls
        if new_interval and ver is not None and self.k_version is not None and ver > self.k_version:
            vpi = (ver - self.k_version) / max(k - (self.last_k_seen or k - 1), 1)
            # more than ~10 versions per interval: versions also move on trades; rescale steps to rows
            self.vscale = 1.0 if vpi <= 10.5 else 10.0 / vpi
        if ver is not None and self.last_version is not None:
            self.vacc += max(ver - self.last_version, 0) * self.vscale
            steps = int(self.vacc)
            self.vacc -= steps
        else:
            steps = 0 if (self.last_version is None and ver is not None) else (1 if not new_interval else 1)
        if ver is None and not new_interval:
            steps = 0          # without versions the hedge-call clock (_tick) decays
        if steps:
            self._imp_advance(steps, lazy=fast)       # on_market(): own_I now, I_sd / own_only before they are used
        if new_interval:
            self.k_version = ver
            self.last_k_seen = k
            self.row = 0
            self.t_int = time.monotonic()
            try:
                self.int_secs = float(market.get("interval_seconds") or 5.0)
            except Exception:
                self.int_secs = 5.0
        elif ver is not None and self.k_version is not None:
            self.row = int(min(max((ver - self.k_version) * self.vscale, 0), 9))
        if (self.impact_track and ver is not None and ver == self.last_version and self.exp_screen is not None
                and not self.om_pending):
            ok = np.isfinite(screen) & np.isfinite(self.exp_screen) & (self.exp_screen > 0) & (screen > 0)
            chg = np.zeros(len(screen))
            chg[ok] = np.log(screen[ok] / self.exp_screen[ok])
            thr = 0.6 * self.tick / np.maximum(np.where(ok, screen, 1.0), 1e-9)
            chg[np.abs(chg) < thr] = 0.0
            self._imp_add(chg)
            if self.c_others is not None:
                self.c_others += chg
        self.last_version = ver
        self.exp_screen = screen.copy()
        self.screen = screen
        if new_interval:
            if self.k0 is None:
                self.k0 = k
            if self._hk is not None:                       # a deferred interval that no later call picked up
                hk0 = self._hk; self._hk = None
                self._house(hk0, portfolio)
            if self.c_sign is not None and self.c_others is not None and self.c_own > 1e-9:
                ratio = float((self.c_others * self.c_sign).sum()) / self.c_own
                ratio = min(max(ratio, 0.0), self.crowd_max)
                self.crowd = (1 - self.crowd_alpha) * self.crowd + self.crowd_alpha * ratio
            self.c_others = np.zeros(len(self.prods)); self.c_own = 0.0; self.c_sign = None
            hk = (k, (screen * np.exp(-self.own_I)) if self.profile_learn else None)
            if fast:
                self._hk = hk                              # on_market(): the next callback does the housekeeping
            else:
                self._house(hk, portfolio)
        elif self._hk is not None and not fast:
            hk0 = self._hk; self._hk = None
            self._house(hk0, portfolio)
        fair = screen * np.exp(-self.own_I)
        if self.fair_mode == "cheat" and market.get("_fair_true"):
            ft = market["_fair_true"]
            fair = np.array([float(ft.get(p, np.nan)) for p in self.prods])
        if self.fair_mode == "hybrid":
            fair = self._hybrid(fair, 1 if fast else None)       # warm-started 0.5 s ago: one reweighting is enough
        if self.fair_mode == "blend":
            legs = self.D @ np.where(np.isfinite(fair), fair, 0.0)
            ok = ~self.is_ind & (legs > 0) & np.isfinite(fair)
            g = np.log(np.where(ok, fair / np.where(legs > 0, legs, 1.0), 1.0))
            self.gap = np.where(ok, 0.9 * self.gap + 0.1 * g, self.gap)
            alt = legs * np.exp(self.gap)
            fair = np.where(ok, (1 - self.blend) * fair + self.blend * alt, fair)
        bad = ~np.isfinite(fair) | (fair <= 0)
        if bad.any() and self.fair is not None:
            fair[bad] = self.fair[bad]
        self.fair = fair
        fi = fair[self.ind_rows]
        self.beta = self.W * fi[None, :] / np.maximum(fair[:, None], 1e-9)
        self.var_p = (self.beta ** 2) @ self.var_int
        return k


    def _hybrid(self, tr, iters=None):
        """Robust (Huber) weighted LS of all products' tracked prices on the independent legs (formula products pin
        each leg within ~2 bps), then every product's fair = formula-implied anchor x e^(clip(tracked deviation))."""
        ok = np.isfinite(tr) & (tr > 0)
        allok = bool(ok.all())                          # the normal case: the masks below are no-ops, skip them
        if not allok and ok.sum() < len(self.indep):
            return tr
        gap = self.hyb_gap
        if allok:
            y = tr
            w0 = 1.0 / (tr * gap)
        else:
            y = np.where(ok, tr, 0.0)
            w0 = np.where(ok, 1.0 / (np.where(ok, tr, 1.0) * gap), 0.0)
        w0[self.ind_rows] *= self.hyb_leg_w             # a leg's own (possibly crowd-impacted) screen
        W = self.W
        est = self.legs_hat
        if est is None or not np.all(np.isfinite(est)):
            est = np.where(ok[self.ind_rows], tr[self.ind_rows], 1.0)
        huber = self.hyb_huber; reg = self.eye_reg
        for _ in range(max(self.hyb_iters if iters is None else iters, 1)):
            fit = W @ est
            if allok:
                res = np.where(fit > 0, np.log(y / np.maximum(fit, 1e-12)) / gap, 0.0)
            else:
                res = np.where(ok & (fit > 0), np.log(np.where(ok, y, 1.0) / np.maximum(fit, 1e-12)) / gap, 0.0)
            hw = np.minimum(1.0, huber / np.maximum(np.abs(res), 1e-9))
            w = w0 * hw
            A = W * w[:, None]
            AtA = A.T @ A + reg
            new = np.linalg.solve(AtA, A.T @ (y * w))
            if not np.all(np.isfinite(new)) or np.any(new <= 0):
                break
            est = new
        self.legs_hat = est
        anchor = W @ est
        c = self.hyb_clip
        if allok and bool((anchor > 0).all()):
            dev = np.minimum(np.maximum(np.log(tr / anchor), -c), c)
            return anchor * np.exp(dev)
        good = ok & (anchor > 0)
        dev = np.clip(np.log(np.where(good, tr, 1.0) / np.where(good, anchor, 1.0)), -c, c)
        return np.where(good, anchor * np.exp(dev), tr)

    def _event_parts(self, k):
        """Extra variance per leg from announced events that may land inside (k, k + horizon], and their landings."""
        h = self.horizon
        ev = np.zeros(len(self.indep)); parts = []
        for j, a, b, mu in self.events:
            Ls = [L for L in range(max(a, k + 1), min(b, k + h) + 1)]
            if not Ls or mu <= 0:
                continue
            p = len(Ls) / max(b - a + 1, 1)
            v = p * self.event_j2 * (mu / 100.0) ** 2
            ev[j] += v
            parts.append((j, v, Ls))
        return ev, parts

    # ---- impact estimate by birth row
    def _imp_eval(self, lazy=False):
        """Outstanding impact from the ring. lazy: own_I only (what the alpha book needs); own_only and I_sd follow in
        _imp_full() from the same ring, before the ring changes or they are read (identical values)."""
        A = self.AGES
        off = A - 1 - (self.grow % A)
        F = self.FR2[:, off:off + A]
        R = self.Rimp
        self.own_I = np.einsum("ij,ij->i", R, F)
        if lazy:
            self._imp_lazy = off
            return
        self._imp_lazy = None
        if self.fade:
            self.own_only = np.einsum("ij,ij->i", self.Rown, F)
        self.I_sd = np.sqrt(np.einsum("ij,ij->i", R * R, self.VR2[:, off:off + A]))

    def _imp_full(self):
        off = self._imp_lazy
        if off is None:
            return
        self._imp_lazy = None
        A = self.AGES
        R = self.Rimp
        if self.fade:
            self.own_only = np.einsum("ij,ij->i", self.Rown, self.FR2[:, off:off + A])
        self.I_sd = np.sqrt(np.einsum("ij,ij->i", R * R, self.VR2[:, off:off + A]))

    def _imp_advance(self, steps, lazy=False):
        steps = int(min(steps, self.AGES))
        for _ in range(steps):
            self.grow += 1
            self.Rimp[:, self.grow % self.AGES] = 0.0
            self.Rown[:, self.grow % self.AGES] = 0.0
        self._imp_eval(lazy)

    def _imp_add(self, vec):
        if self._imp_lazy is not None:
            self._imp_full()
        self.Rimp[:, self.grow % self.AGES] += vec
        self.own_I = self.own_I + vec

    def _imp_add_one(self, i, a):
        if self._imp_lazy is not None:
            self._imp_full()
        self.Rimp[i, self.grow % self.AGES] += a
        self.own_I[i] += a

    def _tick(self):
        if self.last_version is None and self.row < 9:
            self.row += 1
            self._imp_advance(1)

    def _bmult(self, cust):
        """raj_r7: bonus multiplier for this customer from its learned accuracy."""
        if self.smart_cut is None and self.dumb_cut is None:
            return 1.0
        try:
            x = self._x(cust)
        except Exception:
            return 1.0
        if self.smart_cut is not None and x >= self.smart_cut:
            return self.smart_mult
        if self.dumb_cut is not None and x <= self.dumb_cut:
            return self.dumb_mult
        return 1.0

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
        cstats = self.cstats
        for item in self.pending:
            if item[0] <= k:
                _, cs, ia, sd, l0 = item
                for c, d, s in zip(cs, (lf[ia] - l0).tolist(), sd):
                    if d != 0:
                        st = cstats.setdefault(c, [0.0, 0.0])
                        st[0] += 1.0 if (d > 0) == (s > 0) else 0.0
                        st[1] += 1.0
            else:
                keep.append(item)
        self.pending = keep
        self._xs = {}

    def _ingest(self, orders, k):
        seen = self.seen
        try:
            ids = [o["order_id"] for o in orders]
        except Exception:
            ids = [o.get("order_id") for o in orders]
        if seen.issuperset(ids):                          # every later call of the interval: nothing new
            return
        new = [o for o, x in zip(orders, ids) if x not in seen]
        new_ids = [x for x in ids if x not in seen]
        seen.update(new_ids)
        # RFQ ids live one interval: keep those of this interval and the last (a reconnect resends the current ones)
        sk = self._seen_k
        sk.setdefault(k, []).extend(new_ids)
        for kk in [kk for kk in sk if kk < k - 1]:
            seen.difference_update(sk.pop(kk))
        if len(self.seen) > 200000:
            self.seen = set(o.get("order_id") for o in orders); self._seen_k = {}
        ixg = self.ix.get
        try:
            ps_, cs_, ss_ = zip(*map(_GET_PCS, new))
            pi = [ixg(p, -1) for p in ps_]
            cs = list(cs_)
            sd = [1.0 if s == "BUY" else -1.0 for s in ss_]
        except Exception:
            pi = [ixg(o.get("product_id"), -1) for o in new]
            cs = [o.get("customer_id") for o in new]
            sd = [1.0 if o.get("side") == "BUY" else -1.0 for o in new]
        if -1 in pi:                                      # unknown product: drop those RFQs
            ok = [j for j, i in enumerate(pi) if i >= 0]
            pi = [pi[j] for j in ok]; cs = [cs[j] for j in ok]; sd = [sd[j] for j in ok]
        if not pi:
            return
        xs = self._xs                                     # 2x - 1 per customer, until _resolve() updates the stats
        for c in set(cs):
            if c not in xs:
                xs[c] = 2.0 * self._x(c) - 1.0
        ia = np.array(pi, dtype=int)
        if self.learn:                                    # one batch per call, resolved `horizon` intervals later
            self.pending.append((k + self.horizon, cs, ia, sd, np.log(np.maximum(self.fair[ia], 1e-12))))
        av = np.array([xs[c] for c in cs]) * np.array(sd)
        m = av != 0.0
        if not m.any():
            return
        idx = ia[m]; amp = av[m] * self.alpha_scale
        B = self.beta[idx]
        vp = np.maximum(self.var_p[idx], 1e-12)
        sig = np.sqrt(vp)
        unit = amp * sig                                  # signal in units of one interval's sd of the product
        evd = None
        if self.event_mode == "informed" and self.events:
            ev, parts = self._event_parts(k)
            if parts:
                h = float(self.horizon)
                vtot = h * vp + (B ** 2) @ ev
                unit = unit * np.sqrt(h * vp / np.maximum(vtot, 1e-18))          # the diffusion share shrinks
                amp_tot = amp * SQRT_2_PI * np.sqrt(vtot)                          # E|move| incl. the jump (Gaussian approx)
                tot_e = (B * ev[None, :] / vtot[:, None] * amp_tot[:, None]).sum(0)
                evd = (ev, parts, tot_e)
        proj = B * self.var_int[None, :] / vp[:, None] * unit[:, None]
        tot = proj.sum(0)
        if evd is not None:
            ev, parts, tot_e = evd
            for j, v, Ls in parts:
                amt = tot_e[j] * v / max(ev[j], 1e-18) / len(Ls)
                for L in Ls:                                  # lands at the start of L: after the match of L - 1
                    self.Aev[L % self.BUF, j] += amt
        cj = self.c
        js = np.nonzero(cj != 0.0)[0]
        if self.J <= self.BUF:                            # rows (k + j) mod BUF are distinct: one fancy-index add
            if len(js):
                self.A[(k + js) % self.BUF] += cj[js][:, None] * tot[None, :]
        else:
            for j in js.tolist():
                self.A[(k + j) % self.BUF] += tot * cj[j]
        if self.profile_learn:
            h = self.p_hist.get(k)
            if h is None:
                self.p_hist[k] = (idx, amp, sig)
            else:
                self.p_hist[k] = (np.concatenate([h[0], idx]), np.concatenate([h[1], amp]), np.concatenate([h[2], sig]))


    def _learn_profile(self, k, fair_now):
        """Per-lag regression of realised per-interval log returns on the signals of earlier RFQs."""
        ok = np.isfinite(fair_now) & (fair_now > 0)
        lf = np.where(ok, np.log(np.where(ok, fair_now, 1.0)), np.nan)
        self.lf_start[k] = lf
        prev = self.lf_start.get(k - 1)
        if prev is not None:
            r = lf - prev                                  # return over interval k-1
            for tau in range(k - self.J, k):
                h = self.p_hist.get(tau)
                if h is None:
                    continue
                j = k - 1 - tau
                idx, u, sg = h
                rr = r[idx]
                m = np.isfinite(rr)
                if m.any():
                    self.p_num[j] += float((u[m] * rr[m] / sg[m]).sum())
                    self.p_den[j] += float((u[m] ** 2).sum())
            self.p_ints += 1
            if self.p_ints >= 5:
                w = self.profile_prior * (self.p_den.sum() / max(self.p_ints * self.J, 1)) + 1e-12
                self.c = (self.c_prior * w + self.p_num) / (w + self.p_den)
                self.c = np.maximum(self.c, 0.0)
            if self.gate_from is not None and self.p_ints >= int(self.gate_from):
                h = int(self.horizon)
                den = float(self.p_den[:h].sum())
                self.sig_t = float(self.p_num[:h].sum()) / math.sqrt(max(den, 1e-12)) if den > 0 else 0.0
                self.sig_gate = min(1.0, max(0.0, (self.sig_t - self.gate_t0) / max(self.gate_w, 1e-9)))
        for kk in [kk for kk in self.lf_start if kk < k - self.J - 1]:
            del self.lf_start[kk]
        for kk in [kk for kk in self.p_hist if kk < k - self.J]:
            del self.p_hist[kk]

    def _expected(self, k, from_now=False):
        last = min(k + self.J, self.n_int + 1)
        M = np.zeros(len(self.indep))
        for kk in range(k + 1, last + 1):
            M += self.A[kk % self.BUF]
        if from_now:
            M += self.A[k % self.BUF] * max(0.0, (10 - self.row) / 10.0)
        if self.event_mode == "informed" and self.events:
            for kk in range(k + 1, last + 1):              # jumps still to land (one at the start of k has landed)
                M += self.Aev[kk % self.BUF]
        if self.sig_gate != 1.0:
            M = M * self.sig_gate
        return M

    def _event_factor(self, k):
        """Capacity multiplier per product (1 = normal) around announced event windows."""
        if not self.events or self.event_scale >= 1.0:
            return None
        lf = np.ones(len(self.indep))
        for j, a, b, _ in self.events:
            if a - self.event_pad <= k <= b:
                lf[j] = self.event_scale
        if (lf == 1.0).all():
            return None
        # a product is exposed through any leg in a window, by its share of variance
        share = (self.beta ** 2 * self.var_int[None, :]) / np.maximum(self.var_p[:, None], 1e-12)
        return 1.0 - share @ (1.0 - lf)

    # ------------------------------------------------------------------------------------------------------------
    def _km_arrays(self, c):
        a = self.km.get(c)
        if a is None:
            nb = len(self.E)
            ev = np.zeros(nb); ce = np.zeros(nb)
            mk = (self.E >= self.prior_lo) & (self.E <= self.prior_hi)
            ev[mk] = self.prior_n / max(mk.sum(), 1)
            a = [ev, ce]
            self.km[c] = a
        return a

    def _bin(self, e):
        return int(min(max(round(e - self.E[0]), 0), len(self.E) - 1))

    def _survival(self, c):
        """P(we beat the best rival quote) at each grid edge e (Kaplan-Meier on rival edges, right-censored)."""
        s = self.surv.get(c)
        if s is not None:
            return s
        ev, ce = self._km_arrays(c)
        tot = ev + ce
        at_risk = np.cumsum(tot[::-1])[::-1]
        h = np.where(at_risk > 1e-9, ev / np.maximum(at_risk, 1e-9), 0.0)
        S = np.cumprod(1.0 - h)                    # P(rival edge > e_j)
        S_prev = np.concatenate(([1.0], S[:-1]))   # P(rival edge >= e_j)
        s = S + self.tie_win * (S_prev - S)
        self.surv[c] = s
        return s

    def on_customer_result(self, result):
        if self._post is not None or self._imp_lazy is not None:
            self._flush()
        try:
            self.n_res += 1
            if result.get("traded"):
                self.n_won += 1
            info = self.qlog.pop(result.get("order_id"), None)
            if info is None:
                return None
            c, buy, f, e_us = info[:4]
            if result.get("traded") and len(info) > 4 and self.cust_delta is not None:
                self.cust_delta[info[4]] += -info[5] if buy else info[5]
            if result.get("traded") and len(info) > 4 and result.get("price") is not None:
                self.fl_pending.append(((self.last_k or 0) + self.horizon, info[4],
                                        -info[5] if buy else info[5], float(result["price"])))
            if not self.learner:
                return None
            ev, ce = self._km_arrays(c)
            if result.get("traded"):
                if e_us is not None:
                    ce[self._bin(e_us)] += 1.0
            elif result.get("status") == "filled" and result.get("price") is not None and f > 0:
                p = float(result["price"])
                e = (p / f - 1.0) * 1e4 if buy else (1.0 - p / f) * 1e4
                ev[self._bin(e)] += 1.0
            elif e_us is not None:
                ce[self._bin(e_us)] += 1.0
            self.surv.pop(c, None)
        except Exception:
            pass
        return None

    # ------------------------------------------------------------------------------------------------------------
    def _limits(self, k, closing=False):
        if closing or k > self.n_int - self.end_intervals:
            left = max(self.n_int - k, 0)
            w = left / max(self.end_intervals, 1)
            lo = self.end_frac * self.sl * (1 - w) + self.cap_frac * self.il * w
            sh = self.end_frac * self.ssh * (1 - w) + self.cap_frac * self.ish * w
            return np.minimum(lo, self.cap_frac * self.il), np.minimum(sh, self.cap_frac * self.ish)
        return self.cap_frac * np.minimum(self.il, self.mr), self.cap_frac * np.minimum(self.ish, self.mr)

    def _flush(self):
        """Work deferred off the race path: the bookkeeping of the last on_market() / hedge() batch (after the runner
        has sent it), then the impact parts on_market() skipped. Every callback runs this first, so the state is the
        same as if it had been done at once."""
        try:
            p = self._post
            if p is not None:
                self._post = None
                if p[0] == "om":
                    self._om_post(*p[1:])
                else:
                    self._infl_push(p[1], False, p[2])
            if self._imp_lazy is not None:
                self._imp_full()
        except Exception:
            self.failed += 1

    def quote(self, orders, market, portfolio):
        if self._post is not None or self._imp_lazy is not None:
            self._flush()
        try:
            return self._quote(orders, market, portfolio)
        except Exception:
            self.failed += 1
            try:
                return {o.get("order_id"): None for o in orders}
            except Exception:
                return {}

    def _quote(self, orders, market, portfolio):
        if not orders:
            return {}
        self._ensure(market)
        if self.quote_from_row > 0 and self.k_version is not None:
            try:
                kq = int(market.get("interval_id", 0) or 0); vq = market.get("price_version")
                if kq == self.last_k and kq == self.quoted_k and vq is not None:
                    r = (int(vq) - self.k_version) * self.vscale
                    if 0 < r < self.quote_from_row and                             time.monotonic() - self.t_int < self.quote_time_frac * self.int_secs:
                        return {}                     # keep the quotes we have; hedge() follows at once
            except Exception:
                pass
        k = self._update(market, portfolio)
        self._ingest(orders, k)
        if self.fast_row0 and not self.early_book and self.row == 0 and self.last_version is not None:
            return {}                         # quotes from the next price update; matching uses the latest quote
        if _breach_count is not None:
            try:
                if _breach_count(portfolio) >= self.max_breaches - 1:
                    return {o["order_id"]: None for o in orders}
            except Exception:
                pass
        pos = self._arr(portfolio.get("positions"), 0.0)
        M = self._expected(k)
        mp = self.beta @ M
        lim_l, lim_s = self._limits(k)
        ef = self._event_factor(k)
        if ef is not None:
            lim_l = lim_l * ef; lim_s = lim_s * ef
        fair = self.fair
        E = self.E
        cust_ok = self._cust_ok
        rows = []
        uw = 1.0 if self.hedge_mode == "flatten" else self.unwind_w
        if self.learner and orders and getattr(self, "_vec", True):
            # vectorised over RFQs (same arithmetic as the per-RFQ loop below): quote() runs on every price update
            return self._quote_vec(orders, k, pos, mp, lim_l, lim_s, fair, E, cust_ok, uw)
        for o in orders:
            i = self.ix.get(o.get("product_id"))
            if i is None or not np.isfinite(fair[i]):
                rows.append(None); continue
            q = float(o["quantity"])
            buy = o["side"] == "BUY"
            d = -q if buy else q
            f = fair[i]
            V = f * (1.0 + self.w_alpha * mp[i])
            L = self.il[i] if d > 0 else self.ish[i]
            skew = self.skew_bps * 1e-4 * f * (pos[i] + d / 2.0) / max(L, 1.0)
            R = V - skew
            hc = f * (self.fee[i] + (q + 1.0) / (2.0 * self.liq[i])) + self.fee_u[i]
            uw = 1.0 if self.hedge_mode == "flatten" else self.unwind_w
            uc = self.unc_z * self.I_sd[i] * f
            Rb = (R + uw * hc + uc) if buy else (R - uw * hc - uc)
            c = o.get("customer_id")
            if self.learner:
                price = f * (1 + E * 1e-4) if buy else f * (1 - E * 1e-4)
                val = (price - Rb) if buy else (Rb - price)
                bonus = self.bmul * self._bmult(c) * (self.order_bonus + self.vol_bonus_bps * 1e-4 * q * price)
                obj = (q * val + bonus) * (self._survival(c) * cust_ok)
                okm = (q * val + bonus >= self.min_value_bps * 1e-4 * f * q) & (E >= -self.through_max_bps)
                obj = np.where(okm, obj, -np.inf)
                jb = int(np.argmax(obj))
                if not np.isfinite(obj[jb]) or obj[jb] <= 0:
                    rows.append(None); continue
                px = float(price[jb]); score = float(obj[jb]); e_us = float(E[jb])
            else:
                bonus = self.bmul * ((self.order_bonus / q) + f * self.vol_bonus_bps * 1e-4)
                if buy:
                    px = max(Rb + f * self.edge_bps * 1e-4 - bonus, f * (1 - self.through_max_bps * 1e-4))
                    if px > f * (1 + self.limit_hi_bps * 1e-4):
                        rows.append(None); continue
                else:
                    px = min(Rb - f * self.edge_bps * 1e-4 + bonus, f * (1 + self.through_max_bps * 1e-4))
                    if px < f * (1 - self.limit_hi_bps * 1e-4):
                        rows.append(None); continue
                score = ((px - Rb) if buy else (Rb - px)) * q
                e_us = ((px / f - 1) if buy else (1 - px / f)) * 1e4
            rows.append((o["order_id"], i, d, px, score, buy, c, f, e_us))
        order_idx = sorted([j for j, r in enumerate(rows) if r is not None], key=lambda j: -rows[j][4])
        up = np.zeros(len(self.prods)); dn = np.zeros(len(self.prods))
        gup = np.zeros(len(self.g_il)); gdn = np.zeros(len(self.g_il))
        gpos = self.G @ pos
        g_lim = self.cap_frac * np.minimum(self.g_il, self.g_mr)
        out = {o["order_id"]: None for o in orders}
        pb = np.zeros(len(self.prods)); ps = np.zeros(len(self.prods))
        f_up, f_dn = self._infl_bounds()                  # our trades in flight: count the worst case on each side
        up = up + f_up; dn = dn + f_dn
        gup = gup + self.Gp @ f_up + self.Gm @ f_dn; gdn = gdn + self.Gp @ f_dn + self.Gm @ f_up
        for j in order_idx:
            oid, i, d, px, score, buy, c, f, e_us = rows[j]
            if d > 0:
                if pos[i] + up[i] + d > lim_l[i]:
                    continue
            elif pos[i] - dn[i] + d < -lim_s[i]:
                continue
            ok = True
            gs = self.groups_of[i]
            for gk in gs:
                cc = self.G[gk, i] * d
                if cc > 0 and gpos[gk] + gup[gk] + cc > g_lim[gk]:
                    ok = False; break
                if cc < 0 and gpos[gk] - gdn[gk] + cc < -g_lim[gk]:
                    ok = False; break
            if not ok:
                continue
            if d > 0:
                up[i] += d
            else:
                dn[i] -= d
            for gk in gs:
                cc = self.G[gk, i] * d
                if cc > 0:
                    gup[gk] += cc
                else:
                    gdn[gk] -= cc
            out[oid] = round_quote(px, self.tick[i], "BUY" if buy else "SELL")
            self.qlog[oid] = (c, buy, f, e_us, i, abs(d))
            if buy:
                ps[i] -= d                                # customer BUY: we sell |d|
            else:
                pb[i] += d
        # what on_market() must assume filled at the next match: every quote sent this interval, not only this call's
        # (a cancel can arrive after the match, so an earlier, larger quote may still fill)
        if self.pend_b is not None and getattr(self, "pend_k", None) == k:
            pb = np.maximum(pb, self.pend_b); ps = np.maximum(ps, self.pend_s)
        self.pend_b = pb; self.pend_s = ps; self.pend_k = k
        self.quoted_k = k
        return out

    def _quote_vec(self, orders, k, pos, mp, lim_l, lim_s, fair, E, cust_ok, uw):
        """quote() vectorised over RFQs: the grid search in numpy, then the sequential limit pass (best score first)
        on Python floats, quotes rounded to ticks in one go (round_quotes: the sdk's values)."""
        n0 = len(orders)
        try:
            ps_, qs_, ss_, cs_ = zip(*map(_GET_PQSC, orders))
            qq = np.array(qs_, dtype=float)
            ixg = self.ix.get
            ii = np.array([ixg(p, -1) for p in ps_], dtype=int)
            bb = np.array([s == "BUY" for s in ss_], dtype=bool)
            custs = list(cs_)
        except Exception:
            ii = np.full(n0, -1, dtype=int); qq = np.zeros(n0); bb = np.zeros(n0, dtype=bool)
            custs = [None] * n0
            for j, o in enumerate(orders):
                i = self.ix.get(o.get("product_id"))
                try:
                    qq[j] = float(o["quantity"])
                    if i is not None:
                        ii[j] = i
                except Exception:
                    pass
                bb[j] = o.get("side") == "BUY"
                custs[j] = o.get("customer_id")
        ok = ii >= 0
        ic = np.where(ok, ii, 0)
        f = fair[ic]
        ok &= np.isfinite(f) & (f > 0) & (qq > 0)
        f = np.where(ok, f, 1.0)
        d = np.where(bb, -qq, qq)
        V = f * (1.0 + self.w_alpha * mp[ic])
        L = np.where(d > 0, self.il[ic], self.ish[ic])
        R = V - self.skew_bps * 1e-4 * f * (pos[ic] + d / 2.0) / np.maximum(L, 1.0)
        hc = f * (self.fee[ic] + (qq + 1.0) / (2.0 * self.liq[ic])) + self.fee_u[ic]
        uc = self.unc_z * self.I_sd[ic] * f
        Rb = np.where(bb, R + uw * hc + uc, R - uw * hc - uc)
        sg = np.where(bb, 1.0, -1.0)
        P = f[:, None] * np.where(bb[:, None], self._Pb[None, :], self._Ps[None, :])   # = f (1 + sg E 1e-4)
        uniq = {}; surv = []; bmc = []
        for c in custs:
            if c not in uniq:
                uniq[c] = len(surv); surv.append(self._survival(c)); bmc.append(self._bmult(c))
        sel = [uniq[c] for c in custs]
        Sm = np.array(surv)[sel]
        Bm = np.array(bmc)[sel]
        gval = qq[:, None] * (sg[:, None] * (P - Rb[:, None])) + \
            (self.bmul * Bm)[:, None] * (self.order_bonus + self.vol_bonus_bps * 1e-4 * qq[:, None] * P)
        okm = (gval >= self.min_value_bps * 1e-4 * (f * qq)[:, None]) & self._thr_ok[None, :]
        obj = np.where(okm, gval * Sm * cust_ok[None, :], -np.inf)
        jb = np.argmax(obj, axis=1)
        best = obj[np.arange(n0), jb]
        valid = ok & np.isfinite(best) & (best > 0)
        # Only quotes, and None for RFQs quoted earlier this interval (a withdrawal). None for an RFQ we never quoted is
        # a no-op at the exchange (set_quote pops nothing), so it is left out: the runner validates, encodes and pickles
        # every entry, and sends each None once.
        if self._q_k != k:
            self._q_k = k; self._q_live = set()
        live = self._q_live
        out = {}
        n = len(self.prods)
        f_up, f_dn = self._infl_bounds()                  # our trades in flight: count the worst case on each side
        pb = [0.0] * n; ps = [0.0] * n
        vj = np.nonzero(valid)[0]
        if len(vj):
            # best score first; ties in RFQ order (a stable sort, as sorted() on the scores)
            o_ = vj[np.argsort(-best[vj], kind="stable")]
            iv = ii[o_]; bv = jb[o_]
            pxv = P[o_, bv]
            pr = round_quotes(pxv, self.tick[iv], self.tnum[iv], self.tden[iv], bb[o_])
            jl = o_.tolist(); il_ = iv.tolist(); dl = d[o_].tolist(); bl = bb[o_].tolist(); fl = f[o_].tolist()
            el = E[bv].tolist()
            posl = pos.tolist(); ll = lim_l.tolist(); ls = lim_s.tolist()
            up = (np.zeros(n) + f_up).tolist(); dn = (np.zeros(n) + f_dn).tolist()
            ng = len(self.g_il)
            gup = (np.zeros(ng) + self.Gp @ f_up + self.Gm @ f_dn).tolist()
            gdn = (np.zeros(ng) + self.Gp @ f_dn + self.Gm @ f_up).tolist()
            gpos = (self.G @ pos).tolist()
            g_lim = (self.cap_frac * np.minimum(self.g_il, self.g_mr)).tolist()
            gw = self.groups_w; qlog = self.qlog
            for r in range(len(jl)):
                i = il_[r]; dd = dl[r]
                if dd > 0:
                    if posl[i] + up[i] + dd > ll[i]:
                        continue
                elif posl[i] - dn[i] + dd < -ls[i]:
                    continue
                gs = gw[i]
                ok_ = True
                for g, w in gs:
                    cc = w * dd
                    if cc > 0 and gpos[g] + gup[g] + cc > g_lim[g]:
                        ok_ = False; break
                    if cc < 0 and gpos[g] - gdn[g] + cc < -g_lim[g]:
                        ok_ = False; break
                if not ok_:
                    continue
                if dd > 0:
                    up[i] += dd
                else:
                    dn[i] -= dd
                for g, w in gs:
                    cc = w * dd
                    if cc > 0:
                        gup[g] += cc
                    else:
                        gdn[g] -= cc
                j = jl[r]
                oid = orders[j]["order_id"]
                out[oid] = pr[r]
                buy = bl[r]
                qlog[oid] = (custs[j], buy, fl[r], el[r], i, abs(dd))
                if buy:
                    ps[i] -= dd                           # customer BUY: we sell |d|
                else:
                    pb[i] += dd
        if live:                                          # withdraw what we quoted earlier, among the active RFQs only
            for o in orders:
                oid = o["order_id"]
                if oid in live and oid not in out:
                    out[oid] = None
        live.update(out)
        pb = np.array(pb); ps = np.array(ps)
        # what on_market() must assume filled at the next match: every quote sent this interval, not only this call's
        # (a cancel can arrive after the match, so an earlier, larger quote may still fill)
        if self.pend_b is not None and getattr(self, "pend_k", None) == k:
            pb = np.maximum(pb, self.pend_b); ps = np.maximum(ps, self.pend_s)
        self.pend_b = pb; self.pend_s = ps; self.pend_k = k
        self.quoted_k = k
        return out

    # ------------------------------------------------------------------------------------------------------------
    def hedge(self, market, portfolio):
        if self._post is not None or self._imp_lazy is not None:
            self._flush()
        try:
            out = self._hedge(market, portfolio)
        except Exception:
            self.failed += 1
            return []
        if out:                                 # in-flight record: at the next callback (the trades go out first)
            self._post = ("hedge", out, time.monotonic())
        return out

    # ---- in-flight trades ---------------------------------------------------------------------------------------
    def _infl_push(self, items, is_om, t_sent=None, d=None):
        """Record a batch as in flight: d = {product idx: signed qty} (parsed from the items unless given)."""
        if not items:
            return
        if d is not None:
            if d:
                self.infl.append([d, time.monotonic() if t_sent is None else t_sent, max(1, -(-len(items) // 500)),
                                  is_om, np.zeros(len(self.prods))])
            return
        d = {}
        for tr in items:
            if isinstance(tr, dict):
                p, side, q = tr.get("product_id"), tr.get("side"), tr.get("quantity")
            else:
                p, side, q = tr[0], tr[1], tr[2]
            i = self.ix.get(p)
            if i is None:
                continue
            d[i] = d.get(i, 0.0) + (float(q) if side == "BUY" else -float(q))
        if d:
            self.infl.append([d, time.monotonic() if t_sent is None else t_sent, max(1, -(-len(items) // 500)), is_om,
                              np.zeros(len(self.prods))])

    def _infl_bounds(self):
        """(most our in-flight trades can add, most they can subtract) per product; stale entries (no ack within two
        intervals, e.g. after a reconnect) are dropped."""
        n = len(self.prods)
        up = np.zeros(n); dn = np.zeros(n)
        if not self.infl:
            return up, dn
        t = time.monotonic() - 2.0 * max(self.int_secs, 1.0)
        self.infl = [e for e in self.infl if e[1] >= t]
        for e in self.infl:
            for i, q in e[0].items():
                if q > 0:
                    up[i] += q
                else:
                    dn[i] -= q
        return up, dn

    def _infl_pop(self, ack):
        """The ack of our oldest in-flight batch: drop it. Returns (its entry, filled vector) or (None, None)."""
        if not self.infl:
            return None, None
        e = self.infl[0]
        e[2] -= 1                                 # acks still due (the runner splits batches above 500 trades)
        for x in ack.get("executions") or []:
            i = self.ix.get(x.get("product_id"))
            if i is not None:
                q = float(x.get("quantity", 0.0))
                e[4][i] += q if x.get("side") == "BUY" else -q
        if e[2] <= 0:
            self.infl.pop(0)
            return e, e[4]
        return None, None

    def on_ack(self, ack):
        """The exchange's reply to a trade batch. In-flight bookkeeping for every batch; for the early book's batch,
        correct our impact for what did not fill (exact, from the executions), then resume impact tracking."""
        if self._post is not None or self._imp_lazy is not None:
            self._flush()
        try:
            if not isinstance(ack, dict):
                return None
            is_trade_ack = "executions" in ack or (ack.get("status") == "rejected" and "order_id" not in ack
                                                   and ack.get("code") in ("STALE_PRICE", "INVALID", "TRADING_HALTED"))
            if not is_trade_ack:
                return None                      # quote acks (STALE_QUOTE, accepted with/without errors)
            ent, got = self._infl_pop(ack)
            if ent is not None and not ent[3] and self.om_pending and self.om_base is not None:
                # an older hedge batch that was in flight when on_market() ran: on_market() assumed it filled in full
                sent = np.zeros(len(self.prods))
                for i, q in ent[0].items():
                    sent[i] = q
                self.om_base = self.om_base - (sent - got)
                return None
            if ent is None or not ent[3]:
                return None                      # a hedge batch (or one not complete yet): hedge() reconciles it
            if not self.om_pending:
                return None
            filled = np.zeros(len(self.prods))
            due = (self.last_k or 0) + self.horizon
            for e in ack.get("executions") or []:
                i = self.ix.get(e.get("product_id"))
                if i is not None:
                    q = float(e.get("quantity", 0.0))
                    sq = q if e.get("side") == "BUY" else -q
                    filled[i] += sq
                    if self.bk_from is not None and e.get("price") is not None and q > 0:
                        pr = float(e["price"])
                        fee = e.get("fee")
                        fee = float(fee) if fee is not None else self.fee[i] * pr * q + self.fee_u[i] * q
                        self.bk_pending.append((due, int(i), sq, pr, fee))
            miss = self.om_int - filled
            j = np.nonzero(np.abs(miss) > 0.5)[0]
            if len(j):
                d = np.zeros(len(self.prods)); d[j] = -miss[j] / self.liq[j]
                self._imp_add(d)
                self.own_only += d
                self.Rown[:, self.grow % self.AGES] += d
                if self.om_base is not None:
                    self.om_base = self.om_base - miss
                if self.c_pend is not None:
                    self.c_pend = self.c_pend - miss
            self.exp_screen = None                # the next price update re-bases the impact tracker
            self.om_pending = False
        except Exception:
            self.om_pending = False
        return None

    def on_market(self, market, portfolio, exchange=None):
        """Live runner: called first on every new market. Returns the row-0 alpha book as one trades action; its
        bookkeeping (impact, in-flight record, reconciliation state) waits for the next callback (_om_post)."""
        if self._post is not None or self._imp_lazy is not None:
            self._flush()
        try:
            return self._on_market(market, portfolio)
        except Exception:
            self.failed += 1
            self._post = None
            return []

    def _om_post(self, dq, has, k, pos_f, pos, act_m, worst, items, dinf, t_sent):
        """on_market()'s bookkeeping, in its original order (run by _flush at the next callback)."""
        n = len(self.prods)
        delta = dq.copy()
        if has:
            imp = dq / self.liq
            self._imp_add(imp)
            self.own_only = self.own_only + imp
            self.Rown[:, self.grow % self.AGES] += imp
            if self.exp_screen is not None:
                self.exp_screen = self.exp_screen * np.exp(imp)
        self.c_pend = delta
        self.om_k = k; self.om_base = pos_f + delta; self.cust_delta = np.zeros(n)
        self.om_adj = set(np.nonzero(act_m & (worst != pos))[0].tolist())
        self.om_int = delta.copy(); self.om_pending = bool(items)
        if items:
            self._infl_push(items, True, t_sent, dinf)

    def _on_market(self, market, portfolio):
        if not self.early_book or not self.book or 0 not in self.book_rows or market.get("closing"):
            return []
        k = int(market.get("interval_id", 0) or 0)
        if k == self.last_k:
            return []                               # a reconnect snapshot of the same interval
        self.om_pending = False
        self._ensure(market)
        if _breach_count is not None:
            try:
                if _breach_count(portfolio) >= self.max_breaches - 1:
                    return []
            except Exception:
                pass
        k = self._update(market, portfolio, fast=True)
        pos = self._arr(portfolio.get("positions"), 0.0)
        self.expect_pos = None
        act = market.get("active_orders")
        if act:
            self._ingest(act, k)
        # The last match's customer fills are not in this portfolio yet: every trade is capped as if all our open quotes
        # in its own direction filled (worst case for limits and max_risk); hedge() re-targets once fills are known.
        n = len(self.prods)
        pend_b = self.pend_b if self.pend_b is not None else np.zeros(n)
        pend_s = self.pend_s if self.pend_s is not None else np.zeros(n)
        self.pend_b = None; self.pend_s = None
        # our hedge batches still in flight: the target assumes they fill, the caps that they may or may not
        f_up, f_dn = self._infl_bounds()
        pend_b = pend_b + f_up; pend_s = pend_s + f_dn
        pos_f = pos + f_up - f_dn
        tgt = self._targets(k)
        mp = self._mp_book
        self.c_sign = np.sign(mp)
        d = tgt - pos_f
        buy = (tgt > 0) & (d >= self.book_min)
        sell = (tgt < 0) & (d <= -self.book_min)
        if not self.book_formula:
            buy &= self.is_ind; sell &= self.is_ind
        act_m = (buy | sell) & self.tradable
        sgn = np.where(buy, 1.0, -1.0)
        worst = np.where(buy, pos + pend_b, pos - pend_s)
        # product cap (as _allowed): inside cap_frac x min(interval limit, max_risk), or no further beyond
        cap_p = self.cap_frac * np.minimum(np.where(buy, self.il, self.ish), self.mr)
        allow = np.maximum(np.where(buy, cap_p - worst, worst + cap_p), 0.0)     # never past the cap on its side
        q = np.floor(np.minimum(np.abs(d), allow) / self.lot + 1e-9) * self.lot
        q = np.where(act_m, q, 0.0)
        # group caps: a group passes if it stays inside its cap even with every trade and every pending fill against
        # it; products in a group that fails this (conservative) test go through the sequential per-product check
        # group caps, worst case: every pending quote in the group (traded product or not) may have filled, either way.
        # hi / lo bound the group's position over the whole batch; a group that can leave its cap sends its products to
        # the exact sequential check below
        seq = None
        qv = q
        if len(self.g_il):
            cap_g = self.cap_frac * np.minimum(self.g_il, self.g_mr)
            Gp, Gm = self.Gp, self.Gm
            gpos = self.G @ pos
            g_up = Gp @ pend_b + Gm @ pend_s               # most the pending fills can add / subtract
            g_dn = Gp @ pend_s + Gm @ pend_b
            qb = np.where(buy, q, 0.0); qs = q - qb
            hi = gpos + g_up + Gp @ qb + Gm @ qs
            lo = gpos - g_dn - Gp @ qs - Gm @ qb
            bad = (hi > cap_g + 1e-9) | (lo < -cap_g - 1e-9)
            if bad.any():
                seq = (np.abs(self.G[bad]).sum(0) > 0) & (q > 0)
                if not seq.any():
                    seq = None
        if seq is not None:
            self.seq_books += 1
            qv = np.where(seq, 0.0, q)
            gcur = (gpos + self.G @ (sgn * qv)).tolist()   # running group positions incl. the vector part
            gul = g_up.tolist(); gdl = g_dn.tolist(); capl = cap_g.tolist(); lotl = self.lot
            for i in np.nonzero(seq)[0].tolist():
                si = float(sgn[i]); qi = float(q[i])
                gw = self.groups_w[i]
                for g, w in gw:
                    b = si * w
                    if b > 0:
                        lim = (capl[g] - (gcur[g] + gul[g])) / b
                    elif b < 0:
                        lim = ((gcur[g] - gdl[g]) + capl[g]) / (-b)
                    else:
                        continue
                    if lim < qi:
                        qi = max(lim, 0.0)
                lt = float(lotl[i])
                qi = float(int(qi / lt + 1e-9) * lt)
                if qi > 0:
                    for g, w in gw:
                        gcur[g] += w * si * qi
                    qv[i] = qi
        dq = sgn * qv
        nz = np.nonzero(qv > 0)[0]
        if self.book_lambda is not None and len(nz):
            a_l = np.maximum(np.abs(mp) - self.fee, 0.0) * self.book_lambda
            lims = np.round(self.fair * np.exp(np.where(buy, a_l, -a_l)), 4)[nz].tolist()   # short JSON for the runner
        else:
            lims = None
        items = []
        dinf = {}                                       # in-flight record: signed total per product (sum of its chunks)
        if len(nz):
            append = items.append
            prods = self.prods; ql = qv[nz].tolist(); bl = buy[nz].tolist(); nch = int(self.book_chunks)
            for r, i in enumerate(nz.tolist()):
                qi = ql[r]; pid = prods[i]
                side = "BUY" if bl[r] else "SELL"
                if lims is None:
                    append({"product_id": pid, "side": side, "quantity": qi})
                    dinf[i] = qi if bl[r] else -qi
                    continue
                nc = max(1, min(nch, int(qi // 2)))
                base = int(qi // nc); rem = int(qi - base * nc); lm = lims[r]
                hi = float(base + 1)
                for _ in range(rem):                    # chunks 0..rem-1 carry base + 1, the others base
                    append({"product_id": pid, "side": side, "quantity": hi, "limit_price": lm})
                tot = hi * rem
                if base > 0:
                    lo = float(base)
                    for _ in range(nc - rem):
                        append({"product_id": pid, "side": side, "quantity": lo, "limit_price": lm})
                    tot += lo * (nc - rem)
                if tot > 0:
                    dinf[i] = tot if bl[r] else -tot
        if len(items) > 480:                                 # one message; anything cut is corrected by on_ack()
            items = items[:480]
            dinf = None                                      # the record is parsed from what is sent
        self._post = ("om", dq, bool(len(nz)), k, pos_f, pos, act_m, worst, items, dinf, time.monotonic())
        if not items:
            return []
        return [{"type": "trades", "trades": items}]

    def _book(self, k, pos, trades, only):
        """Row-0 alpha book: trade every candidate product toward its target (only: restrict to these indices)."""
        tgt = self._targets(k)
        n = len(self.prods)
        if self.book_formula:
            cand = range(n) if only is None else sorted(i for i in only if 0 <= i < n)
        else:
            cand = self.ind_rows.tolist()
            if only is not None:
                cand = [i for i in cand if i in only]
        mp = self._mp_book
        self.c_sign = np.sign(mp)
        tl = tgt.tolist(); bmin = self.book_min; lam = self.book_lambda
        for i in cand:
            t = tl[i]
            if t > 0:
                dq = t - float(pos[i])
                if dq < bmin:
                    continue
            elif t < 0:
                dq = t - float(pos[i])
                if dq > -bmin:
                    continue
            else:
                continue
            lim = None
            if lam is not None:
                a = max(abs(float(mp[i])) - self.fee_l[i], 0.0) * lam
                lim = float(self.fair[i]) * math.exp(a if t > 0 else -a)
            self._trade(trades, i, dq, pos, book=True, limit=lim)

    def _capg_book(self):
        """cap_frac x min(group interval limit, max_risk) as a list, recomputed when cap_frac changes."""
        c = self._capg_c
        if c is None or c[0] != self.cap_frac:
            c = (self.cap_frac, (self.cap_frac * np.minimum(self.g_il, self.g_mr)).tolist())
            self._capg_c = c
        return c[1]

    def _allowed(self, i, s, pos, cap_p, cap_g):
        """Largest q >= 0 such that a trade of s*q (s = +-1) on product i leaves the product inside cap_p and every
        group inside cap_g, or (if already beyond) no further beyond."""
        best = 1e18
        a = float(pos[i]); b = s; C = cap_p
        if b != 0:
            if abs(a) > C:
                lim = (-2.0 * a / b) if (a * b < 0) else 0.0
            elif b > 0:
                lim = (C - a) / b
            else:
                lim = (a + C) / (-b)
            best = min(best, max(lim, 0.0))
        Gr = self.G_rows
        for g, w in self.groups_w[i]:
            a = float(Gr[g] @ pos); b = s * w; C = cap_g[g]
            if b == 0:
                continue
            if abs(a) > C:
                lim = (-2.0 * a / b) if (a * b < 0) else 0.0
            elif b > 0:
                lim = (C - a) / b
            else:
                lim = (a + C) / (-b)
            best = min(best, max(lim, 0.0))
        return best

    def _trade(self, trades, i, qty, pos, book=False, limit=None):
        s = 1.0 if qty > 0 else -1.0
        q = abs(qty)
        if book:
            # book trades stay inside cap_frac x the interval limits of the product and its groups
            cap_p = self.cap_frac * min(self.il_l[i] if s > 0 else self.ish_l[i], self.mr_l[i])
            cap_g = self._capg_book()
        else:
            cap_p = 0.999 * self.mr_l[i]
            cap_g = self.capg_mr
        q = min(q, self._allowed(i, s, pos, cap_p, cap_g))
        lot = self.lot_l[i]
        q = float(int(q / lot + 1e-9) * lot)
        if q <= 0 or not self.tradable_l[i]:
            return
        side = "BUY" if s > 0 else "SELL"
        pid = self.prods[i]
        if limit is None:
            trades.append((pid, side, q))
        else:
            nc = max(1, min(int(self.book_chunks), int(q // 2)))
            base = int(q // nc); rem = int(q - base * nc); lf = float(limit)
            for c in range(nc):
                qc = float(base + (1 if c < rem else 0))
                if qc > 0:
                    trades.append((pid, side, qc, lf))
        v = s * q / self.liq_l[i]
        self._imp_add_one(i, v)
        self.own_only[i] += v
        self.Rown[i, self.grow % self.AGES] += v
        if self.exp_screen is not None:
            self.exp_screen[i] *= math.exp(v)
        pos[i] += s * q

    def _reconcile(self, pos, new_interval):
        if self.expect_pos is not None and not new_interval and getattr(self, "c_pend", None) is not None:
            miss0 = self.expect_pos - pos
            filled = np.where(np.sign(self.c_pend) * (self.c_pend - miss0) > 0, self.c_pend - miss0, 0.0)
            self.c_own += float((np.abs(filled) / self.liq).sum())
            self.c_pend = None
        if self.expect_pos is not None and not new_interval:
            miss = self.expect_pos - pos            # units we traded for that did not fill
            j = np.nonzero(np.abs(miss) > 0.5)[0]
            if len(j):
                d = np.zeros(len(self.own_I)); d[j] = -miss[j] / self.liq[j]
                self._imp_add(d)
                self.own_only += d
                self.Rown[:, self.grow % self.AGES] += d
                if self.exp_screen is not None:
                    self.exp_screen[j] *= np.exp(-miss[j] / self.liq[j])
        self.expect_pos = None

    def _hedge(self, market, portfolio):
        self._ensure(market)
        k_prev = self.last_k
        k = self._update(market, portfolio)
        self._tick()
        closing = bool(market.get("closing"))
        pos = self._arr(portfolio.get("positions"), 0.0)
        early = self.om_k is not None and self.om_k == k
        if early and self.om_base is not None:
            self.expect_pos = self.om_base + self.cust_delta      # what we hold if every book trade filled
            self.om_base = None
            self.om_only = set(int(i) for i in np.nonzero(np.abs(self.cust_delta) > 0.5)[0]) | getattr(self, "om_adj", set())
            self.om_adj = set()
            self._reconcile(pos, False)
        else:
            self._reconcile(pos, k != k_prev)
        act = market.get("active_orders")
        if act and not closing:
            self._ingest(act, k)              # idempotent; covers the case where quote() was not called first
        trades = []
        if self.hedge_mode == "flatten" and not closing:
            # every product back to the book's alpha target (0 without the book) at once
            tgt = self._targets(k) if self.book else np.zeros(len(pos))
            for i in np.nonzero(np.abs(pos - tgt) >= 1)[0]:
                self._trade(trades, i, tgt[i] - pos[i], pos)
            return trades
        if closing:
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
        if len(self.g_il):
            glim = (self.end_frac * self.g_l) if closing else self.hedge_frac * np.minimum(self.g_il, self.g_mr)
            gpos = self.G @ pos
            for gk in np.nonzero(np.abs(gpos) > glim + 1e-9)[0]:
                ex = abs(gpos[gk]) - glim[gk]
                sgn = 1.0 if gpos[gk] > 0 else -1.0
                members = [i for i in np.nonzero(self.G[gk])[0] if self.G[gk, i] * pos[i] * sgn > 0]
                members.sort(key=lambda i: -abs(self.G[gk, i] * pos[i]))
                for i in members:
                    if ex <= 1e-9:
                        break
                    w = abs(self.G[gk, i])
                    units = min(abs(pos[i]), math.ceil(ex / w))
                    self._trade(trades, i, -units if pos[i] > 0 else units, pos)
                    ex -= units * w
        faded = set()
        if self.fade and not closing and self.screen is not None and k <= self.n_int - self.fade_until:
            Mf = self._expected(k, from_now=True)
            mpf = self.beta @ Mf
            okf = np.isfinite(self.screen) & (self.screen > 0) & np.isfinite(self.fair) & (self.fair > 0)
            I = np.where(okf, np.log(np.where(okf, self.screen, 1.0) / np.where(okf, self.fair, 1.0)), 0.0)
            I_oth = I - self.own_only                     # fade other dealers' impact, never our own (no self round trips)
            thr = self.fee + self.fade_margin + self.unc_z * self.I_sd
            sell = np.maximum(0.0, np.minimum(I - mpf - thr, I_oth))      # the part of the overshoot the others caused
            buy = np.maximum(0.0, np.minimum(mpf - I - thr, -I_oth))
            amt = np.where(okf, sell - buy, 0.0)
            nzf = np.nonzero(amt != 0.0)[0]
            if len(nzf):
                qf = np.floor(self.fade_k * self.liq[nzf] * np.abs(amt[nzf]))   # the same products as the scalar form
                kf = nzf[qf >= self.fade_min]
                if len(kf):
                    fl = self.fair[kf].tolist(); ml = mpf[kf].tolist(); tl = thr[kf].tolist()
                    al = amt[kf].tolist(); ql = qf[qf >= self.fade_min].tolist()
                    for r, i in enumerate(kf.tolist()):
                        s_ = -1.0 if al[r] > 0 else 1.0
                        lim = fl[r] * math.exp(ml[r] - s_ * tl[r])
                        self._trade(trades, i, s_ * ql[r], pos, book=True, limit=lim)
                        faded.add(i)
        if self.book and not closing and (self.row in self.book_rows or (early and getattr(self, "om_only", None))):
            pos0 = pos.copy()
            if early:
                only = getattr(self, "om_only", set()) - faded   # the early book ran: only re-target what fills moved
                self.om_only = set()
            else:
                cand = range(len(self.prods)) if self.book_formula else self.ind_rows.tolist()
                only = None if not faded else set(cand) - faded
            if only is None or only:
                self._book(k, pos, trades, only)
            self.c_pend = pos - pos0            # intended book trades; counted when reconciled (limits may reject)
        self.expect_pos = pos.copy() if trades else None
        return trades

    def _targets(self, k):
        """Alpha-book target per product: liquidity x (expected move - fee) / gamma, inside book_frac x limits."""
        M = self._expected(k, from_now=True)
        mp = self.beta @ M
        self._mp_book = mp.copy()
        if self.book_vs_screen:
            mp = mp - self.own_I            # we buy at the screen = fair x e^I
        lim_l, lim_s = self._limits(k)
        ef = self._event_factor(k)
        if ef is not None:
            lim_l = lim_l * ef; lim_s = lim_s * ef
        a = np.maximum(np.abs(mp) - self.fee, 0.0)
        t = self.liq * a * self.book_scale / (self.book_gamma * (1.0 + self.crowd_w * self.crowd))
        t = np.where(mp > 0, np.minimum(t, self.book_frac * lim_l), -np.minimum(t, self.book_frac * lim_s))
        if not self.book_formula:
            t = np.where(self.is_ind, t, 0.0)
        return np.trunc(t)
