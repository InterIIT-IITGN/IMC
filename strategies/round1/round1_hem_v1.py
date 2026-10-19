"""Market-making dealer: round1_hem_v1

Improvements over kalp_v2_round1:
  1. Customer-Fill Hard Limit Guard: Never quote RFQs that would cumulatively breach position limits.
  2. Multi-Basket Shared-Leg Scaling: Proportional scaling across formula products sharing a base leg.
  3. Headroom Reservation (arb_fraction=0.85): Keeps 15% capacity open for fee-free customer flow.
  4. Two-Part win_bonus: bonus_per_unit + bonus_per_order / qty to snipe +1 order count on small lots
     while preserving margin on large notional trades.
  5. Internalization Band: Avoids paying exchange fees for small base exposures (|exp| <= internalize_band)
     during active intervals; relies on inventory skew to cross flow, and flattens fully in the closing window.
  6. Faster Cold-Start Prior: prior_weight reduced from 12.0 to 5.0 for quicker adaptation to opponent markups.
"""
from bisect import bisect_left, bisect_right
import math
import re

from rfq.sdk import round_lot, round_quote

# Settlement rules of the round (copy of settlement_rules.csv). Products not listed settle at LAST_PRICE.
SETTLEMENT_RULES = {"A": "LAST_PRICE", "B": "2*A"}

# Prior for threshold T = min(best competing markup, customer limit) in price units.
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
    """P(win | markup) for one product from censored observations of winning threshold T."""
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
        prior, exact, won, lost = sorted(self.prior), sorted(self.exact), sorted(self.won), sorted(self.lost)
        pw = self.prior_weight / max(len(prior), 1)
        base_total = (self.prior_weight if prior else 0.0) + len(exact)
        out = []
        for x in grid:
            won_above = len(won) - bisect_left(won, x)
            above = pw * (len(prior) - bisect_right(prior, x)) + (len(exact) - bisect_right(exact, x)) + won_above
            total = base_total + won_above + bisect_right(lost, x)
            out.append(above / total if total > 0 else 0.0)
        # Survival must not increase with markup
        for i in range(1, len(out)):
            if out[i] > out[i - 1]:
                out[i] = out[i - 1]
        self.cache = (grid, out)
        return out


class Dealer:
    def __init__(self, settlement_rules=None, prior_thresholds=None, prior_weight=10.0,
                 inventory_skew=0.04, win_bonus=0.01, win_bonus_order=0.0, min_profit=0.015,
                 arb_entry=0.07, arb_full=0.15, arb_fraction=1.0,
                 hedge_threshold=2.0, internalize_band=0.0, limit_soft=1.01, max_markup=0.5,
                 max_interval_flow=12.0, risk_aversion=0.0, tick_vol=0.0033):
        self.rules_text = dict(SETTLEMENT_RULES if settlement_rules is None else settlement_rules)
        self.prior = list(PRIOR_THRESHOLDS if prior_thresholds is None else prior_thresholds)
        self.prior_weight = prior_weight
        self.inventory_skew = inventory_skew
        self.win_bonus = win_bonus
        self.win_bonus_order = win_bonus_order
        self.min_profit = min_profit
        self.arb_entry = arb_entry
        self.arb_full = arb_full
        self.arb_fraction = arb_fraction
        self.hedge_threshold = hedge_threshold
        self.internalize_band = internalize_band
        self.limit_soft = limit_soft
        self.max_markup = max_markup
        self.max_interval_flow = max_interval_flow
        self.risk_aversion = risk_aversion
        self.tick_vol = tick_vol
        self.var = {}
        self.surv_cache = {}
        self.mu = {}
        self.mu_for = None
        self.last_version = None

        self.weights = None
        self.constants = {}
        self.models = {}
        self.pooled = ThresholdModel(self.prior, self.prior_weight, max_obs=1000)
        self.grids = {}
        self.orders = {}
        self.my_quotes = {}
        self.prices = {}
        self.match_prices = {}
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
        except Exception as exc:
            print("quote error:", repr(exc))
            return {o["order_id"]: None for o in orders}

    def _quote(self, orders, market, portfolio):
        self.setup(market)
        prices = market["prices"]
        self.track_volatility(market)
        self.prices = dict(prices)
        positions = portfolio.get("positions", {})
        quotes = {}
        committed = {}       # worst-case position change from this interval's quotes, per product
        committed_flow = {}  # worst-case base exposure change from this interval's quotes, per base
        plan = []            # (oid, product, side, qty, edge, exposure per unit filled, effective_bonus)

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

            if side == "BUY":       # customer buys -> we sell
                edge = max(-own_fee, gap - comp_fee) + self.inventory_skew * frac
            else:                   # customer sells -> we buy
                edge = max(-own_fee, -gap - comp_fee) - self.inventory_skew * frac

            delta = -qty if side == "BUY" else qty
            current_pos = positions.get(p, 0.0)
            worst = current_pos + committed.get(p, 0.0) + delta

            # Hard limit guard: do not quote if this order could cause a position limit breach
            max_l = spec.get("max_long")
            max_s = spec.get("max_short")
            if (max_l is not None and worst > max_l) or (max_s is not None and worst < -max_s):
                edge = -math.inf

            # Batch flow jump-risk guard: widen quotes if taking on excessive one-sided exposure in one interval
            if math.isfinite(edge) and self.weights:
                for b, c in self.weights[p].items():
                    exp = delta * c
                    projected = committed_flow.get(b, 0.0) + exp
                    if abs(projected) > self.max_interval_flow:
                        excess = abs(projected) - self.max_interval_flow
                        edge -= 0.005 * excess

            # Update committed delta and flow for this interval
            if math.isfinite(edge):
                committed[p] = committed.get(p, 0.0) + delta
                if self.weights:
                    for b, c in self.weights[p].items():
                        committed_flow[b] = committed_flow.get(b, 0.0) + delta * c

            if not math.isfinite(edge):
                quotes[oid] = None
                continue

            direction = 1.0 if delta > 0 else -1.0
            eff_bonus = self.win_bonus + (self.win_bonus_order / max(float(qty), 1.0))
            plan.append((oid, p, side, qty, edge, {b: direction * c for b, c in self.weights[p].items()}, eff_bonus))

        ids = frozenset(entry[0] for entry in plan)
        solve = ids != self.mu_for
        mu = {} if solve else self.mu
        chosen = {}

        def best(entry):
            oid, p, side, qty, edge, expo, eff_bonus = entry
            adj = edge - sum(mu.get(b, 0.0) * x for b, x in expo.items())
            best_m, best_v, best_s = None, 0.0, 0.0
            for m, sv in zip(self.grid(p), self.survival(p)):
                v = (m + adj + eff_bonus) * sv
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

        for entry in plan:
            oid, p, side, qty, edge, expo, eff_bonus = entry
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
        if self.prices:
            self.match_prices = dict(self.prices)
        if self.weights is not None:
            self.track_volatility(market)
        self.prices = dict(market["prices"])
        live = {o["order_id"] for o in market.get("active_orders", [])}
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

    def _hedge(self, market, portfolio):
        self.setup(market)
        prices = market["prices"]
        self.track_volatility(market)
        self.prices = dict(prices)
        pos = {p: float(portfolio["positions"].get(p, 0.0)) for p in self.products}
        trades = []
        is_closing = bool(market.get("closing"))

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

        # 1. Formula products: basket arbitrage
        # Multi-basket scaling: calculate desired arbitrage targets first
        arb_targets = {}
        for p in self.products:
            if self.is_base(p) or not tradable(p):
                continue
            limit = min(self.products[p].get("max_long") or 1e9, self.products[p].get("max_short") or 1e9)
            ref, value = prices[p], self.fair(p, prices)
            gap = ref - value
            fees = self.unit_fee(p, ref) + self.hedge_fee(p, prices)
            entry = max(self.arb_entry, fees * 1.5)
            if abs(gap) > entry:
                strength = min(1.0, (abs(gap) - entry) / max(self.arb_full - entry, 1e-9))
                # Reserve headroom (arb_fraction < 1.0) for customer trades
                raw_target = -math.copysign(round(self.arb_fraction * limit * strength), gap)
                arb_targets[p] = (raw_target, gap, limit)

        # Multi-basket shared leg collision prevention
        if arb_targets:
            base_usage = {}
            for p, (target, gap, limit) in arb_targets.items():
                for b, c in self.weights[p].items():
                    if b != p and c:
                        base_usage[b] = base_usage.get(b, 0.0) + abs(c * target)
            scale_factor = 1.0
            for b, total_need in base_usage.items():
                base_cap = min(self.products[b].get("max_long") or 1e9, self.products[b].get("max_short") or 1e9)
                if total_need > base_cap:
                    scale_factor = min(scale_factor, base_cap / total_need)

            for p, (raw_target, gap, limit) in arb_targets.items():
                target = round(raw_target * scale_factor)
                if gap > 0 and pos[p] > target:
                    trade(p, base_room(p, target - pos[p]))
                elif gap < 0 and pos[p] < target:
                    trade(p, base_room(p, target - pos[p]))

        for p in self.products:
            if self.is_base(p) or not tradable(p):
                continue
            limit = min(self.products[p].get("max_long") or 1e9, self.products[p].get("max_short") or 1e9)
            if limit < 1e9 and abs(pos[p]) > self.limit_soft * limit:
                trade(p, math.copysign(abs(pos[p]) - 0.7 * limit, -pos[p]))

        # 2. Net exposure on each base, with Internalization Band
        exposure = {}
        for p, q in pos.items():
            if q:
                for b, c in self.weights[p].items():
                    exposure[b] = exposure.get(b, 0.0) + c * q

        leftover = {}
        for b, e in exposure.items():
            if not tradable(b):
                continue
            # Lazy hedging / internalization band: inside the band, do not pay exchange fees during active session
            if not is_closing and abs(e) <= self.internalize_band:
                continue
            # If outside the band, hedge the excess back down to the band (or fully flatten if closing)
            target_hedge_qty = abs(e) if is_closing else (abs(e) - self.internalize_band)
            if target_hedge_qty < self.hedge_threshold:
                continue
            hedge_delta = -math.copysign(target_hedge_qty, e)
            done = trade(b, hedge_delta)
            if abs(e + done) >= self.products[b]["lot_size"]:
                leftover[b] = e + done

        # 3. A base at its limit: hedge the rest with a formula product that holds it
        for b, e in leftover.items():
            for p in self.products:
                c = self.weights[p].get(b, 0.0)
                if p == b or not c or not tradable(p) or len(self.weights[p]) != 1:
                    continue
                e += c * trade(p, -e / c)
                if abs(e) < self.products[b]["lot_size"]:
                    break

        # Reducing trades first, so no intermediate position breaches a limit
        start = {p: float(portfolio["positions"].get(p, 0.0)) for p in self.products}
        trades.sort(key=lambda t: 0 if (start[t[0]] > 0) == (t[1] == "SELL") and start[t[0]] else 1)
        return trades

