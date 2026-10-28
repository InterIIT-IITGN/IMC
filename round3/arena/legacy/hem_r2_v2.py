"""Round 2 Strategy v2: Calibrated Size-Aware Survival Pricing + Delta Deadband Hedger."""
from bisect import bisect_right
from collections import deque
import math
import statistics

KEYS = ("A", "B", "C", "D", "E")
WEIGHTS = {"A": (1, 0), "B": (0, 1), "C": (2, 0), "D": (0, 2), "E": (2, 2)}
VOL = {"A": 1.0, "B": 0.62, "C": 2.0, "D": 1.24, "E": 2.35}


def fair_values(px):
    a, b = px["A"], px["B"]
    return {"A": a, "B": b, "C": 2 * a, "D": 2 * b, "E": 2 * a + 2 * b}


def bounds(spec, closing=False):
    hi, lo = spec.get("max_long"), spec.get("max_short")
    if not closing:
        hi = spec.get("interval_max_long", hi)
        lo = spec.get("interval_max_short", lo)
    return (float(hi) if hi is not None else 100.0,
            float(lo) if lo is not None else 100.0)


def tick_price(price, tick, side):
    n = math.ceil(price / tick - 1e-9) if side == "BUY" else math.floor(price / tick + 1e-9)
    return float(round(n * tick, 12))


class Dealer:
    def __init__(self, total_intervals=20, arb_fraction=1.0, hysteresis=2.8,
                 min_edge=0.0, order_bonus=0.16, notional_bonus=0.012,
                 kappa_skew=0.04, delta_deadband=5.0, quote_fraction=1.0, prior_weight=2.0, max_samples=180,
                 hidden_lo=0.03, hidden_hi=0.30, allocation="knapsack",
                 frame="auto", hedge=True, arb=True, fee_floor=0.0):
        self.N = int(total_intervals)
        self.arb_fraction = float(arb_fraction)
        self.hysteresis = float(hysteresis)
        self.min_edge = float(min_edge)
        self.order_bonus = float(order_bonus)
        self.notional_bonus = float(notional_bonus)
        self.kappa_skew = float(kappa_skew)
        self.delta_deadband = float(delta_deadband)
        self.quote_fraction = min(1.0, max(0.0, float(quote_fraction)))
        self.prior_weight = float(prior_weight)
        self.max_samples = int(max_samples)
        self.hidden_lo, self.hidden_hi = float(hidden_lo), float(hidden_hi)
        self.allocation, self.frame = allocation, frame
        self.hedge_on, self.arb_on = bool(hedge), bool(arb)
        self.fee_floor = float(fee_floor)

        self.samples, self.models = {}, {}
        self.orders, self.references = {}, {}
        self.interval = None
        self.errors = 0
        self.last_target = {}

    def _new_interval(self, orders, market):
        iv = market.get("interval_id", 1)
        if iv != self.interval:
            self.interval = iv
            active = {o["order_id"]: o for o in orders}
            for oid in list(self.orders):
                if self.orders[oid].get("expires_interval", iv - 1) < iv - 2:
                    self.orders.pop(oid, None)
                    self.references.pop(oid, None)
            self.orders.update(active)

    def on_customer_result(self, result):
        try:
            oid = result.get("order_id")
            order, ref = self.orders.get(oid), self.references.get(oid)
            if not order or not ref:
                return
            if result.get("status") == "expired" or result.get("price") is None:
                return
            k, q = order["product_id"], int(order["quantity"])
            s = 1 if order["side"] == "BUY" else -1
            mid, fair = ref
            price = float(result["price"])
            sample = (s * (price - mid), s * (price - fair), bool(result.get("traded")))
            key = (k, q)
            self.samples.setdefault(key, deque(maxlen=self.max_samples)).append(sample)
            self.models.pop(key, None)
        except Exception:
            self.errors += 1

    def _model(self, k, q):
        key = (k, q)
        if key in self.models:
            return self.models[key]
        data = list(self.samples.get(key, ()))
        exact = [x for x in data if not x[2]]

        frame = self.frame
        is_tight = False
        if len(exact) >= 6:
            med_off = statistics.median(x[0] for x in exact)
            if med_off < 0.035:
                is_tight = True

        if frame == "auto":
            frame = "fair"
            if len(exact) >= 8:
                n = len(exact)
                var_mid = sum(x[0] ** 2 for x in exact) / n - (sum(x[0] for x in exact) / n) ** 2
                var_fair = sum(x[1] ** 2 for x in exact) / n - (sum(x[1] for x in exact) / n) ** 2
                if var_mid < var_fair:
                    frame = "mid"
        j = 0 if frame == "mid" else 1
        v = VOL[k]
        events = [(x[j], x[2], 1.0) for x in data]
        events += [((-0.08 + 0.02 * i) * v, False, self.prior_weight / 12) for i in range(12)]
        events.sort()
        risk = sum(x[2] for x in events)
        ts, survs, survival = [], [], 1.0
        i = 0
        while i < len(events):
            t, failures, censored = events[i][0], 0.0, 0.0
            while i < len(events) and events[i][0] == t:
                if events[i][1]:
                    censored += events[i][2]
                else:
                    failures += events[i][2]
                i += 1
            if failures and risk > 0:
                survival *= max(0.0, 1.0 - failures / risk)
                ts.append(t)
                survs.append(survival)
            risk -= failures + censored
        model = (ts, survs, frame, is_tight)
        self.models[key] = model
        return model

    def _price(self, order, mid, fair, spec, pos, planned):
        k, q = order["product_id"], int(order["quantity"])
        s = 1 if order["side"] == "BUY" else -1
        tick = float(spec.get("tick_size", 0.01))
        ts, survs, frame, is_tight = self._model(k, q)
        ref = mid if frame == "mid" else fair

        # Mild inventory reservation shift
        hi, lo = bounds(spec)
        cap = (hi + lo) / 2.0
        current_pos = float(pos.get(k, 0.0))
        norm_pos = current_pos / max(1.0, cap)
        res_shift = self.kappa_skew * norm_pos * VOL[k]
        reservation = fair - res_shift

        # Adaptive minimum edge floor
        base_edge = max(self.min_edge, 0.015) if is_tight else self.min_edge
        floor = base_edge * VOL[k] + self.fee_floor * float(spec.get("fee_per_unit", 0.0))

        raw = [fair + s * floor]
        raw += [ref + s * (t - tick) for t in ts]
        raw += [mid + s * (self.hidden_lo + (self.hidden_hi - self.hidden_lo) * i / 10) for i in range(1, 10)]

        # Size-aware bonus: size 2 gets higher bonus per unit, size 10 gets protected
        size_weight = q ** 1.25
        bonus = self.order_bonus / size_weight + self.notional_bonus * mid / 1000.0
        best, value, probability = None, -1.0, 0.0

        ticks = {}
        for p in raw:
            if not math.isfinite(p) or p <= 0:
                continue
            n = math.ceil(p / tick - 1e-9) if s > 0 else math.floor(p / tick + 1e-9)
            ticks[n] = None

        for n in ticks:
            p = float(round(n * tick, 12))
            edge_fair = s * (p - fair)
            if edge_fair < floor - 1e-9:
                continue
            edge_res = s * (p - reservation)
            x = s * (p - ref)
            idx = bisect_right(ts, x + 1e-10) - 1
            beat = survs[idx] if idx >= 0 else 1.0
            off = s * (p - mid)
            accept = min(1.0, max(0.0, (self.hidden_hi - off) / max(1e-9, self.hidden_hi - self.hidden_lo)))
            pw = beat * accept
            ev = (edge_res + bonus) * pw
            if ev > value:
                best, value, probability = p, ev, pw
        return best, value * q, probability

    def quote(self, orders, market, portfolio):
        out = {o["order_id"]: None for o in orders}
        try:
            self._new_interval(orders, market)
            if (market.get("closing") or self.quote_fraction <= 0 or
                    portfolio.get("interval_id", self.interval) < self.interval):
                return out
            px, specs = market["prices"], market["products"]
            fair = fair_values(px)
            pos = portfolio.get("positions", {})
            planned = self._target(market, pos) if self.hedge_on else pos
            groups, price_cache = {}, {}

            for o in orders:
                k, oid = o["product_id"], o["order_id"]
                if k not in fair or k not in specs:
                    continue
                self.orders[oid] = o
                self.references[oid] = (px[k], fair[k])
                cache_key = (k, o["side"], o["quantity"])
                if cache_key not in price_cache:
                    price_cache[cache_key] = self._price(o, px[k], fair[k], specs[k], pos, planned)
                p, ev, pw = price_cache[cache_key]
                if p is not None and ev > 0 and pw > 0:
                    groups.setdefault((k, o["side"]), []).append((o, p, ev))

            for (k, side), group in groups.items():
                hi, lo = bounds(specs[k])
                position = float(pos.get(k, 0.0))
                possible = (position, float(planned.get(k, position)),
                            float(self.last_target.get(k, position)))
                room = lo + min(possible) if side == "BUY" else hi - max(possible)
                budget = max(0, int(math.floor(room * self.quote_fraction + 1e-8)))
                budget = min(budget, sum(int(o["quantity"]) for o, _, _ in group))

                if self.allocation == "greedy":
                    for o, p, ev in sorted(group, key=lambda x: -x[2]):
                        q = int(o["quantity"])
                        if q <= budget:
                            out[o["order_id"]] = p
                            budget -= q
                else:
                    dp = [(0.0, 0)] * (budget + 1)
                    for i, (o, p, ev) in enumerate(group):
                        q = int(o["quantity"])
                        for b in range(budget, q - 1, -1):
                            val = dp[b - q][0] + ev
                            if val > dp[b][0]:
                                dp[b] = (val, dp[b - q][1] | (1 << i))
                    mask = dp[budget][1]
                    for i, (o, p, ev) in enumerate(group):
                        if mask & (1 << i):
                            out[o["order_id"]] = p
            return out
        except Exception:
            self.errors += 1
            return {o["order_id"]: None for o in orders}

    def _target(self, market, pos):
        """Piecewise-linear portfolio optimizer with exact integer neutral legs."""
        specs, px = market["products"], market["prices"]
        closing = bool(market.get("closing"))
        caps = {}
        for k in KEYS:
            hi, lo = bounds(specs[k], closing)
            caps[k] = (int(math.floor(hi * self.arb_fraction)),
                       int(math.floor(lo * self.arb_fraction)))
        ah, al = caps["A"][0] // 2, caps["A"][1] // 2
        bh, bl = caps["B"][0] // 2, caps["B"][1] // 2
        ch, cl = caps["C"]
        dh, dl = caps["D"]
        eh, el = caps["E"]
        fees = {k: float(specs[k].get("fee_per_unit", 0.0)) +
                   float(specs[k].get("fee_rate", 0.0)) * px[k] * float(specs[k].get("multiplier", 1.0))
                for k in KEYS}
        h = 1.0 if closing else self.hysteresis
        fee = {k: h * fees[k] for k in KEYS}
        g = {"C": px["C"] - 2 * px["A"], "D": px["D"] - 2 * px["B"],
             "E": px["E"] - 2 * px["A"] - 2 * px["B"]}
        if not self.arb_on:
            return {k: 0.0 for k in KEYS}
        outer = {-el, eh, 0, int(pos.get("E", 0.0))}
        for product, base, low, high, rlo, rhi in (
                ("C", "A", -cl, ch, -ah, al),
                ("D", "B", -dl, dh, -bh, bl)):
            for z in (low, high, pos.get(product, 0.0)):
                for t in (rlo, rhi, -pos.get(base, 0.0) / 2):
                    outer.update((math.floor(t - z), math.ceil(t - z)))
        best_value, best = -float("inf"), None
        for e in sorted(outer):
            if not -el <= e <= eh:
                continue
            pieces, value = {}, -g["E"] * e - fee["E"] * abs(e - pos.get("E", 0.0))
            for product, base, low, high, rlo, rhi in (
                    ("C", "A", -cl, ch, -ah, al),
                    ("D", "B", -dl, dh, -bh, bl)):
                lower, upper = max(low, rlo - e), min(high, rhi - e)
                if lower > upper:
                    break
                current, leg = pos.get(product, 0.0), pos.get(base, 0.0)
                kink = -leg / 2 - e
                choices = {lower, upper, max(lower, min(upper, int(current))),
                           max(lower, min(upper, math.floor(kink))),
                           max(lower, min(upper, math.ceil(kink)))}
                bv, bx = -float("inf"), 0
                for x in sorted(choices):
                    v = -g[product] * x - fee[product] * abs(x - current) - fee[base] * abs(-2 * (x + e) - leg)
                    if v > bv:
                        bv, bx = v, x
                pieces[product] = bx
                value += bv
            if len(pieces) == 2 and value > best_value + 1e-9:
                c, d = pieces["C"], pieces["D"]
                best = {"A": -2 * (c + e), "B": -2 * (d + e), "C": c, "D": d, "E": e}
                best_value = value
        return best or {k: 0.0 for k in KEYS}

    def hedge(self, market, portfolio):
        try:
            if not self.hedge_on:
                return []
            specs = market["products"]
            if not all(k in specs and k in market["prices"] and
                       specs[k].get("tradable_against_exchange", True) for k in KEYS):
                return self._guard(market, portfolio)
            pos = portfolio.get("positions", {})
            target = self._target(market, pos)

            closing = bool(market.get("closing"))
            iv = self.interval or 1
            # Closing ramp: deadband shrinks to 0 over the last 3 intervals
            if closing or iv >= self.N - 2:
                deadband = 0.0
            else:
                deadband = self.delta_deadband

            # Calculate net factor exposure
            xa = float(pos.get("A", 0.0)) + 2 * float(pos.get("C", 0.0)) + 2 * float(pos.get("E", 0.0))
            xb = float(pos.get("B", 0.0)) + 2 * float(pos.get("D", 0.0)) + 2 * float(pos.get("E", 0.0))

            trades = []
            for k in KEYS:
                lot = float(specs[k].get("lot_size", 1) or 1)
                delta = float(target[k]) - float(pos.get(k, 0.0))

                # Delta deadband filter for base legs A and B
                if deadband > 0:
                    if k == "A" and abs(xa) <= deadband and abs(delta) <= deadband:
                        # Only trade if arb legs C or E moved
                        if target.get("C", 0.0) == pos.get("C", 0.0) and target.get("E", 0.0) == pos.get("E", 0.0):
                            continue
                    elif k == "B" and abs(xb) <= deadband and abs(delta) <= deadband:
                        if target.get("D", 0.0) == pos.get("D", 0.0) and target.get("E", 0.0) == pos.get("E", 0.0):
                            continue

                qty = math.floor(abs(delta) / lot + 1e-9) * lot
                if qty > 0:
                    trades.append((k, "BUY" if delta > 0 else "SELL", float(qty)))

            self.last_target = dict(target)
            trades.sort(key=lambda t: abs(target[t[0]]) - abs(pos.get(t[0], 0.0)))
            return trades
        except Exception:
            self.errors += 1
            return self._guard(market, portfolio)

    def _guard(self, market, portfolio):
        out = []
        try:
            for k, pos in portfolio.get("positions", {}).items():
                spec = market.get("products", {}).get(k, {})
                if not spec.get("tradable_against_exchange", True):
                    continue
                hi, lo = bounds(spec, bool(market.get("closing")))
                lot = float(spec.get("lot_size", 1) or 1)
                excess = max(pos - hi, -lo - pos, 0.0)
                qty = math.ceil(excess / lot - 1e-9) * lot
                if qty > 0:
                    out.append((k, "SELL" if pos > hi else "BUY", float(qty)))
        except Exception:
            self.errors += 1
        return out

