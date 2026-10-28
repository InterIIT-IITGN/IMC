"""Round 3 port of kalp_v6_round1 (round3/arena/make_ports.py): legacy quoting + R3 chassis (see the end of the file)."""
"""kalp_v6_round1 - kalp_v5_round1 retuned for a crowded field of tight rivals (three default changes).

  win_bonus     0.06 -> 0.15   value per unit won; lets us undercut tight rivals and win far more orders.
  PRIOR_THRESHOLDS             tighter start for P(win): 20 quantiles 0.0064-0.1489 (from sayeed_r1_v2).
  prior_weight  12  -> 6       the prior counts as 6 observations, so learning takes over sooner.
Everything else is v5 (net_trades on, trim_to_cap on, arb_aware_skew off, arb_vol off).

Later fixes (2026-10-20):
  on_market       wrapped in try/except, like the other callbacks, so an error can't disconnect the bot.
  trim_own_breach (on)  a formula product past its own limit is trimmed even inside limit_soft's 1% band,
                  which at limits of 100+ let a 1-5 unit breach be charged every interval. No effect at the
                  demo limits (1% of 25 is under one unit).
Tested in an 8-bot arena at 30 RFQs per interval; see round1/explanations/kalp_v6_round1.md.

kalp_v5_round1 header follows.

kalp_v5_round1 - kalp_v4_round1 plus three small changes, each behind its own switch:
  net_trades      (on)  net the hedge's exchange trades per product before sending (saves fees).
  arb_aware_skew  (off) skew quotes on net unhedged exposure, not on a deliberate basket position.
  trim_to_cap     (on)  trim an over-limit basket back to its cap, not 0.7 x cap.
  arb_vol         (off) scale the arbitrage entry gap by realized volatility; tested, made PnL worse.
See round1/explanations/kalp_v5_round1.md.

Original v4 docstring follows.

kalp_v4_round1 - Round 1 dealer, built on kalp_v3_round1 (from IG_v1_strat_r1, win_bonus 0.06).

Same engine as v3: products are valued at what they settle at (B = 2*A, not B's own price), markups
are chosen per RFQ from a win probability learned online, exposure is netted across products and
hedged with the cheapest instrument, and a rich/cheap formula product is traded against its formula
and held to settlement.

What changed from v3 (each piece has its own switch, see Dealer.__init__):
  1. Directional limits. Skew and arbitrage size use the limit on the side the position is on, not
     max_long-or-max_short / min(long, short). Identical when limits are symmetric.
  2. Switches for a lighter prior (prior_weight) and a lower confidence bound on P(win) (lcb_kappa).
     Both are left at v3's values: in a mock field the demo prior is right for, a lighter prior cost
     orders, and nothing showed it helping elsewhere. Flip them only if a crowded/mirror field
     shows the early win rate is overestimated.
  3. Quotes on A/B are priced with the hedge route hedge() will actually take. If a fill will be
     hedged through the formula product because that is cheaper, part of that saving goes into the
     edge, limited to the room that route really has (cheap_edge).
  4. A base already past its limit is now fixed in the base itself. v3 could hedge the exposure
     through B instead, leaving A in breach and paying penalties every interval.
  5. Win curves conditioned on the signed settlement gap (gap_buckets, off). Needs the diagnostic in
     the notes to show a real slope before it is worth switching on.

Dropped from v3: hedge_band / hedge_to_edge / closing_band / exposure_skew (all tested and rejected)
and the risk_aversion solver (off in v3, and its cache went stale between price updates).

Paste the round's settlement_rules.csv into SETTLEMENT_RULES (files cannot be read at runtime).
"""
from bisect import bisect_left, bisect_right
import math
import re

from rfq.sdk import round_lot, round_quote

# Settlement rules of the round. Products not listed settle at LAST_PRICE.
SETTLEMENT_RULES = {"A": "LAST_PRICE", "B": "LAST_PRICE", "C": "A + B"}

# Prior for the win threshold T = min(best rival markup, customer limit): demo quantiles.
PRIOR_THRESHOLDS = (0.0064, 0.0113, 0.0148, 0.0176, 0.0201, 0.0227, 0.0254, 0.0286, 0.032, 0.0354,
                    0.039, 0.0428, 0.0471, 0.0523, 0.0587, 0.0682, 0.0811, 0.0962, 0.1163, 0.1489)

NO_LIMIT = 1e9


def parse_rule(text):
    """'2*A - 0.5*B + 3' -> {'A': 2.0, 'B': -0.5, '': 3.0}; LAST_PRICE -> None."""
    text = str(text).replace(" ", "")
    if text.upper() == "LAST_PRICE":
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


class ThresholdModel:
    """P(win | markup) from censored observations of the winning threshold T.

    exact w : a rival won at markup w         -> T = w
    won m   : we won at markup m              -> T > m
    lost m  : the RFQ expired at our markup m -> T < m
    """

    def __init__(self, prior, prior_weight, max_obs=400, kappa=0.0):
        self.prior = list(prior)
        self.prior_weight = prior_weight
        self.max_obs = max_obs
        self.kappa = kappa
        self.exact, self.won, self.lost = [], [], []
        self.cache = None

    def add(self, kind, value):
        bucket = {"exact": self.exact, "won": self.won, "lost": self.lost}[kind]
        bucket.append(value)
        if len(bucket) > self.max_obs:
            del bucket[0]
        self.cache = None

    def count(self):
        return len(self.exact) + len(self.won) + len(self.lost)

    def survival(self, grid):
        """P(T > x) for each x in the grid, cached until the next observation."""
        if self.cache is not None and self.cache[0] is grid:
            return self.cache[1]
        prior, exact, won, lost = sorted(self.prior), sorted(self.exact), sorted(self.won), sorted(self.lost)
        pw = self.prior_weight / max(len(prior), 1)
        base_total = (self.prior_weight if prior else 0.0) + len(exact)
        out = []
        for x in grid:
            won_above = len(won) - bisect_left(won, x)
            above = pw * (len(prior) - bisect_right(prior, x)) + (len(exact) - bisect_right(exact, x)) + won_above
            total = base_total + won_above + bisect_right(lost, x)
            s = above / total if total > 0 else 0.0
            if self.kappa and total > 0:
                s = max(0.0, s - self.kappa * math.sqrt(s * (1.0 - s) / total))
            out.append(s)
        for i in range(1, len(out)):          # survival can't rise with the markup
            if out[i] > out[i - 1]:
                out[i] = out[i - 1]
        self.cache = (grid, out)
        return out


class Dealer:
    def __init__(self, settlement_rules=None, prior_thresholds=None,
                 prior_weight=6.0, lcb_kappa=0.0,
                 inventory_skew=0.04, win_bonus=0.15, min_profit=0.002,
                 arb_entry=0.07, arb_full=0.15, arb_fraction=1.0,
                 hedge_threshold=1.0, limit_soft=1.01, max_markup=0.5,
                 cheap_leg=True, cheap_margin=0.0, cheap_edge=0.5,
                 gap_buckets=False, gap_ticks=2.0, breach_guard=True, guard_frac=1.0,
                 trim_own_breach=True, net_trades=True, arb_aware_skew=False, trim_to_cap=True, arb_vol=False, vol_fast=0.2, vol_slow=0.02, vol_lo=0.6, vol_hi=1.6):
        self.rules_text = dict(SETTLEMENT_RULES if settlement_rules is None else settlement_rules)
        self.prior = list(PRIOR_THRESHOLDS if prior_thresholds is None else prior_thresholds)
        self.prior_weight = prior_weight        # prior is worth this many observations
        self.lcb_kappa = lcb_kappa              # std errors subtracted from P(win); 0 = point estimate
        self.inventory_skew = inventory_skew    # price shift at a full position
        self.win_bonus = win_bonus              # value per unit won (customer volume / order points)
        self.min_profit = min_profit            # never quote below this profit per unit
        self.arb_entry = arb_entry              # gap where the basket arbitrage starts
        self.arb_full = arb_full                # gap where it is full size
        self.arb_fraction = arb_fraction        # full size as a fraction of the basket's limit
        self.hedge_threshold = hedge_threshold  # hedge a base once |exposure| reaches this
        self.limit_soft = limit_soft            # trim a basket beyond this fraction of its cap
        self.max_markup = max_markup
        self.cheap_leg = cheap_leg              # hedge a base through a formula product when cheaper
        self.cheap_margin = cheap_margin        # ... by at least this much per unit of exposure
        self.cheap_edge = cheap_edge            # share of that saving credited to the quote (0 = off)
        self.gap_buckets = gap_buckets          # condition win curves on the signed settlement gap
        self.gap_ticks = gap_ticks              # width of the neutral gap bucket, in ticks
        self.breach_guard = breach_guard        # don't quote a fill that deepens a breach when already near the limit
        self.guard_frac = guard_frac            # "near" = position at least this fraction of the limit

        self.net_trades = net_trades            # net exchange trades per product before sending, avoiding wash-trade fees

        self.arb_aware_skew = arb_aware_skew    # skew on net unhedged exposure, not on a deliberate arbitrage position
        self.trim_to_cap = trim_to_cap          # trim an over-limit basket back to its cap (else to 0.7 x cap)
        self.trim_own_breach = trim_own_breach  # also trim any whole lot past p's own limit, inside limit_soft's band
        self.arb_vol = arb_vol                  # scale the arbitrage entry/full gaps by realized volatility
        self.vol_fast, self.vol_slow = vol_fast, vol_slow   # EWMA weights: recent and long-run |price change|
        self.vol_lo, self.vol_hi = vol_lo, vol_hi           # clamp on the volatility factor
        self.vol_fast_ewma, self.vol_slow_ewma, self.last_seen = {}, {}, {}

        self.weights = None          # product -> {base: coefficient}
        self.constants = {}          # product -> constant in its formula
        self.models = {}             # product -> ThresholdModel
        self.gap_models = {}         # (product, bucket) -> ThresholdModel
        self.pooled = ThresholdModel(self.prior, prior_weight, max_obs=1000, kappa=lcb_kappa)
        self.surv_cache = {}         # (product, bucket) -> blended P(win | markup)
        self.grids = {}
        self.orders = {}             # order_id -> order, for results
        self.my_quotes = {}          # order_id -> last price sent (None = declined)
        self.prices = {}             # latest prices seen
        self.match_prices = {}       # prices the last matching used
        self.products = {}

    # ------------------------------------------------------------------ structure
    def setup(self, market):
        """Expand settlement formulas into weights on the LAST_PRICE base products (once)."""
        self.products = market["products"]
        if self.weights is not None:
            return
        rules = {k: parse_rule(v) for k, v in self.rules_text.items()}
        weights, consts = {}, {}

        def expand(p, depth=0):
            if p in weights:
                return weights[p], consts[p]
            rule = rules.get(p)
            if rule is None or depth > 20:
                weights[p], consts[p] = {p: 1.0}, 0.0
                return weights[p], consts[p]
            w, c = {}, rule.get("", 0.0)
            for name, coef in rule.items():
                if not name:
                    continue
                sub_w, sub_c = expand(name, depth + 1)
                c += coef * sub_c
                for b, x in sub_w.items():
                    w[b] = w.get(b, 0.0) + coef * x
            weights[p], consts[p] = w, c
            return w, c

        for p in self.products:
            expand(p)
        self.weights, self.constants = weights, consts

    def tradable(self, p):
        return self.products[p].get("tradable_against_exchange", True)

    def unit_fee(self, p, price):
        spec = self.products[p]
        return spec.get("fee_per_unit", 0.0) + price * spec.get("fee_rate", 0.0)

    def fair(self, p, prices):
        """Settlement value implied by the current base prices."""
        return self.constants.get(p, 0.0) + sum(c * prices[b] for b, c in self.weights[p].items())

    def hedge_fee(self, p, prices):
        """Fee per unit of hedging p through its base products."""
        return sum(abs(c) * self.unit_fee(b, prices[b]) for b, c in self.weights[p].items()
                   if self.tradable(b))

    def is_base(self, p):
        return self.weights[p] == {p: 1.0}

    def side_limit(self, p, sign):
        """Limit on the long (sign > 0) or short side of p; NO_LIMIT if the spec has none."""
        v = self.products[p].get("max_long" if sign > 0 else "max_short")
        return NO_LIMIT if v is None else v

    def skew_limit(self, p, sign):
        """Limit a position of this sign is measured against (falls back to the other side if unset)."""
        spec = self.products[p]
        first, second = ("max_long", "max_short") if sign > 0 else ("max_short", "max_long")
        return spec.get(first) or spec.get(second) or 0

    def arb_cap(self, p, sign):
        """Biggest basket position on this side that p and its hedge legs can all hold.

        Holding +n of p leaves exposure c*n on each base b; the hedge puts -c*n in b, so the leg
        sits on the long side when -sign*c > 0.
        """
        cap = self.side_limit(p, sign)
        for b, c in self.weights[p].items():
            if b != p and c:
                leg_sign = -sign if c > 0 else sign
                cap = min(cap, self.side_limit(b, leg_sign) / abs(c))
        return cap

    def arb_target(self, p, prices, pos):
        """Position in formula product p the arbitrage wants to hold right now."""
        ref, value = prices[p], self.fair(p, prices)
        gap = ref - value
        fees = self.unit_fee(p, ref) + self.hedge_fee(p, prices)
        entry = max(self.arb_entry, fees * 1.5)
        if abs(gap) > entry:
            side = -1 if gap > 0 else 1
            strength = min(1.0, (abs(gap) - entry) / max(self.arb_full - entry, 1e-9))
            target = side * round(self.arb_fraction * self.arb_cap(p, side) * strength)
            return min(pos, target) if side < 0 else max(pos, target)
        if (gap < 0 and pos > 0) or (gap > 0 and pos < 0):
            return 0.5 * pos
        return 0.0

    # ------------------------------------------------------------------ volatility
    def track_vol(self, prices):
        for p, x in prices.items():
            prev = self.last_seen.get(p)
            self.last_seen[p] = x
            if prev is None:
                continue
            d = abs(x - prev)
            fast, slow = self.vol_fast_ewma.get(p), self.vol_slow_ewma.get(p)
            self.vol_fast_ewma[p] = d if fast is None else fast + self.vol_fast * (d - fast)
            self.vol_slow_ewma[p] = d if slow is None else slow + self.vol_slow * (d - slow)

    def vol_factor(self, p):
        """Recent volatility relative to its long-run level, clamped; 1.0 until there is data."""
        fast, slow = self.vol_fast_ewma.get(p), self.vol_slow_ewma.get(p)
        if not self.arb_vol or not fast or not slow:
            return 1.0
        return min(self.vol_hi, max(self.vol_lo, fast / slow))

    # ------------------------------------------------------------------ win model
    def grid(self, p):
        if p not in self.grids:
            tick = self.products[p]["tick_size"]
            top = max(self.max_markup, 30 * tick)
            step = max(tick, (top * 1.6) / 160)
            self.grids[p] = [round(-0.6 * top + i * step, 10) for i in range(int(1.6 * top / step) + 1)]
        return self.grids[p]

    def gap_bucket(self, p, side, gap):
        """-1 / 0 / +1: where the gap sits from our side of the trade (+: formula product rich to sell)."""
        if not self.gap_buckets or self.is_base(p):
            return None
        x = gap if side == "BUY" else -gap
        tau = self.gap_ticks * self.products[p]["tick_size"]
        return 1 if x > tau else -1 if x < -tau else 0

    def survival(self, p, bucket=None):
        key = (p, bucket)
        cached = self.surv_cache.get(key)
        if cached is not None:
            return cached
        grid = self.grid(p)
        out = self.pooled.survival(grid)
        for model in (self.models.get(p), self.gap_models.get(key) if bucket is not None else None):
            if model is not None and model.count():
                w = model.count() / (model.count() + 15.0)
                out = [w * a + (1 - w) * b for a, b in zip(model.survival(grid), out)]
        self.surv_cache[key] = out
        return out

    def best_markup(self, p, edge, bucket):
        best_m, best_v = None, 0.0
        for m, s in zip(self.grid(p), self.survival(p, bucket)):
            v = (m + edge + self.win_bonus) * s
            if m + edge >= self.min_profit and v > best_v:
                best_m, best_v = m, v
        return best_m

    # ------------------------------------------------------------------ quoting
    def quote(self, orders, market, portfolio):
        try:
            return self._quote(orders, market, portfolio)
        except Exception as exc:
            print("quote error:", repr(exc))
            return {o["order_id"]: None for o in orders}

    def hedge_credit(self, b, delta, prices, positions, used, pending=0.0):
        """Edge to add on a base-product fill because its hedge can go through a cheaper formula product.

        Mirrors _cheap_hedge: per unit of b exposure the formula product f costs
        (fee_f +/- gap_f) / |c|. The credit is the saving over hedging in b itself, scaled by how much
        of the fill f can still absorb (room left after earlier RFQs in this pass, `used`).
        """
        if not (self.cheap_leg and self.cheap_edge):
            return 0.0
        need = -delta                      # exposure the hedge has to supply
        base_cost = self.unit_fee(b, prices[b])
        # Any part of the fill that leaves b past its limit is hedged in b, at b's own fee.
        after = positions.get(b, 0.0) + pending + delta
        over = max(after - self.side_limit(b, 1), -self.side_limit(b, -1) - after, 0.0)
        usable = max(0.0, 1.0 - over / abs(delta)) if delta else 0.0
        best = None
        for f, w in self.weights.items():
            c = w.get(b, 0.0)
            if f == b or not c or len(w) != 1 or not self.tradable(f):
                continue
            delta_f = need / c
            buy = delta_f > 0
            gap_f = prices[f] - self.fair(f, prices)
            cost = (self.unit_fee(f, prices[f]) + (gap_f if buy else -gap_f)) / abs(c)
            saving = base_cost - cost - self.cheap_margin
            units = abs(delta_f)
            if saving <= 0 or units < self.products[f]["lot_size"]:
                continue
            spec = self.products[f]
            lim = spec.get("max_long" if buy else "max_short")
            held = positions.get(f, 0.0)
            room = NO_LIMIT if lim is None else (lim - held if buy else lim + held)
            room = max(room - used.get((f, buy), 0.0), 0.0)
            share = min(1.0, room / units)
            if share > 0 and (best is None or saving * share > best[0]):
                best = (saving * share, f, buy, min(room, units))
        if best is None:
            return 0.0
        credit, f, buy, units = best
        used[(f, buy)] = used.get((f, buy), 0.0) + units
        return self.cheap_edge * credit * usable

    def _quote(self, orders, market, portfolio):
        self.setup(market)
        prices = market["prices"]
        self.prices = dict(prices)
        positions = portfolio.get("positions", {})
        quotes = {}
        committed = {}      # worst-case position change from this pass's quotes, per (product, side)
        used = {}           # formula-product room already counted by hedge_credit
        base_exposure, arb_targets = {}, {}
        if self.arb_aware_skew:
            for prod in self.products:
                q = positions.get(prod, 0.0)
                if not self.is_base(prod) and self.tradable(prod):
                    arb_targets[prod] = self.arb_target(prod, prices, q)
                for b, c in self.weights[prod].items():
                    base_exposure[b] = base_exposure.get(b, 0.0) + c * q
        for order in orders:
            oid, p, side, qty = order["order_id"], order["product_id"], order["side"], order["quantity"]
            self.orders[oid] = order
            spec = self.products[p]
            ref = prices[p]
            pos = positions.get(p, 0.0)
            gap = ref - self.fair(p, prices)
            can_trade = self.tradable(p)
            own_fee = self.unit_fee(p, ref) if can_trade else math.inf
            comp_fee = self.hedge_fee(p, prices) if not self.is_base(p) else math.inf
            skew_pos = pos
            if self.arb_aware_skew:
                if self.is_base(p):
                    lim_p = self.skew_limit(p, 1 if pos > 0 else -1)
                    skew_pos = pos if lim_p and abs(pos) > 0.9 * lim_p else base_exposure.get(p, 0.0)
                elif self.tradable(p):
                    skew_pos = pos - arb_targets.get(p, 0.0)
            limit = self.skew_limit(p, 1 if skew_pos > 0 else -1)
            frac = skew_pos / limit if limit else 0.0
            if side == "BUY":       # we sell
                edge = max(-own_fee, gap - comp_fee) + self.inventory_skew * frac
            else:                   # we buy
                edge = max(-own_fee, -gap - comp_fee) - self.inventory_skew * frac
            delta = -qty if side == "BUY" else qty
            if can_trade and self.is_base(p) and math.isfinite(edge):
                edge += self.hedge_credit(p, delta, prices, positions, used, committed.get((p, side), 0.0))
            # A product we can't hedge on the exchange has to stay inside its limits on its own.
            if not can_trade:
                worst = pos + committed.get((p, side), 0.0) + delta
                over_long = spec.get("max_long") is not None and worst > spec["max_long"]
                over_short = spec.get("max_short") is not None and worst < -spec["max_short"]
                if over_long or over_short:
                    edge = -math.inf
            elif self.breach_guard:
                # Stuck near a limit (a hedge was rejected or capped): stop quoting the side that
                # would push the position further past it, so penalties can't keep growing.
                worst = pos + committed.get((p, side), 0.0) + delta
                hi, lo = spec.get("max_long"), spec.get("max_short")
                if delta > 0 and hi is not None and worst > hi and pos > self.guard_frac * hi:
                    edge = -math.inf
                elif delta < 0 and lo is not None and worst < -lo and pos < -self.guard_frac * lo:
                    edge = -math.inf
            committed[(p, side)] = committed.get((p, side), 0.0) + delta
            if not math.isfinite(edge):
                quotes[oid] = None
                continue
            m = self.best_markup(p, edge, self.gap_bucket(p, side, gap))
            price = None if m is None else (ref + m if side == "BUY" else ref - m)
            quotes[oid] = None if price is None or price <= 0 else round_quote(price, spec["tick_size"], side)
        self.my_quotes.update(quotes)
        return quotes

    # ------------------------------------------------------------------ learning
    def on_market(self, market, portfolio, exchange):
        try:
            # The last prices we saw before a new interval are what its matching used.
            if self.prices:
                self.match_prices = dict(self.prices)
            self.prices = dict(market["prices"])
            self.track_vol(self.prices)
            live = {o["order_id"] for o in market.get("active_orders", [])}
            keep = max(len(live), 50)
            if len(self.orders) > 4 * keep:
                self.orders = {k: v for k, v in list(self.orders.items())[-2 * keep:]}
                self.my_quotes = {k: v for k, v in self.my_quotes.items() if k in self.orders}
        except Exception as exc:
            print("market error:", repr(exc))

    def on_customer_result(self, result):
        try:
            order = self.orders.get(result["order_id"])
            p = result["product_id"]
            ref = self.match_prices.get(p)
            if order is None or ref is None:
                return
            sign = 1.0 if order["side"] == "BUY" else -1.0
            mine = self.my_quotes.get(result["order_id"])
            my_markup = None if mine is None else sign * (mine - ref)
            if result["status"] == "filled":
                kind = "won" if result.get("traded") else "exact"
                w = my_markup if (kind == "won" and my_markup is not None) else sign * (result["price"] - ref)
            elif my_markup is not None:
                kind, w = "lost", my_markup
            else:
                return
            bucket = None
            if self.gap_buckets and not self.is_base(p):
                bucket = self.gap_bucket(p, order["side"], ref - self.fair(p, self.match_prices))
            self.models.setdefault(p, ThresholdModel(self.prior, self.prior_weight, kappa=self.lcb_kappa)).add(kind, w)
            self.pooled.add(kind, w)
            if bucket is not None:
                key = (p, bucket)
                self.gap_models.setdefault(key, ThresholdModel(self.prior, self.prior_weight, kappa=self.lcb_kappa)).add(kind, w)
            self.surv_cache.clear()
        except Exception as exc:
            print("result error:", repr(exc))

    # ------------------------------------------------------------------ hedging
    def hedge(self, market, portfolio):
        try:
            return self._hedge(market, portfolio)
        except Exception as exc:
            print("hedge error:", repr(exc))
            return []

    def _room(self, p, pos, delta):
        """Clamp a trade so the position stays inside its limits (or at least doesn't get worse)."""
        spec = self.products[p]
        hi = spec.get("max_long")
        lo = -spec["max_short"] if spec.get("max_short") is not None else None
        if delta > 0 and hi is not None:
            delta = min(delta, max(hi - pos, 0.0))
        if delta < 0 and lo is not None:
            delta = max(delta, min(lo - pos, 0.0))
        return delta

    def _breach(self, p, pos):
        """Trade that would bring p back inside its limits (0 if it already is)."""
        spec = self.products[p]
        hi, short = spec.get("max_long"), spec.get("max_short")
        if hi is not None and pos > hi:
            return hi - pos
        if short is not None and pos < -short:
            return -short - pos
        return 0.0

    def _cheap_hedge(self, b, need, prices, trade):
        """Cover part of base b's exposure change `need` through a single-base formula product when that
        is cheaper per unit: its fee, less the gap earned selling it rich / buying it cheap. Returns the
        exposure change made."""
        base_cost = self.unit_fee(b, prices[b])
        lot = self.products[b]["lot_size"]
        got = 0.0
        for p in self.products:
            w = self.weights[p]
            c = w.get(b, 0.0)
            if p == b or not c or len(w) != 1 or not self.tradable(p) or abs(need - got) < lot:
                continue
            delta_p = (need - got) / c
            gap = prices[p] - self.fair(p, prices)
            cost = (self.unit_fee(p, prices[p]) + (gap if delta_p > 0 else -gap)) / abs(c)
            if cost + self.cheap_margin < base_cost:
                got += c * trade(p, delta_p)
        return got

    def _hedge(self, market, portfolio):
        self.setup(market)
        prices = market["prices"]
        self.prices = dict(prices)
        pos = {p: float(portfolio["positions"].get(p, 0.0)) for p in self.products}
        trades = []

        def trade(p, delta):
            delta = self._room(p, pos[p], delta)
            q = round_lot(abs(delta), self.products[p]["lot_size"])
            if q <= 0:
                return 0.0
            trades.append((p, "BUY" if delta > 0 else "SELL", float(q)))
            signed = q if delta > 0 else -q
            pos[p] += signed
            return signed

        def base_room(p, delta):
            """Part of a p trade of size delta that the base products have room to hedge."""
            scale = 1.0
            for b, c in self.weights[p].items():
                if b == p or not self.tradable(b) or c == 0:
                    continue
                need = -c * delta
                got = self._room(b, pos[b], need)
                if need:
                    scale = min(scale, abs(got / need))
            return delta * scale

        # 1. Formula products: arbitrage against the formula, trim anything beyond its cap.
        for p in self.products:
            if self.is_base(p) or not self.tradable(p):
                continue
            ref, value = prices[p], self.fair(p, prices)
            gap = ref - value
            fees = self.unit_fee(p, ref) + self.hedge_fee(p, prices)
            vf = self.vol_factor(p)
            entry = max(self.arb_entry * vf, fees * 1.5)
            if abs(gap) > entry:
                side = -1 if gap > 0 else 1          # sell when rich, buy when cheap
                cap = self.arb_cap(p, side)
                strength = min(1.0, (abs(gap) - entry) / max(self.arb_full * vf - entry, 1e-9))
                target = side * round(self.arb_fraction * cap * strength)
                if (side < 0 and pos[p] > target) or (side > 0 and pos[p] < target):
                    trade(p, base_room(p, target - pos[p]))
            side = 1 if pos[p] > 0 else -1
            cap = self.arb_cap(p, side)
            own = self.side_limit(p, side)
            if cap < NO_LIMIT and abs(pos[p]) > self.limit_soft * cap:
                trade(p, math.copysign(abs(pos[p]) - (cap if self.trim_to_cap else 0.7 * cap), -pos[p]))
            elif self.trim_own_breach and own < NO_LIMIT and abs(pos[p]) - own >= self.products[p]["lot_size"]:
                # Inside limit_soft's band but past p's own limit: penalised every interval, so trim it.
                trade(p, math.copysign(abs(pos[p]) - own, -pos[p]))

        # 2. Net exposure per base, hedged with the base or a cheaper formula product.
        exposure = {}
        for p, q in pos.items():
            if q:
                for b, c in self.weights[p].items():
                    exposure[b] = exposure.get(b, 0.0) + c * q
        leftover = {}
        for b, e in exposure.items():
            if not self.tradable(b) or abs(e) < self.hedge_threshold:
                continue
            need = -e
            if self.cheap_leg:
                # A base already past its limit has to be fixed in the base, not hedged around.
                forced = self._breach(b, pos[b])
                spare = need - forced if forced * need > 0 else need
                if spare * need > 0:
                    need -= self._cheap_hedge(b, spare, prices, trade)
            done = trade(b, need) if abs(need) > 1e-9 else 0.0
            if abs(done - need) >= self.products[b]["lot_size"]:
                leftover[b] = done - need

        # 3. A base stuck at its limit: hedge what is left through a formula product that holds it.
        for b, e in leftover.items():
            for p in self.products:
                c = self.weights[p].get(b, 0.0)
                if p == b or not c or not self.tradable(p) or len(self.weights[p]) != 1:
                    continue
                e += c * trade(p, -e / c)
                if abs(e) < self.products[b]["lot_size"]:
                    break

        # Reducing trades go first so no step in between breaches a limit.
        start = {p: float(portfolio["positions"].get(p, 0.0)) for p in self.products}
        if self.net_trades:
            net = {}
            for p, side, q in trades:
                net[p] = net.get(p, 0.0) + (q if side == "BUY" else -q)
            trades = []
            for p, d in net.items():
                q = round_lot(abs(d), self.products[p]["lot_size"])
                if q > 0:
                    trades.append((p, "BUY" if d > 0 else "SELL", float(q)))
        trades.sort(key=lambda t: 0 if (start[t[0]] > 0) == (t[1] == "SELL") and start[t[0]] else 1)
        return trades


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
