"""Round 3 port of sayeed_r1_v5 (round3/arena/make_ports.py): legacy quoting + R3 chassis (see the end of the file)."""
"""Autonomous RFQ dealer (r1 v5: v4 + price discovery, markout filter off).

r1 v5 = v4 with two changes found by the robust demo-dealer test (eval/robust.py):
  * use_adverse=False: the post-fill markout filter mostly reacted to noise (the B-2A gap barely predicts
    A's next move: corr 0.03-0.045 in the demo data, n.s.) and, with hundreds of fills a session, ended up
    declining ~35% of RFQs, nearly all on one side;
  * probe=True: when we win more than probe_hi of the orders we quote on a (product, side), nothing tells us
    how much more we could charge (a win only bounds the rivals from below), so that side's markup is raised
    by probe_step (x the product's scale) each interval, and lowered again below probe_lo.  Inactive in a
    crowded field, where our win rate is far lower.

Previous version notes (r1 v4):

r1 v4 = v3, but an order is pre-hedged only when its calibrated chance of winning is high.
Every team trades in the same session, so with 15-20 dealers our chance of winning any one RFQ is
usually low.  Pre-hedging q*P(win) then costs fees on about q*P*(1 + 2(1-P)) of turnover to save variance
q^2*P^2: worth it only for orders we are likely to win.  So:
  * calib = (wins + 2) / (sum of predicted P(win) + 2) over pre-hedged orders, capped at 1 (the learner
    over-predicts in crowded fields);
  * an order is pre-hedged (size calib*P*q) only if calib*P >= prehedge_min_p;
  * the quote's risk charge uses P(1-P) for those orders and P for the rest.
Few rivals (we win most RFQs): behaves like v3.  Crowded field: pre-hedging switches itself off.
Evaluation: eval/ROUND_EVAL.md.

v3 = v2 + execution-cost model (spread/impact from market["book"] or learned from our fills), scale-free
thresholds (gap and markup units per product), cost-aware pair trading/hedging/pre-hedging, and an
informed-flow defence (markouts by customer id and size).  On demo-like products it reduces to v2.


v2 = v1 + a per-match variance budget: the residual (unhedgeable) fill risk of each match,
sum of var * exposure^2 * P(1-P), is held to match_std_budget^2 (scaled with sqrt(#RFQs/3)) by a
shadow price found by bisection.  Evaluation: RESULTS.md, section "v2".

Objective: maximise round points = PnL rank (gated on positive average PnL) + customer notional rank
+ customer order-count rank.  So: keep a reliable positive PnL, then win as many customer RFQs as
that allows.

Components (each can be switched off for ablation through a constructor flag):

  FairValueModel   settlement formulas -> fair value = expected settlement value; factor weights
                   (use_formula_fair).  B = 2*A means B is worth 2A, not its own exchange price.
  AuctionLearner   online, censored estimate of P(win | markup) per (product, side) from every
                   public RFQ result, shrunk to a pooled model and an offline prior; rivals may
                   anchor on the exchange price or on fair value, both frames are learned
                   (use_learning).
  MarkoutTracker   post-fill markouts per (product, side, size); widens quotes where markouts are
                   reliably negative (use_adverse).
  InventoryManager factor-netted hedging through the cheapest feasible instrument (use_netting);
                   formula-gap pair trading with thresholds that drop in the final window
                   (use_arb, see analysis/pair_dp.py); pre-hedging the expected fills of the coming
                   match at the matching price (use_prehedge); final-window flattening and limit
                   repair (use_final_flatten).
  RiskGuard        subsidy budget (quote below break-even only while session PnL covers it),
                   drawdown stop -> inventory-reducing quotes only, capacity-aware batch quoting
                   (the expected net fill of a match must fit what limits allow to pre-hedge,
                   capacity_aware), time budget, try/except around every callback.
  QuoteEngine      per-RFQ price on the legal tick lattice maximising
                   P(win)*(q*(markup + exit value - adverse) + lam_order + lam_notional*notional/1000)
                   - risk_aversion * var * exposure^2 * P(1-P), with an inventory skew (use_skew).

No file/network I/O, threads or subprocesses.  Parameters estimated offline (analysis/, eval/sweep.py)
are constructor defaults; Dealer() works with no arguments.  Paste the round's settlement_rules.csv
into SETTLEMENT_RULES and re-check MOVE_STD / PRIOR_THRESHOLDS / arb thresholds for a new round.
"""
import math
import re
import time

import numpy as np

from rfq.sdk import round_lot, round_quote

# ---------------------------------------------------------------------------------------------
# Round data (offline analysis: analysis/analyze_data.py, analysis/threshold_prior.py)
# ---------------------------------------------------------------------------------------------
SETTLEMENT_RULES = {"A": "LAST_PRICE", "B": "LAST_PRICE", "C": "A + B"}
# Per-update (0.5 s) price-move std; demo_data: A 0.338, B 0.678 (holdout 0.303 / 0.605).
MOVE_STD = {"A": 0.318, "B": 0.20, "C": 0.375}   # R3 per-tick price sd (r3_data.csv)
REL_MOVE_STD = 0.0032          # fallback for unknown products, as a fraction of price
# P(win) prior: quantiles of T = min(best rival markup, customer limit), deliberately tighter than
# the demo dealers (40% demo, 40% tight, 20% very tight rivals).
PRIOR_THRESHOLDS = (0.0064, 0.0113, 0.0148, 0.0176, 0.0201, 0.0227, 0.0254, 0.0286, 0.032, 0.0354,
                    0.039, 0.0428, 0.0471, 0.0523, 0.0587, 0.0682, 0.0811, 0.0962, 0.1163, 0.1489)


def _f(x, default=0.0):
    try:
        x = float(x)
        return x if math.isfinite(x) else default
    except (TypeError, ValueError):
        return default


def parse_rule(text):
    """'2*A - 0.5*B + 3' -> {'A': 2.0, 'B': -0.5, '': 3.0}; LAST_PRICE -> None."""
    text = str(text).replace(" ", "")
    if not text or text.upper() == "LAST_PRICE":
        return None
    terms = {}
    for sign, body in re.findall(r"([+-]?)([^+-]+)", text):
        k = -1.0 if sign == "-" else 1.0
        if "*" in body:
            a, b = body.split("*", 1)
            num, name = (a, b) if re.fullmatch(r"[\d.]+", a) else (b, a)
            terms[name] = terms.get(name, 0.0) + k * float(num)
        elif re.fullmatch(r"[\d.]+", body):
            terms[""] = terms.get("", 0.0) + k * float(body)
        else:
            terms[body] = terms.get(body, 0.0) + k
    return terms


# =============================================================================================
# Fair value
# =============================================================================================
class FairValueModel:
    """Settlement value S_p = c_p + sum_b w_pb * x_b over LAST_PRICE base products x_b."""

    def __init__(self, rules, use_formula=True):
        self.rules_text = dict(rules)
        self.use_formula = use_formula
        self.weights = None      # p -> {b: w}
        self.consts = {}
        self.single = {}
        self.specs = {}

    def setup(self, products):
        self.specs = products
        if self.weights is not None and set(self.weights) >= set(products):
            return
        rules = {k: parse_rule(v) for k, v in self.rules_text.items()} if self.use_formula else {}
        weights, consts = {}, {}

        def expand(p, depth=0):
            if p in weights:
                return weights[p], consts[p]
            rule = rules.get(p)
            if rule is None or depth > 30:
                weights[p], consts[p] = {p: 1.0}, 0.0
                return weights[p], consts[p]
            w, c = {}, rule.get("", 0.0)
            for name, coef in rule.items():
                if name:
                    sw, sc = expand(name, depth + 1)
                    c += coef * sc
                    for b, x in sw.items():
                        w[b] = w.get(b, 0.0) + coef * x
            weights[p], consts[p] = w, c
            return w, c

        for p in products:
            expand(p)
        self.weights, self.consts = weights, consts
        # instruments whose settlement depends on exactly one base: candidate hedge routes
        self.single = {}
        for p, w in weights.items():
            if len(w) == 1:
                b = next(iter(w))
                if b != p:
                    self.single.setdefault(b, []).append(p)

    def is_base(self, p):
        return self.weights.get(p) == {p: 1.0}

    def fair(self, p, prices):
        w = self.weights.get(p)
        if w is None:
            return prices[p]
        try:
            return self.consts.get(p, 0.0) + sum(c * prices[b] for b, c in w.items())
        except KeyError:
            return prices[p]

    def mult(self, p):
        return _f(self.specs.get(p, {}).get("multiplier", 1.0), 1.0) or 1.0

    def fee(self, p, price):
        s = self.specs.get(p, {})
        return _f(s.get("fee_per_unit")) + abs(price) * self.mult(p) * _f(s.get("fee_rate"))

    def tradable(self, p):
        return bool(self.specs.get(p, {}).get("tradable_against_exchange", True))

    def exposure(self, positions):
        """Cash exposure to each base factor: e_b = sum_p q_p * m_p * w_pb."""
        e = {}
        for p, q in positions.items():
            if q and p in self.weights:
                m = self.mult(p)
                for b, c in self.weights[p].items():
                    e[b] = e.get(b, 0.0) + q * m * c
        return e


# =============================================================================================
# Online auction learner
# =============================================================================================
class ThresholdSample:
    """Censored observations of T (the markup we needed to beat), with a capped memory."""

    def __init__(self, cap=300, tie_weight=0.5):
        self.cap = cap
        self.tie_weight = tie_weight
        self.exact, self.won, self.lost = [], [], []
        self.version = 0

    def add(self, kind, v):
        b = self.exact if kind == "exact" else self.won if kind == "won" else self.lost
        b.append(float(v))
        if len(b) > self.cap:
            del b[0]
        self.version += 1

    def n(self):
        return len(self.exact) + len(self.won) + len(self.lost)

    def counts(self, grid):
        """(above, total) per grid point: T > x is certain for exact>x and won>=x;
        T < x is certain for exact<=x... and lost<=x.  Unknown censored cases are dropped."""
        ex = np.sort(np.asarray(self.exact)) if self.exact else np.zeros(0)
        wo = np.sort(np.asarray(self.won)) if self.won else np.zeros(0)
        lo = np.sort(np.asarray(self.lost)) if self.lost else np.zeros(0)
        ex_above = len(ex) - np.searchsorted(ex, grid + 1e-9, side="right")
        ex_tie = np.searchsorted(ex, grid + 1e-9, side="right") - np.searchsorted(ex, grid - 1e-9, side="left")
        won_above = len(wo) - np.searchsorted(wo, grid - 1e-9, side="left")
        lost_below = np.searchsorted(lo, grid + 1e-9, side="right")
        above = ex_above + self.tie_weight * ex_tie + won_above
        total = len(ex) + won_above + lost_below
        return above.astype(float), total.astype(float)


class AuctionLearner:
    """P(win | markup) per (product, side), shrunk to the product, then to all RFQs, then the prior.

    Rivals may anchor on the exchange price (markup T_ref) or on fair value (T_fair = T_ref + d*gap,
    d = +1 for asks, -1 for bids).  Both frames are learned; for each (product, side) the frame in
    which the observed winning markups are less dispersed is used."""

    def __init__(self, prior, prior_weight=10.0, group_shrink=12.0, learn=True, dual_frame=True,
                 sample_cap=300, tie_weight=0.5):
        self.prior = np.sort(np.asarray(prior, float))
        self.prior_weight = prior_weight
        self.group_shrink = group_shrink
        self.learn = learn
        self.dual_frame = dual_frame
        self.frame_min_obs = 5
        self.sample_cap, self.tie_weight = sample_cap, tie_weight
        self.pooled = {"ref": ThresholdSample(2 * sample_cap, tie_weight),
                       "fair": ThresholdSample(2 * sample_cap, tie_weight)}
        self.groups = {}
        self.cache = {}

    def add(self, product, side, kind, value, shift=0.0):
        if not self.learn:
            return
        for frame, v in (("ref", value), ("fair", value + shift)):
            self.pooled[frame].add(kind, v)
            for key in ((product, side, frame), (product, None, frame)):
                self.groups.setdefault(key, ThresholdSample(self.sample_cap, self.tie_weight)).add(kind, v)
        self.cache.clear()

    def prior_survival(self, grid):
        above = len(self.prior) - np.searchsorted(self.prior, grid + 1e-9, side="right")
        tie = (np.searchsorted(self.prior, grid + 1e-9, side="right")
               - np.searchsorted(self.prior, grid - 1e-9, side="left"))
        return (above + self.tie_weight * tie) / max(len(self.prior), 1)

    def frame(self, product, side):
        if not self.dual_frame:
            return "ref"
        r = self.groups.get((product, None, "ref"))
        f = self.groups.get((product, None, "fair"))
        if r is None or f is None or len(r.exact) < self.frame_min_obs:
            return "ref"
        def spread(x):
            x = np.asarray(x[-120:])
            return float(np.quantile(x, 0.75) - np.quantile(x, 0.25)) + 1e-6
        return "fair" if spread(f.exact) < 0.8 * spread(r.exact) else "ref"

    def survival(self, product, side, grid, shift=0.0):
        frame = self.frame(product, side)
        g = grid + shift if frame == "fair" else grid
        key = (product, side, frame, g.shape[0], round(float(g[0]), 6), round(float(g[-1]), 6))
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        base = self.prior_survival(grid)            # prior is in the exchange-price frame
        a, t = self.pooled[frame].counts(g)
        s = (self.prior_weight * base + a) / (self.prior_weight + t)
        for gkey in ((product, None, frame), (product, side, frame)):
            smp = self.groups.get(gkey)
            if smp is not None and smp.n():
                ga, gt = smp.counts(g)
                s = (self.group_shrink * s + ga) / (self.group_shrink + gt)
        s = np.minimum.accumulate(np.clip(s, 0.0, 1.0))   # survival is non-increasing in markup
        if len(self.cache) > 4000:
            self.cache.clear()
        self.cache[key] = s
        return s


# =============================================================================================
# Adverse selection
# =============================================================================================
class MarkoutTracker:
    """Markout of each customer fill k updates later, in units of per-update move std.
    Penalty per unit only where the shrunk mean is reliably negative."""

    def __init__(self, horizon=4, shrink=20.0, t_stat=2.0, enabled=True):
        self.horizon, self.shrink, self.t_stat, self.enabled = horizon, shrink, t_stat, enabled
        self.pending = []           # (due_version, key, sign, fair_at_fill, sigma)
        self.stats = {}             # key -> [n, sum, sumsq]

    @staticmethod
    def key(product, side, qty):
        return (product, side, "L" if qty >= 10 else "S")

    def on_fill(self, product, side, qty, version, fair, sigma):
        if self.enabled and sigma > 0:
            self.pending.append((version + self.horizon, self.key(product, side, qty),
                                 1.0 if side == "BUY" else -1.0, fair, sigma))

    def update(self, version, fair_fn):
        if not self.pending:
            return
        keep = []
        for due, key, sgn, f0, sig in self.pending:
            if version >= due:
                try:
                    x = sgn * (fair_fn(key[0]) - f0) / sig
                except Exception:
                    continue
                s = self.stats.setdefault(key, [0, 0.0, 0.0])
                s[0] += 1
                s[1] += x
                s[2] += x * x
            else:
                keep.append((due, key, sgn, f0, sig))
        self.pending = keep[-2000:]

    def penalty(self, product, side, qty, sigma):
        """Expected adverse move per unit (price units) for a fill on our side."""
        if not self.enabled:
            return 0.0
        s = self.stats.get(self.key(product, side, qty))
        if not s or s[0] < 8:
            return 0.0
        n, mean = s[0], s[1] / s[0]
        var = max(s[2] / n - mean * mean, 1e-9)
        if mean >= 0 or mean / math.sqrt(var / n) > -self.t_stat:
            return 0.0
        return -mean * n / (n + self.shrink) * sigma


# =============================================================================================
# Execution costs (v3)
# =============================================================================================
class CostModel:
    """Per-unit cash cost of an exchange trade of size q:  fee + mult * (half_spread + 0.5 * impact * q).

    half_spread / impact come from market["book"] when the exchange publishes one, otherwise they
    are learned from our own exchange fills (slippage vs the price we saw before trading).  With no
    book and no measured slippage (the demo) the cost is exactly the fee, as in v1/v2."""

    def __init__(self, fv, enabled=True, prior_hs_vol=0.0, prior_impact_vol_per_limit=0.0):
        self.fv = fv
        self.enabled = enabled
        self.prior_hs_vol = prior_hs_vol
        self.prior_imp = prior_impact_vol_per_limit
        self.book = {}           # p -> (half_spread, impact_per_unit) published
        self.obs = {}            # p -> list of (q, slip per unit) from our fills

    def update_book(self, market):
        if not self.enabled:
            return
        book = market.get("book")
        if not isinstance(book, dict):
            return
        for p, b in book.items():
            try:
                self.book[p] = (max(_f(b.get("half_spread")), 0.0), max(_f(b.get("impact_per_unit")), 0.0))
            except Exception:
                continue

    def on_exchange_fill(self, p, side, qty, price, ref):
        if not self.enabled or ref is None or qty <= 0:
            return
        slip = (1.0 if side == "BUY" else -1.0) * (price - ref)
        lst = self.obs.setdefault(p, [])
        lst.append((float(qty), float(slip)))
        if len(lst) > 30:
            del lst[0]

    def params(self, p, sigma):
        """(half_spread, impact_per_unit) in price units."""
        if not self.enabled:
            return 0.0, 0.0
        if p in self.book:
            return self.book[p]
        lst = self.obs.get(p)
        if lst and len(lst) >= 2:
            q = np.array([x[0] for x in lst])
            s = np.array([x[1] for x in lst])
            if q.std() > 1e-9:
                slope, icpt = np.polyfit(q, s, 1)
                return max(float(icpt), 0.0), max(2.0 * float(slope), 0.0)
            return max(float(s.mean()), 0.0), 0.0
        lim = _f(self.fv.specs.get(p, {}).get("max_long"), 0.0) or 1.0
        return self.prior_hs_vol * sigma, self.prior_imp * sigma / lim

    def unit_cost(self, p, qty, price, sigma):
        fee = self.fv.fee(p, price)
        if not self.enabled:
            return fee
        hs, lam = self.params(p, sigma)
        return fee + self.fv.mult(p) * (hs + 0.5 * lam * abs(qty))


# =============================================================================================
# Informed-flow defence (v3)
# =============================================================================================
class FlowToxicity:
    """Markouts of our customer fills `horizon` updates later, in units of the product's per-update
    vol, pooled by customer id, by size class (qty relative to the product's limit) and overall.
    Penalty per unit = sigma * shrunk adverse mean, only where the evidence is reliable (t < -t_stat)."""

    def __init__(self, enabled=True, horizon=10, shrink=10.0, t_stat=3.0, min_obs=20, cid_min_obs=4,
                 dead_zone=0.4):  # noqa
        self.enabled, self.h, self.shrink, self.t, self.min_obs = enabled, horizon, shrink, t_stat, min_obs
        self.cid_min_obs, self.dead_zone = cid_min_obs, dead_zone
        self.pending = []
        self.stats = {}

    @staticmethod
    def size_class(qty, limit):
        r = qty / max(limit, 1e-9)
        return "S" if r < 0.1 else "M" if r < 0.3 else "L"

    def keys(self, cid, qty, limit):
        out = [("all",), ("size", self.size_class(qty, limit))]
        if cid:
            out.append(("cid", str(cid)))
        return out

    def on_fill(self, p, side, qty, limit, cid, version, price_now, sigma):
        if self.enabled and sigma > 0:
            self.pending.append((version + self.h, p, 1.0 if side == "BUY" else -1.0, price_now, sigma,
                                 self.keys(cid, qty, limit)))
            if len(self.pending) > 5000:
                del self.pending[:1000]

    def update(self, version, prices):
        if not self.pending:
            return
        keep = []
        for item in self.pending:
            due, p, sgn, p0, sig, keys = item
            if version >= due:
                if p in prices:
                    x = sgn * (prices[p] - p0) / sig
                    for k in keys:
                        s = self.stats.setdefault(k, [0, 0.0, 0.0])
                        s[0] += 1
                        s[1] += x
                        s[2] += x * x
            else:
                keep.append(item)
        self.pending = keep

    def _adverse(self, key):
        """Shrunk adverse mean markout (vol units).  Customer ids use a shrunk mean with a dead zone
        (works from ~5 fills, rarely fires on random flow); pooled keys keep the strict t-test."""
        s = self.stats.get(key)
        if not s:
            return 0.0
        n, tot = s[0], s[1]
        if key[0] == "cid":
            if n < self.cid_min_obs:
                return 0.0
            shrunk = tot / (n + self.shrink)
            return max(0.0, -shrunk - self.dead_zone)
        if n < self.min_obs:
            return 0.0
        mean = tot / n
        sd = math.sqrt(max(s[2] / n - mean * mean, 1e-9))
        if mean >= 0 or mean / (sd / math.sqrt(n)) > -self.t:
            return 0.0
        return -mean * n / (n + self.shrink)

    def penalty(self, cid, qty, limit, sigma):
        """Expected adverse move (price units per unit) for a fill from this customer/size."""
        if not self.enabled:
            return 0.0
        return sigma * max(self._adverse(k) for k in self.keys(cid, qty, limit))


# =============================================================================================
# Dealer
# =============================================================================================
class Dealer:
    def __init__(self,
                 settlement_rules=None, prior_thresholds=None,
                 # quoting
                 prior_weight=10.0, group_shrink=12.0, lam_order=1.0, lam_notional=0.4,
                 min_unit_profit=-0.01, risk_aversion=0.03, inventory_skew=0.0, max_markup=0.6,
                 route_hurdle=0.003, dual_frame=True, capacity_aware=True, capacity_margin=0.9,
                 # v2 refinements
                 match_std_budget=3.5, tie_jump=None, sample_cap=300, tie_weight=0.5,
                 # pair trading on formula gaps
                 arb_entry=0.07, arb_full=0.15, arb_fraction=1.0, arb_mode="ramp+close",
                 arb_dp_threshold=0.10, arb_close=(0.095, 0.085, 0.075, 0.04),
                 # hedging
                 hedge_band=2.0, final_band=0.5,
                 # risk guard
                 drawdown_stop=400.0, time_budget=0.30, subsidy_buffer=2.0,
                 # ablation switches
                 use_formula_fair=True, use_learning=True, use_skew=True, use_adverse=False,
                 use_netting=True, use_final_flatten=True, use_prehedge=True, use_arb=True,
                 prehedge_min_p=0.6, probe=True, probe_hi=0.85, probe_lo=0.6, probe_step=0.006,
                 probe_max=0.15, probe_min_obs=1,
                 # v3: execution costs, scale-free thresholds, informed-flow defence
                 use_costs=True, use_scale=True, use_toxicity=False, learn_units="auto",
                 scale_parts=("arb", "band", "span", "risk", "budget", "units"),
                 arb_entry_sd=0.7, arb_full_sd=1.5, arb_close_sd=(0.95, 0.85, 0.75, 0.4), gap_prior_rel=0.0005,
                 gap_rms_prior=None, gap_ewma=0.998,
                 hedge_band_risk=0.64, hedge_max_impact_vol=0.5, prehedge_gamma=0.05,
                 drawdown_stop_R=10.0, subsidy_buffer_R=0.088, budget_notional_ref=800.0,
                 prior_hs_vol=0.0, prior_impact_vol_per_limit=0.0, toxicity_horizon=10, toxicity_dead_zone=0.8, toxicity_cid_min_obs=6,
                 verbose=False):
        self.fv = FairValueModel(SETTLEMENT_RULES if settlement_rules is None else settlement_rules,
                                 use_formula=use_formula_fair)
        self.learner = AuctionLearner(PRIOR_THRESHOLDS if prior_thresholds is None else prior_thresholds,
                                      prior_weight, group_shrink, learn=use_learning,
                                      dual_frame=dual_frame, sample_cap=sample_cap, tie_weight=tie_weight)
        self.markouts = MarkoutTracker(enabled=use_adverse)
        self.costs = CostModel(self.fv, enabled=use_costs, prior_hs_vol=prior_hs_vol,
                               prior_impact_vol_per_limit=prior_impact_vol_per_limit)
        self.tox = FlowToxicity(enabled=use_toxicity, horizon=toxicity_horizon, dead_zone=toxicity_dead_zone,
                                cid_min_obs=toxicity_cid_min_obs)
        self.use_costs, self.use_scale, self.learn_units = use_costs, use_scale, learn_units
        self.scale_parts = set(scale_parts) if use_scale else set()
        self.arb_entry_sd, self.arb_full_sd, self.arb_close_sd = arb_entry_sd, arb_full_sd, tuple(arb_close_sd)
        self.gap_prior_rel = gap_prior_rel
        self.gap_rms_prior = dict(gap_rms_prior or {})   # product -> gap rms estimated offline
        self.gap_ewma = gap_ewma
        self.hedge_band_risk, self.hedge_max_impact_vol = hedge_band_risk, hedge_max_impact_vol
        self.prehedge_gamma = prehedge_gamma
        self.prehedge_min_p = prehedge_min_p
        # price discovery: when we win almost every order we quote on a (product, side), nothing tells us how
        # much more we could charge (wins only bound the rivals from below), so nudge that side's markup up
        self.probe, self.probe_hi, self.probe_lo = probe, probe_hi, probe_lo
        self.probe_step, self.probe_max, self.probe_min_obs = probe_step, probe_max, probe_min_obs
        self.boost = {}                          # (product, side) -> extra markup, in scale units
        self.probe_obs = {}                      # (product, side) -> [quoted, won] since the last update
        self.ph_pred, self.ph_won = 0.0, 0.0      # calibration of P(win) on pre-hedged orders
        self.ph_snapshot = {}                     # order_id -> predicted P(win) at the last pre-hedge
        self.drawdown_stop_R, self.subsidy_buffer_R = drawdown_stop_R, subsidy_buffer_R
        self.budget_notional_ref = budget_notional_ref
        self.units = None             # "abs" | "vol": unit of markups for the auction learner
        self.pvar = {}                # product -> EWMA variance of one update of its own price
        self.gap_ms = {}              # formula product -> EWMA mean square of its gap
        self.R = None                 # portfolio risk scale (PnL std per update at full limits)
        self.notional_ewma = None     # running mean order notional (round-size scale)
        self._seen_orders = set()
        self.lam_order, self.lam_notional = lam_order, lam_notional
        self.min_unit_profit, self.risk_aversion = min_unit_profit, risk_aversion
        self.inventory_skew, self.max_markup, self.route_hurdle = inventory_skew, max_markup, route_hurdle
        self.arb_entry, self.arb_full, self.arb_fraction = arb_entry, arb_full, arb_fraction
        self.arb_mode, self.arb_dp_threshold = arb_mode, arb_dp_threshold
        self.arb_close = tuple(arb_close)
        self.closing_updates = 0          # distinct price versions seen in the final window
        self._closing_version = None
        self.hedge_band, self.final_band = hedge_band, final_band
        self.drawdown_stop, self.time_budget = drawdown_stop, time_budget
        self.subsidy_buffer = subsidy_buffer
        self.capacity_aware, self.capacity_margin = capacity_aware, capacity_margin
        self.match_std_budget = match_std_budget    # max std (PnL) of unhedgeable fill risk per match
        self.tie_jump = tie_jump                    # subsidise only where one tick buys this much P(win)
        self.use_formula_fair, self.use_skew, self.use_netting = use_formula_fair, use_skew, use_netting
        self.use_final_flatten, self.use_prehedge, self.use_arb = use_final_flatten, use_prehedge, use_arb
        self.use_arb = use_arb and use_formula_fair
        self.verbose = verbose

        self.var = {}                 # base -> EWMA variance of one update
        self.prices = {}
        self.price_hist = {}          # version -> prices (short memory, for match references)
        self.version = None
        self.interval_start_version = None
        self.ticks_per_interval = 10
        self.orders = {}              # order_id -> order (current + previous interval)
        self.my_quotes = {}           # order_id -> last price sent (None = declined)
        self.order_plan = {}          # order_id -> (p_win, route, product, our_dir, qty)
        self.prehedge_done_version = None
        self.peak_pnl = 0.0
        self.reduce_only = False
        self.n_errors = 0
        self.arb_hold = {}            # formula product -> units held as gap pairs

    # ------------------------------------------------------------------ helpers
    def _log(self, *a):
        if self.verbose:
            print(*a)

    def _limits(self, p):
        s = self.fv.specs.get(p, {})
        hi = s.get("max_long")
        lo = s.get("max_short")
        return (None if hi is None else _f(hi), None if lo is None else -_f(lo))

    def _room(self, p, pos, delta):
        """Clamp a position change to the limits (never worsening a breach)."""
        hi, lo = self._limits(p)
        if delta > 0 and hi is not None:
            delta = min(delta, max(hi - pos, 0.0))
        if delta < 0 and lo is not None:
            delta = max(delta, min(lo - pos, 0.0))
        return delta

    def _sigma(self, b):
        v = self.var.get(b)
        if v:
            return math.sqrt(v)
        if b in MOVE_STD:
            return MOVE_STD[b]
        return REL_MOVE_STD * abs(self.prices.get(b, 100.0))

    def _psigma(self, p):
        """Per-update std of a product's own exchange price."""
        v = self.pvar.get(p)
        if v:
            return math.sqrt(v)
        if p in MOVE_STD:
            return MOVE_STD[p]
        return REL_MOVE_STD * abs(self.prices.get(p, 100.0))

    def _scale(self, p):
        """Unit of markups for product p: 1 (absolute, demo-like) or its vol relative to demo A."""
        if "units" not in self.scale_parts or self.units != "vol":
            return 1.0
        return max(self._psigma(p) / 0.32, 1e-6)

    def _setup_scale(self):
        if self.units is not None or not self.prices:
            return
        if self.learn_units in ("abs", "vol"):
            self.units = self.learn_units
        else:
            sig = [self._psigma(p) for p in self.fv.specs if p in self.prices]
            self.units = "vol" if sig and max(sig) > 3.0 * max(min(sig), 1e-12) else "abs"
        self._risk_scale()

    def _risk_scale(self):
        tot = 0.0
        for p, sp in self.fv.specs.items():
            if p in self.prices:
                lim = _f(sp.get("max_long"), 0.0) or 0.0
                tot += (lim * self._psigma(p) * self.fv.mult(p)) ** 2
        self.R = math.sqrt(tot) if tot > 0 else 22.6
        return self.R

    def _gap_prior(self, p, prices):
        if p in self.gap_rms_prior:
            return float(self.gap_rms_prior[p])
        return self.gap_prior_rel * abs(self.fv.fair(p, prices))

    def _gap_rms(self, p):
        ms = self.gap_ms.get(p)
        if ms is None:
            return self._gap_prior(p, self.prices)
        return math.sqrt(ms)

    def _observe(self, market):
        """Track prices by version, volatility, interval boundaries."""
        prices = market.get("prices") or {}
        version = market.get("price_version")
        if not isinstance(version, int):
            self.prices = dict(prices)
            return
        if self.version is not None and version > self.version and self.prices:
            dv = version - self.version
            for b, w in (self.fv.weights or {}).items():
                if b in prices and b in self.prices:
                    d2 = (prices[b] - self.prices[b]) ** 2 / dv
                    self.pvar[b] = 0.97 * self.pvar.get(b, self._psigma(b) ** 2) + 0.03 * d2
                    if w == {b: 1.0}:
                        prior = self._sigma(b) ** 2
                        self.var[b] = 0.97 * self.var.get(b, prior) + 0.03 * d2
                    elif self.use_scale:
                        try:
                            g = prices[b] - self.fv.fair(b, prices)
                            prev = self.gap_ms.get(b, self._gap_prior(b, prices) ** 2)
                            self.gap_ms[b] = self.gap_ewma * prev + (1.0 - self.gap_ewma) * g * g
                        except Exception:
                            pass
        if self.version is None or version != self.version:
            self.price_hist[version] = dict(prices)
            if len(self.price_hist) > 40:
                for v in sorted(self.price_hist)[:-30]:
                    del self.price_hist[v]
        self.version = version
        self.prices = dict(prices)

    def _fair_pnl(self, portfolio):
        """PnL with positions marked at settlement (formula) value rather than exchange price."""
        pnl = _f(portfolio.get("pnl"))
        for p, q in (portfolio.get("positions") or {}).items():
            if q and p in self.prices:
                pnl += q * (self.fv.fair(p, self.prices) - self.prices[p]) * self.fv.mult(p)
        return pnl

    def _is_last_update(self, market):
        """True on the last price update before this interval's matching."""
        if market.get("closing"):
            return False
        v, v0 = self.version, self.interval_start_version
        if isinstance(v, int) and isinstance(v0, int) and v - v0 >= self.ticks_per_interval - 1:
            return True
        closes = market.get("closes_at")
        tick = _f(market.get("interval_seconds"), 5.0) / max(self.ticks_per_interval, 1)
        if closes:
            left = _f(closes) - time.time()
            return 0.0 < left < 0.7 * tick
        return False

    # ------------------------------------------------------------------ hedge cost routes
    def _route_cost(self, b, direction, pos, qty=1.0):
        """Cheapest cash cost per unit of factor exposure added in `direction` (+1/-1) on base b,
        and the instrument.  Formula products holding only b can be used when their gap pays.
        v3: includes spread and size-dependent impact for a hedge of `qty` base units."""
        best_cost, best_inst = math.inf, None
        qty = max(abs(qty), 1.0)
        if self.fv.tradable(b) and b in self.prices and self._room(b, pos.get(b, 0.0), direction) != 0:
            best_cost = self.costs.unit_cost(b, qty, self.prices[b], self._psigma(b)) / self.fv.mult(b)
            best_inst = b
        if not self.use_netting:
            return best_cost, best_inst
        for j in self.fv.single.get(b, ()):
            w = self.fv.weights[j]
            if not self.fv.tradable(j) or j not in self.prices:
                continue
            c = w[b]
            units_dir = direction * (1.0 if c > 0 else -1.0)      # buy j if it adds exposure in direction
            if self._room(j, pos.get(j, 0.0), units_dir) == 0:
                continue
            m = self.fv.mult(j)
            gap = self.prices[j] - self.fv.fair(j, self.prices)
            qj = qty * self.fv.mult(b) / (m * abs(c))
            cost = (self.costs.unit_cost(j, qj, self.prices[j], self._psigma(j)) + units_dir * gap * m) / (m * abs(c))
            if cost < best_cost - (self.route_hurdle if best_inst is not None else 0.0):
                best_cost, best_inst = cost, j
        return best_cost, best_inst

    def _prehedge_capacity(self, b, pos):
        """(up, down): base-b units of exposure a pre-hedge could add / remove within limits."""
        up = down = 0.0
        mb = self.fv.mult(b)
        for j in [b] + list(self.fv.single.get(b, ())):
            if not self.fv.tradable(j) or j not in self.fv.specs:
                continue
            c = self.fv.weights[j].get(b, 0.0) * self.fv.mult(j) / mb
            if not c:
                continue
            r_up = self._room(j, pos.get(j, 0.0), 1e9)
            r_dn = -self._room(j, pos.get(j, 0.0), -1e9)
            if c > 0:
                up += r_up * c
                down += r_dn * c
            else:
                up += r_dn * -c
                down += r_up * -c
        return min(up, 1e7), min(down, 1e7)

    # ================================================================== quote
    def quote(self, orders, market, portfolio):
        try:
            return self._quote(orders or [], market, portfolio)
        except Exception as exc:
            self.n_errors += 1
            self._log("quote error:", repr(exc))
            try:
                return {o["order_id"]: None for o in orders or []}
            except Exception:
                return {}

    def _quote(self, orders, market, portfolio):
        t0 = time.perf_counter()
        self.fv.setup(market["products"])
        self._observe(market)
        prices = self.prices
        self.markouts.update(self.version or 0, lambda p: self.fv.fair(p, self.prices))
        self.tox.update(self.version or 0, prices)
        self.costs.update_book(market)
        self._setup_scale()
        positions = {p: _f(q) for p, q in (portfolio.get("positions") or {}).items()}
        R = self.R if ("risk" in self.scale_parts and self.R) else None
        dd_stop = self.drawdown_stop_R * R if R else self.drawdown_stop
        sub_buf = self.subsidy_buffer_R * R if R else self.subsidy_buffer

        # ---- risk guard: drawdown stop (PnL marked at settlement value)
        pnl = self._fair_pnl(portfolio)
        self.peak_pnl = max(self.peak_pnl, pnl)
        self.reduce_only = (self.peak_pnl - pnl) > dd_stop
        lam_order = 0.0 if self.reduce_only else self.lam_order
        lam_notional = 0.0 if self.reduce_only else self.lam_notional
        floor = max(self.min_unit_profit, 0.01) if self.reduce_only else self.min_unit_profit
        # Subsidy budget: quote below break-even (floor < 0) and pay for volume only while this
        # session's settlement-marked PnL covers it; otherwise fall back to profitable quoting.
        if pnl < sub_buf:
            floor = max(floor, 0.0)
            scale = max(0.0, pnl / sub_buf) if sub_buf > 0 else 1.0
            lam_order *= scale
            lam_notional *= scale

        quotes = {}
        plan = {}
        committed = {}          # (product, our_dir) -> units that could fill this match
        cands = []
        for order in orders:
            if time.perf_counter() - t0 > self.time_budget:
                break           # keep previous quotes for the rest
            oid = order.get("order_id")
            p = order.get("product_id")
            side = order.get("side")
            qty = _f(order.get("quantity"))
            if oid is None or p not in prices or side not in ("BUY", "SELL") or qty <= 0:
                continue
            self.orders[oid] = order
            spec = self.fv.specs.get(p, {})
            tick = _f(spec.get("tick_size"), 0.01) or 0.01
            ref = prices[p]
            mult = self.fv.mult(p)
            our_dir = -1.0 if side == "BUY" else 1.0       # customer BUY -> we sell
            pos = positions.get(p, 0.0)
            done = committed.get((p, our_dir), 0.0)

            # ---- exit value per unit (cash), best feasible route
            hi, lo = self._limits(p)
            after = pos + done + our_dir * qty
            holdable = not ((hi is not None and after > hi + 1e-9) or (lo is not None and after < lo - 1e-9))
            sc = self._scale(p)
            sig_p = self._psigma(p)
            if self.fv.tradable(p):
                self_val = -self.costs.unit_cost(p, qty, ref, sig_p)
            else:
                self_val = -math.inf
            route, exit_val = "self", self_val
            if holdable and (self.use_netting or self.fv.is_base(p)):
                fair = self.fv.fair(p, prices)
                val = our_dir * (fair - ref) * mult
                for b, c in self.fv.weights[p].items():
                    e = our_dir * qty * mult * c                # exposure added on b if filled
                    cost, inst = self._route_cost(b, -1.0 if e > 0 else 1.0, positions,
                                                  abs(e) / self.fv.mult(b))
                    val -= abs(mult * c) * cost
                if val > exit_val:
                    route, exit_val = "factor", val
            if not math.isfinite(exit_val):
                if not holdable:
                    quotes[oid] = None
                    continue
                exit_val = our_dir * (self.fv.fair(p, prices) - ref) * mult
                route = "factor"
            if self.reduce_only and abs(pos + our_dir * qty) > abs(pos):
                quotes[oid] = None
                continue

            # ---- adjustments: inventory skew, adverse selection
            limit = (hi if our_dir > 0 else -lo) if (hi is not None and lo is not None) else None
            if self.use_skew and limit:
                cap = max(abs(hi), abs(lo), 1e-9)
                exit_val -= self.inventory_skew * mult * our_dir * pos / cap
            sig = self._sigma(next(iter(self.fv.weights[p]))) if p in self.fv.weights else self._sigma(p)
            exit_val -= self.markouts.penalty(p, "BUY" if our_dir > 0 else "SELL", qty, sig) * mult
            exit_val -= self.tox.penalty(order.get("customer_id"), qty, max(abs(hi or 0), abs(lo or 0), 1.0),
                                         sig_p) * mult

            # ---- price lattice and expected value
            span = max(self.max_markup * sc, 40 * tick, 3.0 * sig_p if "span" in self.scale_parts else 0.0)
            if side == "BUY":
                p0 = math.ceil(round(ref / tick, 9)) * tick
                lo_m = -span + min(0.0, exit_val / mult)
                k = np.arange(int(math.floor(lo_m / tick)) - 1, int(math.ceil(span / tick)) + 1)
                px = p0 + k * tick
                mk = px - ref
            else:
                p0 = math.floor(round(ref / tick, 9)) * tick
                lo_m = -span + min(0.0, exit_val / mult)
                k = np.arange(int(math.floor(lo_m / tick)) - 1, int(math.ceil(span / tick)) + 1)
                px = p0 - k * tick
                mk = ref - px
            ok = px > 0
            if not ok.any():
                quotes[oid] = None
                continue
            px, mk = px[ok], mk[ok]
            grid = np.round(mk, 6)
            gap = ref - self.fv.fair(p, prices)
            s = self.learner.survival(p, side, grid / sc, (1.0 if side == "BUY" else -1.0) * gap / sc)
            unit = mk * mult + exit_val                                   # cash per unit if filled
            notional = qty * px * mult
            expo = qty * mult * sum(abs(c) for c in self.fv.weights[p].values())
            var_b = self._sigma(next(iter(self.fv.weights[p]))) ** 2
            if self.use_prehedge:
                cs = s * self._ph_calib()
                unc = np.where(cs >= self.prehedge_min_p, s * (1.0 - s), s)
            else:
                unc = s
            ev = s * (qty * unit + lam_order + lam_notional * notional / 1000.0) \
                - self.risk_aversion * var_b * expo * expo * unc
            floor_p = floor * sc
            if self.tie_jump is not None and floor < 0:
                # below break-even only where undercutting by one tick buys a big jump in P(win)
                jump = s - np.append(s[1:], s[-1])
                ok_px = (unit >= 0) | ((unit >= floor_p * mult) & (jump >= self.tie_jump))
                ev = np.where(ok_px, ev, -np.inf)
            else:
                ev = np.where(unit >= floor_p * mult, ev, -np.inf)
            vterm = var_b * expo * expo * s * (1.0 - s)
            xb = {b: our_dir * qty * mult * c / self.fv.mult(b) for b, c in self.fv.weights[p].items()}
            cands.append((oid, side, tick, px, s, ev, xb, route, p, our_dir, qty, vterm))
            if oid not in self._seen_orders:
                self._seen_orders.add(oid)
                x = qty * ref * mult
                self.notional_ewma = x if self.notional_ewma is None else 0.98 * self.notional_ewma + 0.02 * x
            committed[(p, our_dir)] = done + our_dir * qty

        # ---- batch capacity: the expected net fill of this match must fit what can be pre-hedged.
        # Shadow price mu_b per unit of base-b exposure, found by bisection (only when binding).
        mu = {}
        nu_box = [0.0]                  # shadow price of match variance (set by the budget below)

        def chosen(mu_, nu=None):
            nu = nu_box[0] if nu is None else nu
            out = []
            for c in cands:
                pen = sum(mu_.get(b, 0.0) * x for b, x in c[6].items())
                e = c[5] - c[4] * pen if pen else c[5]
                if nu:
                    e = e - nu * c[11]
                i = int(np.argmax(e))
                out.append((i, e[i]))
            return out

        if self.capacity_aware and cands:

            def net(mu_, b):
                tot = 0.0
                for c, (i, v) in zip(cands, chosen(mu_)):
                    if math.isfinite(v) and v > 0 and b in c[6]:
                        tot += c[4][i] * c[6][b]
                return tot

            bases = sorted({b for c in cands for b in c[6]})
            for _ in range(2 if len(bases) > 1 else 1):
                for b in bases:
                    up, down = self._prehedge_capacity(b, positions)
                    f = net(mu, b)
                    hi_ok, lo_ok = self.capacity_margin * down, -self.capacity_margin * up
                    if lo_ok <= f <= hi_ok:
                        continue
                    sign = 1.0 if f > hi_ok else -1.0
                    target = hi_ok if sign > 0 else lo_ok
                    lo_mu, hi_mu = 0.0, self.max_markup * 2
                    for _ in range(12):
                        mid = 0.5 * (lo_mu + hi_mu)
                        mu[b] = sign * mid
                        if sign * (net(mu, b) - target) > 0:
                            lo_mu = mid
                        else:
                            hi_mu = mid
                    mu[b] = sign * hi_mu
        # ---- match variance budget: residual (unhedgeable) fill variance of this match <= budget^2
        if self.match_std_budget is not None and cands:
            # budget is set for a 3-RFQ match; it grows with sqrt(#RFQs) so busy rounds are not choked
            budget = self.match_std_budget ** 2 * max(len(cands), 3) / 3.0
            if "budget" in self.scale_parts and self.notional_ewma:
                budget *= max(self.notional_ewma / self.budget_notional_ref, 1.0) ** 2

            def var_of(nu):
                tot = 0.0
                for c, (i, v) in zip(cands, chosen(mu, nu)):
                    if math.isfinite(v) and v > 0:
                        tot += c[11][i]
                return tot
            if var_of(0.0) > budget:
                lo_nu, hi_nu = 0.0, 1.0
                while var_of(hi_nu) > budget and hi_nu < 1e4:
                    hi_nu *= 4.0
                for _ in range(12):
                    mid = 0.5 * (lo_nu + hi_nu)
                    if var_of(mid) > budget:
                        lo_nu = mid
                    else:
                        hi_nu = mid
                nu_box[0] = hi_nu
        for c, (i, v) in zip(cands, chosen(mu) if (mu or nu_box[0]) else
                             [(int(np.argmax(c[5])), float(np.max(c[5]))) for c in cands]):
            oid, side, tick, px = c[0], c[1], c[2], c[3]
            if not math.isfinite(v) or v <= 0:
                quotes[oid] = None
                continue
            raw = float(px[i])
            b = self.boost.get((c[8], side), 0.0) * self._scale(c[8]) if self.probe else 0.0
            if b:
                raw = raw + b if side == "BUY" else raw - b
            price = float(round_quote(raw, tick, side))
            if price <= 0:
                quotes[oid] = None
                continue
            quotes[oid] = price
            plan[oid] = (float(c[4][i]), c[7], c[8], c[9], c[10])
        for oid, price in quotes.items():
            self.my_quotes[oid] = price
            if price is None:
                plan.pop(oid, None)
        live = {o.get("order_id") for o in orders}
        self.order_plan = {k: v for k, v in {**self.order_plan, **plan}.items()
                           if k in live and self.my_quotes.get(k) is not None}
        return quotes

    # ================================================================== callbacks
    def _update_probe(self):
        for key, (n, w) in list(self.probe_obs.items()):
            if n < self.probe_min_obs:
                continue
            rate = w / n
            b = self.boost.get(key, 0.0)
            if rate > self.probe_hi:
                b = min(b + self.probe_step, self.probe_max)
            elif rate < self.probe_lo:
                b = max(b - 2 * self.probe_step, 0.0)
            self.boost[key] = b
            self.probe_obs[key] = [0, 0]

    def on_market(self, market, portfolio, exchange):
        try:
            if self.probe:
                self._update_probe()
            self.fv.setup(market["products"])
            v_prev = self.version
            self._observe(market)
            v = self.version
            if isinstance(v, int):
                if isinstance(self.interval_start_version, int) and isinstance(v_prev, int):
                    seen = v - self.interval_start_version
                    if 2 <= seen <= 100:
                        self.ticks_per_interval = seen
                self.interval_start_version = v
            live = {o["order_id"] for o in market.get("active_orders", [])}
            if len(self.orders) > 4 * max(len(live), 50):
                keep = list(self.orders.items())[-2 * max(len(live), 50):]
                self.orders = dict(keep)
                self.my_quotes = {k: q for k, q in self.my_quotes.items() if k in self.orders}
            self.order_plan = {}
            if len(self._seen_orders) > 20000:
                self._seen_orders = set(live)
        except Exception as exc:
            self.n_errors += 1
            self._log("market error:", repr(exc))

    def _ph_calib(self):
        """Realised / predicted wins on pre-hedged orders, shrunk to 1 with a prior of 2 orders, capped at 1."""
        return min(1.0, (self.ph_won + 2.0) / (self.ph_pred + 2.0))

    def on_customer_result(self, result):
        try:
            oid = result.get("order_id")
            order = self.orders.get(oid)
            if order is None:
                return
            p, side = order["product_id"], order["side"]
            # The match used the prices of the last update before the new market.
            v = self.interval_start_version
            ref_prices = self.price_hist.get(v - 1) if isinstance(v, int) else None
            if not ref_prices or p not in ref_prices:
                return
            ref = ref_prices[p]
            sgn = 1.0 if side == "BUY" else -1.0
            try:
                shift = sgn * (ref - self.fv.fair(p, ref_prices))
            except Exception:
                shift = 0.0
            sc = self._scale(p)
            shift /= sc
            mine = self.my_quotes.get(oid)
            my_m = None if mine is None else sgn * (mine - ref) / sc
            if self.probe and mine is not None:
                o = self.probe_obs.setdefault((p, side), [0, 0])
                o[0] += 1
                o[1] += 1 if result.get("traded") else 0
            if oid in self.ph_snapshot:
                self.ph_pred += self.ph_snapshot.pop(oid)
                self.ph_won += 1.0 if result.get("traded") else 0.0
            if result.get("status") == "filled" and result.get("price") is not None:
                if result.get("traded"):
                    if my_m is not None:
                        self.learner.add(p, side, "won", my_m, shift)
                else:
                    self.learner.add(p, side, "exact", sgn * (_f(result["price"]) - ref) / sc, shift)
            elif my_m is not None:
                self.learner.add(p, side, "lost", my_m, shift)
        except Exception as exc:
            self.n_errors += 1
            self._log("result error:", repr(exc))

    def on_fill(self, fill, portfolio, exchange):
        try:
            p = fill.get("product_id")
            if fill.get("source") == "customer":
                if p in self.prices and self.fv.weights:
                    b = next(iter(self.fv.weights.get(p, {p: 1.0})))
                    self.markouts.on_fill(p, fill["side"], _f(fill["quantity"]),
                                          self.version or 0, self.fv.fair(p, self.prices), self._sigma(b))
                    hi, lo = self._limits(p)
                    self.tox.on_fill(p, fill["side"], _f(fill["quantity"]), max(abs(hi or 0), abs(lo or 0), 1.0),
                                     fill.get("customer_id"), self.version or 0, self.prices[p], self._psigma(p))
            elif fill.get("source") == "exchange" and p in self.prices:
                self.costs.on_exchange_fill(p, fill.get("side"), _f(fill.get("quantity")), _f(fill.get("price")),
                                            self.prices[p])
        except Exception as exc:
            self.n_errors += 1
            self._log("fill error:", repr(exc))

    # ================================================================== hedge
    def hedge(self, market, portfolio):
        try:
            out = self._hedge(market, portfolio)
            return [(str(p), s, float(q)) for p, s, q in out if q > 0 and s in ("BUY", "SELL")]
        except Exception as exc:
            self.n_errors += 1
            self._log("hedge error:", repr(exc))
            return []

    def _hedge(self, market, portfolio):
        self.fv.setup(market["products"])
        self._observe(market)
        self.costs.update_book(market)
        self._setup_scale()
        prices = self.prices
        closing = bool(market.get("closing"))
        if closing and self.version != self._closing_version:
            self._closing_version = self.version
            self.closing_updates += 1
        start = {p: _f(q) for p, q in (portfolio.get("positions") or {}).items()}
        pos = dict(start)
        for p in self.fv.specs:
            pos.setdefault(p, 0.0)
        trades = []

        def trade(p, delta):
            if p not in self.fv.specs or not self.fv.tradable(p) or p not in prices:
                return 0.0
            lot = _f(self.fv.specs[p].get("lot_size"), 1.0) or 1.0
            delta = self._room(p, pos[p], delta)
            q = round_lot(abs(delta), lot)
            if q <= 0:
                return 0.0
            trades.append((p, "BUY" if delta > 0 else "SELL", float(q)))
            signed = q if delta > 0 else -q
            pos[p] += signed
            return signed

        # 1. Limit repair: customer fills may have taken a product beyond its limit.
        for p in list(pos):
            hi, lo = self._limits(p)
            if hi is not None and pos[p] > hi:
                self._force(trades, pos, p, hi - pos[p])
            elif lo is not None and pos[p] < lo:
                self._force(trades, pos, p, lo - pos[p])

        # 2. Pair trading: formula products vs their formula value (exact at settlement).
        if self.use_arb:
            for p, w in self.fv.weights.items():
                if self.fv.is_base(p) or not self.fv.tradable(p) or p not in prices:
                    continue
                hi, lo = self._limits(p)
                cap = min(hi if hi is not None else 1e9, -lo if lo is not None else 1e9)
                for b, c in w.items():
                    bh, bl = self._limits(b)
                    bcap = min(bh if bh is not None else 1e9, -bl if bl is not None else 1e9)
                    cap = min(cap, bcap * self.fv.mult(b) / max(abs(c) * self.fv.mult(p), 1e-9))
                if cap >= 1e9:
                    cap = 25.0
                gap = prices[p] - self.fv.fair(p, prices)
                fees = (self.fv.fee(p, prices[p]) + sum(abs(c) * self.fv.mult(p) / self.fv.mult(b)
                        * self.fv.fee(b, prices[b]) for b, c in w.items() if b in prices)) / self.fv.mult(p)
                # v3: spread + impact of the pair (price units per unit of p), and the gap's own scale
                mp = self.fv.mult(p)
                hs_p, lam_p = self.costs.params(p, self._psigma(p))
                fixed, lam_tot = fees + hs_p, lam_p
                for b, c in w.items():
                    if b in prices:
                        hs_b, lam_b = self.costs.params(b, self._psigma(b))
                        fixed += abs(c) * hs_b
                        lam_tot += c * c * (mp / self.fv.mult(b)) * lam_b
                rms = self._gap_rms(p) if "arb" in self.scale_parts else None
                target = None
                if self.arb_mode == "dp":
                    # Bang-bang policy from analysis/pair_dp.py: full size beyond the threshold,
                    # hold inside it; thresholds fall in the final window (capacity loses its value).
                    if closing:
                        h = max(1, len(self.arb_close) - self.closing_updates + 1)
                        thr = self.arb_close[-h] if h <= len(self.arb_close) else self.arb_dp_threshold
                    else:
                        thr = self.arb_dp_threshold
                    thr = max(thr, fees * 1.0)
                    if abs(gap) >= thr:
                        target = -math.copysign(math.floor(self.arb_fraction * cap), gap)
                elif closing and self.arb_mode == "ramp+close":
                    # final window: DP thresholds (capacity has no option value left)
                    h = max(1, len(self.arb_close) - self.closing_updates + 1)
                    if rms is not None:
                        close = self.arb_close_sd
                        thr = max(close[-h] * rms if h <= len(close) else self.arb_entry_sd * rms, fixed)
                    else:
                        thr = max(self.arb_close[-h] if h <= len(self.arb_close) else self.arb_dp_threshold, fees)
                    if abs(gap) >= thr:
                        target = -math.copysign(math.floor(self.arb_fraction * cap), gap)
                else:
                    if rms is not None:
                        entry = max(self.arb_entry_sd * rms, 1.5 * fixed)
                        full = max(self.arb_full_sd * rms, entry * 1.5)
                    else:
                        entry, full = max(self.arb_entry, 1.5 * fees), self.arb_full
                    if abs(gap) > entry and not closing:
                        strength = min(1.0, (abs(gap) - entry) / max(full - entry, 1e-9))
                        target = -math.copysign(math.floor(self.arb_fraction * cap * strength), gap)
                if target is not None:
                    if (gap > 0 and pos[p] > target) or (gap < 0 and pos[p] < target):
                        delta = target - pos[p]
                        if self.use_costs and lam_tot > 0:
                            # marginal gain |gap| - fixed - lam_tot * size must stay positive
                            dmax = max(0.0, (abs(gap) - fixed) / lam_tot)
                            delta = math.copysign(min(abs(delta), dmax), delta)
                        # the hedge legs must fit in the bases' limits
                        scale = 1.0
                        for b, c in w.items():
                            need = -c * delta * self.fv.mult(p) / self.fv.mult(b)
                            if need:
                                scale = min(scale, abs(self._room(b, pos.get(b, 0.0), need) / need))
                        got = trade(p, delta * scale)
                        self.arb_hold[p] = self.arb_hold.get(p, 0.0) + got

        # 3. Targets: zero factor exposure, minus the pre-hedge of the coming match.
        last = self.use_prehedge and self._is_last_update(market)
        pre_self, pre_factor = {}, {}
        if last and self.order_plan:
            calib = self._ph_calib()
            self.ph_snapshot = {}
            for oid, (pw, route, p, d, q) in self.order_plan.items():
                pw = pw * calib
                if pw < self.prehedge_min_p:
                    continue
                self.ph_snapshot[oid] = pw
                if route == "self" or not self.use_netting:
                    pre_self[p] = pre_self.get(p, 0.0) - pw * d * q
                else:
                    m = self.fv.mult(p)
                    for b, c in self.fv.weights.get(p, {}).items():
                        pre_factor[b] = pre_factor.get(b, 0.0) - pw * d * q * m * c
        band = self.final_band if (closing and self.use_final_flatten) else self.hedge_band

        def shrink(p, x):
            """Pre-hedge only what is worth its spread/impact: |x| - extra_cost / (2 gamma sigma^2)."""
            if not self.use_costs or not x:
                return x
            hs, lam = self.costs.params(p, self._psigma(p))
            extra = hs + 0.5 * lam * abs(x)
            if extra <= 0:
                return x
            cut = extra / (2.0 * self.prehedge_gamma * max(self._psigma(p) ** 2, 1e-12))
            return math.copysign(max(0.0, abs(x) - cut), x)

        pre_self = {p: shrink(p, x) for p, x in pre_self.items()}
        pre_factor = {b: shrink(b, x / self.fv.mult(b)) * self.fv.mult(b) for b, x in pre_factor.items()}
        pre_done = {}
        for p, x in pre_self.items():
            pre_done[p] = trade(p, x)
            left = x - pre_done[p]
            if abs(left) >= 0.5:
                # limits block a pre-hedge in the product itself: pre-hedge its factors instead
                m = self.fv.mult(p)
                for b, c in self.fv.weights.get(p, {}).items():
                    pre_factor[b] = pre_factor.get(b, 0.0) + left * m * c

        if self.use_netting:
            expo = self.fv.exposure(pos)
            # exposure created by pre-hedging in the product itself (self route) is intended
            for p, x in pre_done.items():
                for b, c in self.fv.weights.get(p, {}).items():
                    expo[b] = expo.get(b, 0.0) - x * self.fv.mult(p) * c
            for b in sorted(set(expo) | set(pre_factor)):
                if b not in self.fv.specs:
                    continue
                need = pre_factor.get(b, 0.0) - expo.get(b, 0.0)        # cash exposure to add
                mb = self.fv.mult(b)
                band_b = band
                if "band" in self.scale_parts and not closing:
                    band_b = max(0.5, self.hedge_band_risk / max(self._psigma(b), 1e-12))
                if abs(need) / mb < band_b:
                    continue
                if self.use_costs:
                    _, lam_b = self.costs.params(b, self._psigma(b))
                    if lam_b > 0:
                        qmax = max(_f(self.fv.specs[b].get("lot_size"), 1.0),
                                   self.hedge_max_impact_vol * self._psigma(b) / lam_b) * (2.0 if closing else 1.0)
                        if abs(need) / mb > qmax:
                            need = math.copysign(qmax * mb, need)
                for _ in range(4):                      # cheapest feasible route first
                    cost, inst = self._route_cost(b, 1.0 if need > 0 else -1.0, pos, abs(need) / mb)
                    if inst is None:
                        break
                    c = self.fv.weights[inst].get(b, 1.0)
                    units = need / (self.fv.mult(inst) * c)
                    if inst != b:
                        units = math.copysign(math.floor(abs(units) + 1e-9), units)
                    got = trade(inst, units)
                    need -= got * self.fv.mult(inst) * c
                    if got == 0 or abs(need) / mb < max(min(band, band_b), 0.5):
                        break
                if abs(need) / mb >= max(min(band, band_b), 0.5):
                    trade(b, need / mb)                  # remainder (odd lots) in the base itself
        else:
            # No netting: every product hedged in itself; only arbitrage pairs are held.
            for p, w in self.fv.weights.items():
                if not self.fv.is_base(p) and p in pos:
                    target = self.arb_hold.get(p, 0.0) + pre_self.get(p, 0.0) * 0
                    if abs(target - pos[p]) >= band:
                        trade(p, target - pos[p])
            pair_need = {}
            for p, w in self.fv.weights.items():
                if not self.fv.is_base(p) and pos.get(p):
                    for b, c in w.items():
                        pair_need[b] = pair_need.get(b, 0.0) - c * pos[p] * self.fv.mult(p) / self.fv.mult(b)
            for b in [p for p in pos if self.fv.is_base(p)]:
                target = pair_need.get(b, 0.0) + pre_factor.get(b, 0.0) / self.fv.mult(b) + pre_done.get(b, 0.0) * 0
                if abs(target - pos[b]) >= band:
                    trade(b, target - pos[b])

        # Reducing trades first, so an intermediate position never breaches a limit.
        trades.sort(key=lambda t: 0 if start.get(t[0]) and (start[t[0]] > 0) == (t[1] == "SELL") else 1)
        return self._merge(trades)

    def _force(self, trades, pos, p, delta):
        """Limit repair trade (always allowed by the exchange since it reduces the breach)."""
        if not self.fv.tradable(p):
            return
        lot = _f(self.fv.specs[p].get("lot_size"), 1.0) or 1.0
        q = round_lot(abs(delta), lot)
        if q < abs(delta) - 1e-9:
            q += lot
        if q > 0:
            trades.append((p, "BUY" if delta > 0 else "SELL", float(q)))
            pos[p] += q if delta > 0 else -q

    @staticmethod
    def _merge(trades):
        """Combine trades in the same product into one net order (keeps fees minimal)."""
        net, order = {}, []
        for p, s, q in trades:
            if p not in net:
                order.append(p)
                net[p] = 0.0
            net[p] += q if s == "BUY" else -q
        out = []
        for p in order:
            x = net[p]
            if abs(x) > 1e-9:
                out.append((p, "BUY" if x > 0 else "SELL", abs(x)))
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
