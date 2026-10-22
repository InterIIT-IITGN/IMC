"""Market-making dealer: round1_hem_v2

Combines the high-performance smart hedge routing of kalp_v4 with the superior
risk controls and multi-basket scalability of round1_hem_v1:

Key Architecture:
  1. Directional Limits & Capacity (from v4):
     - Asymmetric long/short limits (side_limit, skew_limit, arb_cap).
     - Clamps basket arb against constituent leg directional limits.
  2. Smart Hedge Routing (cheap_leg from v4):
     - When hedging base exposure, routes through single-base formula products (e.g. B)
       whenever (fee_B +/- gap_B)/|c| < fee_base.
     - Captures mispricing spread on the hedge itself.
  3. Quote Hedge Credit (hedge_credit from v4):
     - Shares 50% of the cheap-hedge savings into quote edge on base products,
       sharpening quotes to win orders profitably.
  4. Cumulative Directional Limit Guard (from hem_v1):
     - Tracks worst-case committed customer fills on both long and short sides.
     - Never quotes an RFQ that could cumulatively breach max_long or max_short.
  5. Multi-Basket Shared Leg Scaling (from hem_v1):
     - Normalizes basket arbitrage across multiple baskets sharing a base leg,
       guaranteeing zero leg overruns in multi-formula environments.
  6. Batch Flow Jump-Risk Budgeting (from hem_v1):
     - Softly widens quotes if interval flow exceeds max_interval_flow,
       guarding against 1-tick price jump blowouts on large order batches.
  7. Competitive Two-Part Win Bonus & Margin Floor:
     - win_bonus = 0.04 + win_bonus_order / qty to compete against aggressive bots
       while maintaining min_profit floor against 1-tick slippage.
"""
from bisect import bisect_left, bisect_right
import math
import re

from rfq.sdk import round_lot, round_quote

# Settlement rules of the round. Products not listed settle at LAST_PRICE.
SETTLEMENT_RULES = {"A": "LAST_PRICE", "B": "2*A"}

# Prior for threshold T = min(best rival markup, customer limit): demo quantiles.
PRIOR_THRESHOLDS = (0.033, 0.04, 0.048, 0.056, 0.065, 0.075, 0.087, 0.101, 0.12, 0.149)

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
    """P(win | markup) from censored observations of the winning threshold T."""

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
        for i in range(1, len(out)):  # survival cannot rise with markup
            if out[i] > out[i - 1]:
                out[i] = out[i - 1]
        self.cache = (grid, out)
        return out


class Dealer:
    def __init__(self, settlement_rules=None, prior_thresholds=None,
                 prior_weight=10.0, lcb_kappa=0.0,
                 inventory_skew=0.04, win_bonus=0.05, win_bonus_order=0.01, min_profit=0.004,
                 arb_entry=0.07, arb_full=0.15, arb_fraction=0.90,
                 hedge_threshold=1.5, limit_soft=1.01, max_markup=0.5,
                 cheap_leg=True, cheap_margin=0.0, cheap_edge=0.5,
                 max_interval_flow=15.0):
        self.rules_text = dict(SETTLEMENT_RULES if settlement_rules is None else settlement_rules)
        self.prior = list(PRIOR_THRESHOLDS if prior_thresholds is None else prior_thresholds)
        self.prior_weight = prior_weight
        self.lcb_kappa = lcb_kappa
        self.inventory_skew = inventory_skew
        self.win_bonus = win_bonus
        self.win_bonus_order = win_bonus_order
        self.min_profit = min_profit
        self.arb_entry = arb_entry
        self.arb_full = arb_full
        self.arb_fraction = arb_fraction
        self.hedge_threshold = hedge_threshold
        self.limit_soft = limit_soft
        self.max_markup = max_markup
        self.cheap_leg = cheap_leg
        self.cheap_margin = cheap_margin
        self.cheap_edge = cheap_edge
        self.max_interval_flow = max_interval_flow

        self.weights = None          # product -> {base: coefficient}
        self.constants = {}          # product -> constant in formula
        self.models = {}             # product -> ThresholdModel
        self.pooled = ThresholdModel(self.prior, self.prior_weight, max_obs=1000, kappa=lcb_kappa)
        self.surv_cache = {}         # product -> blended P(win | markup)
        self.grids = {}
        self.orders = {}             # order_id -> order
        self.my_quotes = {}          # order_id -> last price sent
        self.prices = {}             # latest exchange prices
        self.match_prices = {}       # prices at matching moment
        self.products = {}

    # ------------------------------------------------------------------ structure
    def setup(self, market):
        """Expand settlement formulas into weights on LAST_PRICE base products."""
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
        """Settlement value implied by current base prices."""
        return self.constants.get(p, 0.0) + sum(c * prices[b] for b, c in self.weights[p].items())

    def hedge_fee(self, p, prices):
        """Fee per unit of hedging p through its base products."""
        return sum(abs(c) * self.unit_fee(b, prices[b]) for b, c in self.weights[p].items()
                   if self.tradable(b))

    def is_base(self, p):
        return self.weights[p] == {p: 1.0}

    def side_limit(self, p, sign):
        """Limit on long (sign > 0) or short (sign < 0) side of p."""
        v = self.products[p].get("max_long" if sign > 0 else "max_short")
        return NO_LIMIT if v is None else v

    def skew_limit(self, p, sign):
        """Limit a position of this sign is measured against."""
        spec = self.products[p]
        first, second = ("max_long", "max_short") if sign > 0 else ("max_short", "max_long")
        return spec.get(first) or spec.get(second) or 0

    def arb_cap(self, p, sign):
        """Biggest basket position on this side that p and its hedge legs can all hold."""
        cap = self.side_limit(p, sign)
        for b, c in self.weights[p].items():
            if b != p and c:
                leg_sign = -sign if c > 0 else sign
                cap = min(cap, self.side_limit(b, leg_sign) / abs(c))
        return cap

    # ------------------------------------------------------------------ win model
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
        out = self.pooled.survival(grid)
        model = self.models.get(p)
        if model is not None and model.count():
            w = model.count() / (model.count() + 15.0)
            out = [w * a + (1 - w) * b for a, b in zip(model.survival(grid), out)]
        self.surv_cache[p] = out
        return out

    def best_markup(self, p, edge, eff_bonus):
        best_m, best_v = None, 0.0
        for m, s in zip(self.grid(p), self.survival(p)):
            v = (m + edge + eff_bonus) * s
            if m + edge >= self.min_profit and v > best_v:
                best_m, best_v = m, v
        return best_m

    # ------------------------------------------------------------------ quoting
    def hedge_credit(self, b, delta, prices, positions, used, pending=0.0):
        """Edge bonus on base asset b because hedge can route through a cheaper mispriced basket."""
        if not (self.cheap_leg and self.cheap_edge):
            return 0.0
        need = -delta
        base_cost = self.unit_fee(b, prices[b])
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

    def quote(self, orders, market, portfolio):
        try:
            return self._quote(orders, market, portfolio)
        except Exception as exc:
            print("quote error:", repr(exc))
            return {o["order_id"]: None for o in orders}

    def _quote(self, orders, market, portfolio):
        self.setup(market)
        prices = market["prices"]
        self.prices = dict(prices)
        positions = portfolio.get("positions", {})
        quotes = {}
        # Track committed buys (+qty to inventory) and sells (-qty) separately per product
        committed_buys = {}
        committed_sells = {}
        committed_flow = {}
        used = {}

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
            limit = self.skew_limit(p, 1 if pos > 0 else -1)
            frac = pos / limit if limit else 0.0

            if side == "BUY":       # customer buys -> we sell
                edge = max(-own_fee, gap - comp_fee) + self.inventory_skew * frac
                delta = -qty
            else:                   # customer sells -> we buy
                edge = max(-own_fee, -gap - comp_fee) - self.inventory_skew * frac
                delta = qty

            # Smart hedge routing credit on base products
            if can_trade and self.is_base(p) and math.isfinite(edge):
                pending_pend = committed_sells.get(p, 0.0) if side == "BUY" else committed_buys.get(p, 0.0)
                edge += self.hedge_credit(p, delta, prices, positions, used, pending_pend)

            # Cumulative Directional Limit Guard:
            # Check worst-case fill if ALL quoted orders on this side fill at once
            max_l = spec.get("max_long")
            max_s = spec.get("max_short")
            if side == "BUY":   # we would sell delta < 0
                worst = pos + committed_sells.get(p, 0.0) + delta
                if max_s is not None and worst < -max_s:
                    edge = -math.inf
            else:               # we would buy delta > 0
                worst = pos + committed_buys.get(p, 0.0) + delta
                if max_l is not None and worst > max_l:
                    edge = -math.inf

            # Batch Flow Jump-Risk Guard
            if math.isfinite(edge) and self.weights:
                for b, c in self.weights[p].items():
                    exp = delta * c
                    projected = committed_flow.get(b, 0.0) + exp
                    if abs(projected) > self.max_interval_flow:
                        excess = abs(projected) - self.max_interval_flow
                        edge -= 0.005 * excess

            if math.isfinite(edge):
                if side == "BUY":
                    committed_sells[p] = committed_sells.get(p, 0.0) + delta
                else:
                    committed_buys[p] = committed_buys.get(p, 0.0) + delta
                if self.weights:
                    for b, c in self.weights[p].items():
                        committed_flow[b] = committed_flow.get(b, 0.0) + delta * c
            else:
                quotes[oid] = None
                continue

            eff_bonus = self.win_bonus + (self.win_bonus_order / max(float(qty), 1.0))
            m = self.best_markup(p, edge, eff_bonus)
            price = None if m is None else (ref + m if side == "BUY" else ref - m)
            quotes[oid] = None if price is None or price <= 0 else round_quote(price, spec["tick_size"], side)

        self.my_quotes.update(quotes)
        return quotes

    # ------------------------------------------------------------------ learning
    def on_market(self, market, portfolio, exchange):
        if self.prices:
            self.match_prices = dict(self.prices)
        self.prices = dict(market["prices"])
        live = {o["order_id"] for o in market.get("active_orders", [])}
        keep = max(len(live), 50)
        if len(self.orders) > 4 * keep:
            self.orders = {k: v for k, v in list(self.orders.items())[-2 * keep:]}
            self.my_quotes = {k: v for k, v in self.my_quotes.items() if k in self.orders}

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
            self.models.setdefault(p, ThresholdModel(self.prior, self.prior_weight, kappa=self.lcb_kappa)).add(kind, w)
            self.pooled.add(kind, w)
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
        """Clamp delta so position stays inside directional limits or reduces breach."""
        spec = self.products[p]
        hi = spec.get("max_long")
        lo = -spec["max_short"] if spec.get("max_short") is not None else None
        if delta > 0 and hi is not None:
            delta = min(delta, max(hi - pos, 0.0))
        if delta < 0 and lo is not None:
            delta = max(delta, min(lo - pos, 0.0))
        return delta

    def _breach(self, p, pos):
        """Delta to bring p back inside limits (0 if already inside)."""
        spec = self.products[p]
        hi, short = spec.get("max_long"), spec.get("max_short")
        if hi is not None and pos > hi:
            return hi - pos
        if short is not None and pos < -short:
            return -short - pos
        return 0.0

    def _cheap_hedge(self, b, need, prices, trade):
        """Cover part of base b's exposure need through formula product when cheaper."""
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
            """How much of basket trade delta the constituent base products can absorb."""
            scale = 1.0
            for b, c in self.weights[p].items():
                if b == p or not self.tradable(b) or c == 0:
                    continue
                need = -c * delta
                got = self._room(b, pos[b], need)
                if need:
                    scale = min(scale, abs(got / need))
            return delta * scale

        # 1. Formula products: Multi-basket shared leg scaling arbitrage
        arb_targets = {}
        for p in self.products:
            if self.is_base(p) or not self.tradable(p):
                continue
            ref, value = prices[p], self.fair(p, prices)
            gap = ref - value
            fees = self.unit_fee(p, ref) + self.hedge_fee(p, prices)
            entry = max(self.arb_entry, fees * 1.5)
            if abs(gap) > entry:
                side = -1 if gap > 0 else 1
                cap = self.arb_cap(p, side)
                strength = min(1.0, (abs(gap) - entry) / max(self.arb_full - entry, 1e-9))
                target = side * round(self.arb_fraction * cap * strength)
                arb_targets[p] = (target, gap)

        # Scale across baskets sharing constituent legs
        if arb_targets:
            base_usage = {}
            for p, (target, gap) in arb_targets.items():
                for b, c in self.weights[p].items():
                    if b != p and c:
                        base_usage[b] = base_usage.get(b, 0.0) + abs(c * target)
            scale_factor = 1.0
            for b, total_need in base_usage.items():
                base_cap = min(self.side_limit(b, 1), self.side_limit(b, -1))
                if total_need > base_cap and base_cap < NO_LIMIT:
                    scale_factor = min(scale_factor, base_cap / total_need)

            for p, (raw_target, gap) in arb_targets.items():
                target = round(raw_target * scale_factor)
                if (gap > 0 and pos[p] > target) or (gap < 0 and pos[p] < target):
                    trade(p, base_room(p, target - pos[p]))

        # Soft limit trimmer for unhedged basket excess
        for p in self.products:
            if self.is_base(p) or not self.tradable(p):
                continue
            cap = self.arb_cap(p, 1 if pos[p] > 0 else -1)
            if cap < NO_LIMIT and abs(pos[p]) > self.limit_soft * cap:
                trade(p, math.copysign(abs(pos[p]) - 0.7 * cap, -pos[p]))

        # 2. Net exposure per base, hedged with base or cheaper formula product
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
                forced = self._breach(b, pos[b])
                spare = need - forced if forced * need > 0 else need
                if spare * need > 0:
                    need -= self._cheap_hedge(b, spare, prices, trade)
            done = trade(b, need) if abs(need) > 1e-9 else 0.0
            if abs(done - need) >= self.products[b]["lot_size"]:
                leftover[b] = done - need

        # 3. Formula hedge for remaining stuck base exposure
        for b, e in leftover.items():
            for p in self.products:
                c = self.weights[p].get(b, 0.0)
                if p == b or not c or not self.tradable(p) or len(self.weights[p]) != 1:
                    continue
                e += c * trade(p, -e / c)
                if abs(e) < self.products[b]["lot_size"]:
                    break

        # Reducing trades go first
        start = {p: float(portfolio["positions"].get(p, 0.0)) for p in self.products}
        trades.sort(key=lambda t: 0 if (start[t[0]] > 0) == (t[1] == "SELL") and start[t[0]] else 1)
        return trades

