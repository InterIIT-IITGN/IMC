"""Market-making dealer: settlement-aware fair value, learned markups, netted hedging, basket arbitrage.

Ideas carried over from the Prosperity trader:
  - fair value from known structure (there: hard-coded FV / linear drift; here: the settlement formulas)
  - take anything clearly mispriced vs fair value (there: crossing asks/bids; here: basket vs formula)
  - inventory skew so flow brings positions back instead of paying to flatten
  - per-product state, everything guarded so one bad product never stops the bot

How it makes money:
  1. QUOTING. Profit on a customer trade = markup + (fair value edge) - cost to hedge. A product that
     settles on a formula (B = 2*A) is worth its formula value, not its own exchange price, so when B
     trades rich we can offer customers a better ask than anyone quoting off B's price and still profit.
     The markup for each RFQ maximises  (markup + edge) * P(win | markup), where P(win) is learned
     online from every RFQ's result (winning prices reveal how tight the competition and customers are).
  2. HEDGING. Exposure is netted across products in terms of the LAST_PRICE "base" products
     (1 B = 2 A of exposure) and hedged with the cheapest instrument: the base itself, or a formula
     product when its fee less its gap to settlement value is lower (sell B to hedge long A when B is rich). Price moves are a zero-mean
     random walk, so hedging is variance control, not profit; netting keeps fees low. Hedge everything
     at once: a deadband (hedge_band) lost PnL in tests, since the B - 2A gap weakly predicts A's moves.
  3. BASKET ARBITRAGE. A formula product converges to its formula at settlement exactly. When
     B - 2A is wider than the round-trip fees, sell the rich side and buy the cheap side; the hedge step
     covers the components. Holding to settlement is free, so the position only grows when the gap is
     more extreme and flips when the gap reverses.

Paste the round's settlement_rules.csv into SETTLEMENT_RULES below (files cannot be read at runtime).
"""
from bisect import bisect_left, bisect_right
import math
import re

from rfq.sdk import round_lot, round_quote

# Settlement rules of the round (copy of settlement_rules.csv). Products not listed settle at LAST_PRICE.
SETTLEMENT_RULES = {"A": "LAST_PRICE", "B": "2*A"}

# Prior for the "threshold" T = min(best competing markup, customer limit), in price units: quantiles
# of the demo's distribution. Online observations take over as results arrive.
PRIOR_THRESHOLDS = (0.033, 0.04, 0.048, 0.056, 0.065, 0.075, 0.087, 0.101, 0.12, 0.149)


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
    """P(win | markup) for one product, from censored observations of the winning threshold T.

    exact w : someone else won at markup w           -> T = w
    won m   : we won at markup m                      -> T > m
    lost m  : RFQ expired while we quoted markup m    -> T < m
    """
    def __init__(self, prior, prior_weight, max_obs=400):
        self.prior = list(prior)
        self.prior_weight = prior_weight
        self.max_obs = max_obs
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
        """P(T > x) for each x in grid (cached until the next observation)."""
        if self.cache is not None and self.cache[0] is grid:
            return self.cache[1]
        # Sorted copies + binary search: O(n log n + grid log n), fast enough for 100s of RFQs.
        prior, exact, won, lost = sorted(self.prior), sorted(self.exact), sorted(self.won), sorted(self.lost)
        pw = self.prior_weight / max(len(prior), 1)
        base_total = (self.prior_weight if prior else 0.0) + len(exact)
        out = []
        for x in grid:
            won_above = len(won) - bisect_left(won, x)
            above = pw * (len(prior) - bisect_right(prior, x)) + (len(exact) - bisect_right(exact, x)) + won_above
            total = base_total + won_above + bisect_right(lost, x)
            out.append(above / total if total > 0 else 0.0)
        # Survival must not increase with the markup.
        for i in range(1, len(out)):
            if out[i] > out[i - 1]:
                out[i] = out[i - 1]
        self.cache = (grid, out)
        return out


class Dealer:
    def __init__(self, settlement_rules=None, prior_thresholds=None, prior_weight=12.0,
                 inventory_skew=0.04, win_bonus=0.06, min_profit=0.002,
                 arb_entry=0.07, arb_full=0.15, arb_fraction=1.0,
                 hedge_threshold=1.0, limit_soft=1.01, max_markup=0.5,
                 risk_aversion=0.0, tick_vol=0.0033,
                 hedge_band=0.0, hedge_to_edge=0.0, closing_band=None,
                 exposure_skew=0.0, cheap_leg=True, cheap_margin=0.0):
        self.rules_text = dict(SETTLEMENT_RULES if settlement_rules is None else settlement_rules)
        self.prior = list(PRIOR_THRESHOLDS if prior_thresholds is None else prior_thresholds)
        self.prior_weight = prior_weight
        self.inventory_skew = inventory_skew    # price units of skew at a full position
        self.win_bonus = win_bonus              # value placed on winning (customer volume points)
        self.min_profit = min_profit            # decline if expected profit per unit is below this
        self.arb_entry = arb_entry              # basket gap where arbitrage starts
        self.arb_full = arb_full                # gap where the arbitrage position is full size
        self.arb_fraction = arb_fraction        # full arbitrage size, as a fraction of the basket's limit
        self.hedge_threshold = hedge_threshold  # hedge a base once |exposure| reaches this many units
        self.limit_soft = limit_soft            # trade a basket back once beyond this fraction of its limit
        self.max_markup = max_markup
        self.risk_aversion = risk_aversion      # penalty on expected net customer flow (flow-to-hedge risk)
        self.tick_vol = tick_vol                # starting guess of the per-update move, as a fraction of price
        self.hedge_band = hedge_band            # leave a base's net exposure unhedged while |exposure| <= this
        self.hedge_to_edge = hedge_to_edge      # 0: hedge to flat; 1: hedge only back to the band's edge
        self.closing_band = closing_band        # band in the final window (None: same as hedge_band)
        self.exposure_skew = exposure_skew      # price units of quote skew per full base limit of net exposure
        self.cheap_leg = cheap_leg              # hedge a base with a formula product when that is cheaper
        self.cheap_margin = cheap_margin        # ... by at least this much per unit of base exposure
        self.var = {}                           # base product -> variance of one price update
        self.surv_cache = {}                    # product -> blended P(win | markup), until new results
        self.mu = {}                            # base -> flow penalty, solved once per set of RFQs
        self.mu_for = None                      # the RFQ ids mu was solved for
        self.last_version = None

        self.weights = None          # product -> {base: coefficient}
        self.constants = {}          # product -> constant in its formula
        self.models = {}             # product -> ThresholdModel
        self.pooled = ThresholdModel(self.prior, prior_weight, max_obs=1000)
        self.grids = {}              # product -> list of markups
        self.orders = {}             # order_id -> order, for results
        self.my_quotes = {}          # order_id -> last price sent (None = declined)
        self.prices = {}             # latest prices seen
        self.match_prices = {}       # prices at the last matching (reference for results)
        self.products = {}

    # ------------------------------------------------------------------ structure
    def setup(self, market):
        """Expand settlement formulas to weights on LAST_PRICE base products (once)."""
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

    def unit_fee(self, p, price):
        spec = self.products[p]
        return spec.get("fee_per_unit", 0.0) + price * spec.get("fee_rate", 0.0)

    def fair(self, p, prices):
        """Settlement value implied by current base prices."""
        return self.constants.get(p, 0.0) + sum(c * prices[b] for b, c in self.weights[p].items())

    def hedge_fee(self, p, prices):
        """Cost per unit of hedging p's exposure with its base products."""
        return sum(abs(c) * self.unit_fee(b, prices[b]) for b, c in self.weights[p].items()
                   if self.products[b].get("tradable_against_exchange", True))

    def is_base(self, p):
        return self.weights[p] == {p: 1.0}

    # ------------------------------------------------------------------ quoting
    def grid(self, p):
        if p not in self.grids:
            tick = self.products[p]["tick_size"]
            top = max(self.max_markup, 30 * tick)
            step = max(tick, (top * 1.6) / 160)
            self.grids[p] = [round(-0.6 * top + i * step, 10) for i in range(int(1.6 * top / step) + 1)]
        return self.grids[p]

    def survival(self, p):
        cached = self.surv_cache.get(p)
        if cached is not None:
            return cached
        grid = self.grid(p)
        own = self.models.get(p)
        out = self.pooled.survival(grid)
        if own is not None and own.count():
            w = own.count() / (own.count() + 15.0)
            out = [w * a + (1 - w) * b for a, b in zip(own.survival(grid), out)]
        self.surv_cache[p] = out
        return out

    def quote(self, orders, market, portfolio):
        try:
            return self._quote(orders, market, portfolio)
        except Exception as exc:          # never crash: keep previous quotes
            print("quote error:", repr(exc))
            return {o["order_id"]: None for o in orders}

    def _quote(self, orders, market, portfolio):
        self.setup(market)
        prices = market["prices"]
        self.track_volatility(market)
        self.prices = dict(prices)
        positions = portfolio.get("positions", {})
        # Net exposure per base, as a fraction of the base's limit: fills that reduce it save a hedge.
        expo_frac = {}
        if self.exposure_skew:
            for q_p, q in positions.items():
                for b, c in self.weights.get(q_p, {}).items():
                    expo_frac[b] = expo_frac.get(b, 0.0) + c * q
            for b in expo_frac:
                spec_b = self.products.get(b, {})
                lim = min(spec_b.get("max_long") or 1e9, spec_b.get("max_short") or 1e9)
                expo_frac[b] = expo_frac[b] / lim if lim < 1e9 else 0.0
        quotes = {}
        committed = {}       # worst-case position change from this interval's quotes, per product
        plan = []            # (oid, product, side, qty, edge, exposure per unit filled)
        for order in orders:
            oid, p, side, qty = order["order_id"], order["product_id"], order["side"], order["quantity"]
            self.orders[oid] = order
            spec = self.products[p]
            ref = prices[p]
            gap = ref - self.fair(p, prices)
            own_fee = self.unit_fee(p, ref) if spec.get("tradable_against_exchange", True) else math.inf
            comp_fee = self.hedge_fee(p, prices) if not self.is_base(p) else math.inf
            limit = spec.get("max_long") or spec.get("max_short") or 0
            frac = positions.get(p, 0.0) / limit if limit else 0.0
            if side == "BUY":       # we sell: cover via buying p, or via the formula's components
                edge = max(-own_fee, gap - comp_fee) + self.inventory_skew * frac
            else:                   # we buy
                edge = max(-own_fee, -gap - comp_fee) - self.inventory_skew * frac
            delta = -qty if side == "BUY" else qty
            if expo_frac:
                d = 1.0 if delta > 0 else -1.0
                edge -= self.exposure_skew * sum(expo_frac.get(b, 0.0) * d * c for b, c in self.weights[p].items())
            # Products that cannot be hedged on the exchange must stay inside their limits.
            if not spec.get("tradable_against_exchange", True):
                worst = positions.get(p, 0.0) + committed.get((p, side), 0.0) + delta
                if (spec.get("max_long") is not None and worst > spec["max_long"]) or                    (spec.get("max_short") is not None and worst < -spec["max_short"]):
                    edge = math.inf * -1
            committed[(p, side)] = committed.get((p, side), 0.0) + delta
            if not math.isfinite(edge):
                quotes[oid] = None
                continue
            direction = 1.0 if delta > 0 else -1.0
            plan.append((oid, p, side, qty, edge, {b: direction * c for b, c in self.weights[p].items()}))

        # All RFQs of an interval can fill at the same match, and every fill carries one price move
        # before it can be hedged. Penalise expected net flow per base (risk = lam * var * flow^2): the
        # per-unit penalty mu must satisfy mu = 2 * lam * var * flow(mu). flow falls as mu rises, so
        # solve it by bisection, one base at a time.
        ids = frozenset(entry[0] for entry in plan)
        solve = ids != self.mu_for
        mu = {} if solve else self.mu
        chosen = {}

        def best(entry):
            oid, p, side, qty, edge, expo = entry
            adj = edge - sum(mu.get(b, 0.0) * x for b, x in expo.items())
            best_m, best_v, best_s = None, 0.0, 0.0
            for m, sv in zip(self.grid(p), self.survival(p)):
                v = (m + adj + self.win_bonus) * sv
                if m + edge >= self.min_profit and v > best_v:
                    best_m, best_v, best_s = m, v, sv
            return best_m, best_s

        if solve and self.risk_aversion > 0 and plan:
            bases = {}
            for entry in plan:
                for b in entry[5]:
                    bases.setdefault(b, []).append(entry)
            steps = 12 if len(plan) <= 200 else 8
            for _ in range(2 if len(bases) > 1 else 1):
                for b, entries in bases.items():
                    scale = 2 * self.risk_aversion * self.var.get(b, 0.0)
                    if scale <= 0:
                        continue
                    lo, hi = -self.max_markup, self.max_markup
                    for _ in range(steps):
                        mid = (lo + hi) / 2
                        mu[b] = mid
                        f = 0.0
                        for entry in entries:
                            m, sv = best(entry)
                            f += entry[3] * entry[5][b] * sv
                        if mid - scale * f < 0:
                            lo = mid
                        else:
                            hi = mid
                    mu[b] = (lo + hi) / 2
        if solve:
            self.mu, self.mu_for = mu, ids
        for entry in plan:
            chosen[entry[0]] = best(entry)[0]

        for oid, p, side, qty, edge, expo in plan:
            m = chosen.get(oid)
            ref = prices[p]
            price = None if m is None else (ref + m if side == "BUY" else ref - m)
            quotes[oid] = None if price is None or price <= 0 else round_quote(price, self.products[p]["tick_size"], side)
        for oid, price in quotes.items():
            self.my_quotes[oid] = price
        return quotes

    def track_volatility(self, market):
        """EWMA of squared per-update price changes of each base product."""
        version = market.get("price_version")
        if self.weights is None or version is None or version == self.last_version:
            return
        prices = market["prices"]
        for b, w in self.weights.items():
            if w != {b: 1.0} or b not in prices:
                continue
            prev = self.prices.get(b)
            if self.last_version is not None and prev is not None and version > self.last_version:
                change2 = (prices[b] - prev) ** 2 / (version - self.last_version)
                self.var[b] = 0.97 * self.var[b] + 0.03 * change2 if b in self.var else change2
            elif b not in self.var:
                self.var[b] = (prices[b] * self.tick_vol) ** 2
        self.last_version = version

    # ------------------------------------------------------------------ learning
    def on_market(self, market, portfolio, exchange):
        # The latest prices seen before a new interval are the reference its matching used.
        if self.prices:
            self.match_prices = dict(self.prices)
        if self.weights is not None:
            self.track_volatility(market)
        self.prices = dict(market["prices"])
        live = {o["order_id"] for o in market.get("active_orders", [])}
        # Keep only what the coming results still need (the previous interval's orders).
        if len(self.orders) > 4 * max(len(live), 50):
            self.orders = {k: v for k, v in list(self.orders.items())[-2 * max(len(live), 50):]}
            self.my_quotes = {k: v for k, v in self.my_quotes.items() if k in self.orders}

    def on_customer_result(self, result):
        try:
            order = self.orders.get(result["order_id"])
            p = result["product_id"]
            ref = self.match_prices.get(p)
            if order is None or ref is None:
                return
            sign = 1.0 if order["side"] == "BUY" else -1.0
            model = self.models.setdefault(p, ThresholdModel(self.prior, self.prior_weight))
            mine = self.my_quotes.get(result["order_id"])
            my_markup = None if mine is None else sign * (mine - ref)
            self.surv_cache.pop(p, None)
            if result["status"] == "filled":
                w = sign * (result["price"] - ref)
                kind = "won" if result.get("traded") else "exact"
                if kind == "won" and my_markup is not None:
                    w = my_markup
                model.add(kind, w)
                self.pooled.add(kind, w)
                self.surv_cache.clear()
            elif my_markup is not None:
                model.add("lost", my_markup)
                self.pooled.add("lost", my_markup)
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
        """Clamp a position change so the position stays inside its limits (or does not worsen a breach)."""
        spec = self.products[p]
        hi = spec.get("max_long")
        lo = -spec["max_short"] if spec.get("max_short") is not None else None
        if delta > 0 and hi is not None:
            delta = min(delta, max(hi - pos, 0.0))
        if delta < 0 and lo is not None:
            delta = max(delta, min(lo - pos, 0.0))
        return delta

    def _cheap_hedge(self, b, need, prices, trade, tradable):
        """Make part of base b's exposure change `need` with a single-base formula product (B = 2*A) when
        that is cheaper per unit of exposure: its fee, less the gap gained by selling it rich or buying it
        cheap against its settlement value. Returns the exposure change made."""
        base_cost = self.unit_fee(b, prices[b])
        lot = self.products[b]["lot_size"]
        got = 0.0
        for p in self.products:
            w = self.weights[p]
            c = w.get(b, 0.0)
            if p == b or not c or len(w) != 1 or not tradable(p) or abs(need - got) < lot:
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
        self.track_volatility(market)
        self.prices = dict(prices)
        pos = {p: float(portfolio["positions"].get(p, 0.0)) for p in self.products}
        trades = []

        def tradable(p):
            return self.products[p].get("tradable_against_exchange", True)

        def trade(p, delta):
            lot = self.products[p]["lot_size"]
            delta = self._room(p, pos[p], delta)
            q = round_lot(abs(delta), lot)
            if q <= 0:
                return 0.0
            side = "BUY" if delta > 0 else "SELL"
            trades.append((p, side, float(q)))
            signed = q if delta > 0 else -q
            pos[p] += signed
            return signed

        def base_room(p, delta):
            """How much of p the base products can absorb when hedging a p trade of size delta."""
            scale = 1.0
            for b, c in self.weights[p].items():
                if b == p or not tradable(b) or c == 0:
                    continue
                need = -c * delta
                got = self._room(b, pos[b], need)
                if need:
                    scale = min(scale, abs(got / need))
            return delta * scale

        # 1. Formula products: arbitrage vs formula value, and pull back from limits.
        for p in self.products:
            if self.is_base(p) or not tradable(p):
                continue
            limit = min(self.products[p].get("max_long") or 1e9, self.products[p].get("max_short") or 1e9)
            # The hedge legs sit in the base products: a basket position can't be bigger than they can hold.
            for b, c in self.weights[p].items():
                if b != p and c:
                    base_cap = min(self.products[b].get("max_long") or 1e9, self.products[b].get("max_short") or 1e9)
                    limit = min(limit, base_cap / abs(c))
            ref, value = prices[p], self.fair(p, prices)
            gap = ref - value
            fees = self.unit_fee(p, ref) + self.hedge_fee(p, prices)
            entry = max(self.arb_entry, fees * 1.5)
            if abs(gap) > entry:
                strength = min(1.0, (abs(gap) - entry) / max(self.arb_full - entry, 1e-9))
                target = -math.copysign(round(self.arb_fraction * limit * strength), gap)
                # Only move in the profitable direction: sell when rich, buy when cheap.
                if gap > 0 and pos[p] > target:
                    trade(p, base_room(p, target - pos[p]))
                elif gap < 0 and pos[p] < target:
                    trade(p, base_room(p, target - pos[p]))
            if limit < 1e9 and abs(pos[p]) > self.limit_soft * limit:
                trade(p, math.copysign(abs(pos[p]) - 0.7 * limit, -pos[p]))

        # 2. Net exposure on each base, hedged with the base itself.
        exposure = {}
        for p, q in pos.items():
            if q:
                for b, c in self.weights[p].items():
                    exposure[b] = exposure.get(b, 0.0) + c * q
        band = self.hedge_band
        if market.get("closing") and self.closing_band is not None:
            band = self.closing_band
        leftover = {}
        for b, e in exposure.items():
            if not tradable(b) or abs(e) < self.hedge_threshold or abs(e) <= band:
                continue
            # Inside the band, price moves are zero mean: carrying the exposure costs variance, not PnL,
            # so only pay fees for the part outside it.
            need = math.copysign(band * self.hedge_to_edge, e) - e     # exposure change wanted
            if self.cheap_leg:
                need -= self._cheap_hedge(b, need, prices, trade, tradable)
            done = trade(b, need) if abs(need) > 1e-9 else 0.0
            if abs(done - need) >= self.products[b]["lot_size"]:
                leftover[b] = done - need
        # 3. A base at its limit: hedge the rest with a formula product that holds it.
        for b, e in leftover.items():
            for p in self.products:
                c = self.weights[p].get(b, 0.0)
                if p == b or not c or not tradable(p) or len(self.weights[p]) != 1:
                    continue
                e += c * trade(p, -e / c)
                if abs(e) < self.products[b]["lot_size"]:
                    break
        # Reducing trades first, so no intermediate position breaches a limit.
        start = {p: float(portfolio["positions"].get(p, 0.0)) for p in self.products}
        trades.sort(key=lambda t: 0 if (start[t[0]] > 0) == (t[1] == "SELL") and start[t[0]] else 1)
        return trades
