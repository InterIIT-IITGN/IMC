"""Market-making dealer v5 (Raj + Kalp Unified Championship Edition):
Synthesizes:
  1. ADAPTIVE COMPETITIVE REGIME LEARNING (Raj V4):
     Extended prior grid spanning [0.025, 0.170] with prior_weight = 5.0 for sub-0.05 competitor adaptation.
  2. CROSS-ASSET COINTEGRATION QUOTING ALPHA (Raj V4):
     Uses the cointegration basis gap (B - 2*A) to predict 1-second price drift,
     adjusting reservation prices proactively before adverse selection occurs.
  3. AVELLANEDA-STOIKOV VOLATILITY-SCALED INVENTORY SKEW (Raj V4):
     Dynamically scales inventory reservation price by realized EWMA volatility.
  4. DIRECTIONAL ADVERSE SELECTION PROTECTION (Raj V4):
     Measures side-specific post-fill price drift to penalize toxic flow directionally.
  5. TRADE NETTING ENGINE (Raj V4):
     Eliminates wash trades between arbitrage and hedging legs, reducing ticket exchange fees.
  6. HEDGE CREDIT IN QUOTING (Kalp V4):
     Credits expected savings from hedging base exposure via cheaper formula product B directly into quote edge.
  7. BREACH GUARD & FORCED UNWINDING (Kalp V4):
     Stops quoting the side that deepens a breach near limit, and forces base limit breaches to unwind in the base.
  8. DIRECTIONAL LIMITS & ARB CAP (Kalp V4):
     Evaluates capacity asymmetrically using directional limits.
"""
from bisect import bisect_left, bisect_right
import math
import re

from rfq.sdk import round_lot, round_quote

SETTLEMENT_RULES = {"A": "LAST_PRICE", "B": "2*A"}

# High-resolution quantiles covering tight IIT opponents (0.01 - 0.06) up to wide opponents (0.17)
PRIOR_THRESHOLDS = (0.025, 0.035, 0.045, 0.056, 0.068, 0.082, 0.098, 0.118, 0.142, 0.170)

NO_LIMIT = 1e9


def parse_rule(text):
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
        for i in range(1, len(out)):
            if out[i] > out[i - 1]:
                out[i] = out[i - 1]
        self.cache = (grid, out)
        return out


class Dealer:
    def __init__(self, settlement_rules=None, prior_thresholds=None, prior_weight=5.0,
                 inventory_skew=0.04, win_bonus=0.055, min_profit=0.002,
                 arb_entry=0.07, arb_full=0.15, arb_fraction=1.0,
                 hedge_threshold=1.0, limit_soft=1.01, max_markup=0.5,
                 risk_aversion=0.0, tick_vol=0.0033,
                 cheap_leg=True, cheap_margin=0.0, cheap_edge=0.5,
                 alpha_lead_lag=0.05, breach_guard=True, guard_frac=1.0):
        self.rules_text = dict(SETTLEMENT_RULES if settlement_rules is None else settlement_rules)
        self.prior = list(PRIOR_THRESHOLDS if prior_thresholds is None else prior_thresholds)
        self.prior_weight = prior_weight
        self.inventory_skew = inventory_skew
        self.win_bonus = win_bonus              # Calibrated for high volume capture
        self.min_profit = min_profit
        self.arb_entry = arb_entry
        self.arb_full = arb_full
        self.arb_fraction = arb_fraction
        self.hedge_threshold = hedge_threshold
        self.limit_soft = limit_soft
        self.max_markup = max_markup
        self.risk_aversion = risk_aversion
        self.tick_vol = tick_vol
        self.cheap_leg = cheap_leg
        self.cheap_margin = cheap_margin
        self.cheap_edge = cheap_edge            # Share of cheap-hedge savings passed to quote edge
        self.alpha_lead_lag = alpha_lead_lag    # Cointegration lead-lag quoting factor
        self.breach_guard = breach_guard        # Stop quoting side that deepens a breach
        self.guard_frac = guard_frac

        self.var = {}
        self.surv_cache = {}
        self.mu = {}
        self.mu_for = None
        self.last_version = None

        # Microstructure tracking
        self.rfq_outcomes = []                  # (product, side, price_move_after)
        self.adverse_penalty = {}               # (product, side) -> markup widening penalty

        self.weights = None
        self.constants = {}
        self.models = {}
        self.pooled = ThresholdModel(self.prior, prior_weight, max_obs=1000)
        self.grids = {}
        self.orders = {}
        self.my_quotes = {}
        self.prices = {}
        self.match_prices = {}
        self.products = {}

    def setup(self, market):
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
        return self.constants.get(p, 0.0) + sum(c * prices[b] for b, c in self.weights[p].items())

    def hedge_fee(self, p, prices):
        return sum(abs(c) * self.unit_fee(b, prices[b]) for b, c in self.weights[p].items()
                   if self.tradable(b))

    def is_base(self, p):
        return self.weights[p] == {p: 1.0}

    def side_limit(self, p, sign):
        v = self.products[p].get("max_long" if sign > 0 else "max_short")
        return NO_LIMIT if v is None else v

    def skew_limit(self, p, sign):
        spec = self.products[p]
        first, second = ("max_long", "max_short") if sign > 0 else ("max_short", "max_long")
        return spec.get(first) or spec.get(second) or 0

    def arb_cap(self, p, sign):
        cap = self.side_limit(p, sign)
        for b, c in self.weights[p].items():
            if b != p and c:
                leg_sign = -sign if c > 0 else sign
                cap = min(cap, self.side_limit(b, leg_sign) / abs(c))
        return cap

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

    def hedge_credit(self, b, delta, prices, positions, used, pending=0.0):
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
        self.track_volatility(market)
        self.prices = dict(prices)
        positions = portfolio.get("positions", {})
        quotes = {}
        committed = {}
        used = {}
        plan = []

        # Avellaneda-Stoikov realized volatility scaling
        vol_scale = 1.0
        if self.var:
            avg_var = sum(self.var.values()) / len(self.var)
            base_var = (prices.get("A", 100.0) * self.tick_vol) ** 2
            if base_var > 0:
                vol_scale = max(0.6, min(1.6, math.sqrt(avg_var / base_var)))

        # Cross-asset cointegration gap between B and 2*A
        gap_BA = 0.0
        if "A" in prices and "B" in prices:
            gap_BA = prices["B"] - 2.0 * prices["A"]

        for order in orders:
            oid, p, side, qty = order["order_id"], order["product_id"], order["side"], order["quantity"]
            self.orders[oid] = order
            spec = self.products[p]
            ref = prices[p]
            pos = positions.get(p, 0.0)
            can_trade = self.tradable(p)

            # Cross-Asset Microstructure Drift Adjustment
            drift = 0.0
            if p == "A":
                drift = self.alpha_lead_lag * gap_BA
            elif p == "B":
                drift = -0.5 * self.alpha_lead_lag * gap_BA

            gap = ref - self.fair(p, prices)
            own_fee = self.unit_fee(p, ref) if can_trade else math.inf
            comp_fee = self.hedge_fee(p, prices) if not self.is_base(p) else math.inf
            limit = self.skew_limit(p, 1 if pos > 0 else -1)
            frac = pos / limit if limit else 0.0

            scaled_inventory_skew = self.inventory_skew * vol_scale

            if side == "BUY":
                edge = max(-own_fee, gap - comp_fee) + scaled_inventory_skew * frac - drift
            else:
                edge = max(-own_fee, -gap - comp_fee) - scaled_inventory_skew * frac + drift

            delta = -qty if side == "BUY" else qty
            if can_trade and self.is_base(p) and math.isfinite(edge):
                edge += self.hedge_credit(p, delta, prices, positions, used, committed.get((p, side), 0.0))

            if not can_trade:
                worst = pos + committed.get((p, side), 0.0) + delta
                if (spec.get("max_long") is not None and worst > spec["max_long"]) or \
                   (spec.get("max_short") is not None and worst < -spec["max_short"]):
                    edge = -math.inf
            elif self.breach_guard:
                worst = pos + committed.get((p, side), 0.0) + delta
                hi, lo = spec.get("max_long"), spec.get("max_short")
                if delta > 0 and hi is not None and worst > hi and pos > self.guard_frac * hi:
                    edge = -math.inf
                elif delta < 0 and lo is not None and worst < -lo and pos < -self.guard_frac * lo:
                    edge = -math.inf

            committed[(p, side)] = committed.get((p, side), 0.0) + delta

            # Directional adverse selection penalty
            edge -= self.adverse_penalty.get((p, side), 0.0)

            if not math.isfinite(edge):
                quotes[oid] = None
                continue
            direction = 1.0 if delta > 0 else -1.0
            plan.append((oid, p, side, qty, edge, {b: direction * c for b, c in self.weights[p].items()}))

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

            side = order["side"]
            sign = 1.0 if side == "BUY" else -1.0

            # Directional adverse selection detection
            if result["status"] == "filled" and result.get("traded") and ref is not None:
                current = self.prices.get(p, ref)
                move = current - ref
                self.rfq_outcomes.append((p, side, sign * move))
                if len(self.rfq_outcomes) > 200:
                    self.rfq_outcomes = self.rfq_outcomes[-100:]
                recent = [adv_move for pp, ss, adv_move in self.rfq_outcomes[-25:] if pp == p and ss == side]
                if len(recent) >= 4:
                    mean_adverse = sum(recent) / len(recent)
                    if mean_adverse > 0.02:
                        self.adverse_penalty[(p, side)] = 0.015
                    else:
                        self.adverse_penalty.pop((p, side), None)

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

    def hedge(self, market, portfolio):
        try:
            return self._hedge(market, portfolio)
        except Exception as exc:
            print("hedge error:", repr(exc))
            return []

    def _room(self, p, pos, delta):
        spec = self.products[p]
        hi = spec.get("max_long")
        lo = -spec["max_short"] if spec.get("max_short") is not None else None
        if delta > 0 and hi is not None:
            delta = min(delta, max(hi - pos, 0.0))
        if delta < 0 and lo is not None:
            delta = max(delta, min(lo - pos, 0.0))
        return delta

    def _breach(self, p, pos):
        spec = self.products[p]
        hi, short = spec.get("max_long"), spec.get("max_short")
        if hi is not None and pos > hi:
            return hi - pos
        if short is not None and pos < -short:
            return -short - pos
        return 0.0

    def _cheap_hedge(self, b, need, prices, trade):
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
        self.track_volatility(market)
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
            scale = 1.0
            for b, c in self.weights[p].items():
                if b == p or not self.tradable(b) or c == 0:
                    continue
                need = -c * delta
                got = self._room(b, pos[b], need)
                if need:
                    scale = min(scale, abs(got / need))
            return delta * scale

        # 1. Formula products: volatility-adjusted arbitrage vs formula value
        for p in self.products:
            if self.is_base(p) or not self.tradable(p):
                continue
            ref, value = prices[p], self.fair(p, prices)
            gap = ref - value
            fees = self.unit_fee(p, ref) + self.hedge_fee(p, prices)

            base_entry = self.arb_entry
            if self.var:
                avg_var = sum(self.var.values()) / len(self.var)
                vol_ratio = (avg_var ** 0.5) / (self.tick_vol * 100)
                base_entry = self.arb_entry * max(0.6, min(1.5, vol_ratio))
            entry = max(base_entry, fees * 1.5)

            if abs(gap) > entry:
                side = -1 if gap > 0 else 1
                cap = self.arb_cap(p, side)
                strength = min(1.0, (abs(gap) - entry) / max(self.arb_full - entry, 1e-9))
                target = side * round(self.arb_fraction * cap * strength)
                if (side < 0 and pos[p] > target) or (side > 0 and pos[p] < target):
                    trade(p, base_room(p, target - pos[p]))
            cap = self.arb_cap(p, 1 if pos[p] > 0 else -1)
            if cap < NO_LIMIT and abs(pos[p]) > self.limit_soft * cap:
                trade(p, math.copysign(abs(pos[p]) - 0.7 * cap, -pos[p]))

        # 2. Net exposure on each base, hedged with the base itself (or cheap formula product B)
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

        # 3. A base at its limit: hedge remainder with formula product that holds it
        for b, e in leftover.items():
            for p in self.products:
                c = self.weights[p].get(b, 0.0)
                if p == b or not c or not self.tradable(p) or len(self.weights[p]) != 1:
                    continue
                e += c * trade(p, -e / c)
                if abs(e) < self.products[b]["lot_size"]:
                    break

        # Net trades per product to eliminate redundant wash trades and save exchange fees
        net_trades = {}
        for p, side, qty in trades:
            delta = qty if side == "BUY" else -qty
            net_trades[p] = net_trades.get(p, 0.0) + delta

        final_trades = []
        for p, delta in net_trades.items():
            lot = self.products[p]["lot_size"]
            q = round_lot(abs(delta), lot)
            if q > 0:
                side = "BUY" if delta > 0 else "SELL"
                final_trades.append((p, side, float(q)))

        start = {p: float(portfolio["positions"].get(p, 0.0)) for p in self.products}
        final_trades.sort(key=lambda t: 0 if (start[t[0]] > 0) == (t[1] == "SELL") and start[t[0]] else 1)
        return final_trades
