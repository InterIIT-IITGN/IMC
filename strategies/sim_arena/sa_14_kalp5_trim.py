"""PERSONA: kalp5-trim - kalp4 plus netted exchange trades and trim-to-cap; aggressive, light prior.

kalp_v5-like: exchange legs are netted per product before sending (fewer fees), an over-limit
position is trimmed exactly to its cap, and a light prior plus a win bonus quote aggressively.
Self-contained placeholder rival for the sim arena: stdlib + rfq.sdk only, every method guarded.
"""
import random
from bisect import bisect_right

from rfq.sdk import round_lot, round_quote

# Prior quantiles of the winning markup threshold (price units); live observations take over.
PRIOR = (0.033, 0.04, 0.048, 0.056, 0.065, 0.075, 0.087, 0.101, 0.12, 0.149)


class Dealer:
    def __init__(self, formula=None, seed=14, prior_scale=0.9, prior_weight=6.0,
                 win_bonus=0.08, min_profit=0.0, skew=0.05, max_markup=0.4,
                 arb=True, arb_entry=0.07, arb_full=0.15, cheap_leg=True,
                 hedge_credit=True, credit_share=0.5, guard=True, net_trades=True,
                 trim_to_cap=True):
        self.formula = {"B": ("A", 2.0)} if formula is None else dict(formula)
        self.rng = random.Random(seed)
        self.prior = [x * prior_scale for x in PRIOR]
        self.prior_weight = prior_weight
        self.win_bonus, self.min_profit, self.skew = win_bonus, min_profit, skew
        self.max_markup = max_markup
        self.arb, self.arb_entry, self.arb_full = arb, arb_entry, arb_full
        self.cheap_leg, self.hedge_credit, self.credit_share = cheap_leg, hedge_credit, credit_share
        self.guard, self.net_trades, self.trim_to_cap = guard, net_trades, trim_to_cap
        self.obs, self.surv, self.sent = {}, {}, {}   # observed markups, P(win) cache, quotes sent
    def fee(self, market, p):
        s = market["products"][p]
        return s.get("fee_per_unit", 0.0) + market["prices"][p] * s.get("fee_rate", 0.0)
    def pair(self, market, p):
        f = self.formula.get(p)
        return f if f and f[0] in market["prices"] and p in market["prices"] else None
    def grid(self, tick):
        step = max(tick, self.max_markup / 40.0)
        return [i * step for i in range(-4, int(self.max_markup / step) + 1)]
    def survival(self, p, grid):
        """P(threshold > m) from prior + observations (empirical)."""
        if p in self.surv:
            return self.surv[p]
        ob = sorted(self.obs.get(p, ()))
        pri, n = self.prior, len(ob)
        pw, tot = self.prior_weight / len(pri), self.prior_weight + n
        s = [(pw * (len(pri) - bisect_right(pri, m)) + (n - bisect_right(ob, m))) / tot for m in grid]
        self.surv[p] = s
        return s
    def add_obs(self, p, w):
        d = self.obs.setdefault(p, [])
        d.append(w)
        del d[:-300]
        self.surv.pop(p, None)
    def quote(self, orders, market, portfolio):
        try:
            return self._quote(orders, market, portfolio)
        except Exception:
            return {}
    def _edge(self, o, market, portfolio):
        """Expected gain per unit from hedging a fill (before the markup); None means decline."""
        p, side, qty = o["product_id"], o["side"], o["quantity"]
        prices, prods = market["prices"], market["products"]
        spec = prods[p]
        pos = portfolio["positions"].get(p, 0.0)
        own = self.fee(market, p) if spec.get("tradable_against_exchange", True) else 1e9
        sgn = 1.0 if side == "BUY" else -1.0       # +1: we sell to the customer
        lim_l, lim_s = spec.get("max_long") or 0.0, spec.get("max_short") or 0.0
        cap = lim_l if pos < 0 else lim_s          # room on the side the position is on
        edge = -own
        pr = self.pair(market, p)
        if pr:                                      # formula product: worth k * base, not its own price
            b, k = pr
            gap = prices[p] - k * prices[b]
            comp = k * self.fee(market, b) if prods[b].get("tradable_against_exchange", True) else 1e9
            edge = max(edge, sgn * gap - comp)
        else:                                       # base: part of the cheaper-leg saving goes to the customer
            for q, (bb, k) in self.formula.items():
                if bb == p and q in prices and prods[q].get("tradable_against_exchange", True):
                    save = own - (self.fee(market, q) + sgn * (prices[q] - k * prices[p])) / k
                    edge += self.credit_share * max(save, 0.0)
        edge += sgn * self.skew * (pos / cap if cap else 0.0)
        after = pos - sgn * qty                     # never add to a position already past its limit
        if (sgn < 0 and after > lim_l) or (sgn > 0 and after < -lim_s):
            return None
        return edge
    def _quote(self, orders, market, portfolio):
        prices, prods = market["prices"], market["products"]
        quotes = {}
        for o in orders:
            oid, p, side = o["order_id"], o["product_id"], o["side"]
            tick = prods[p]["tick_size"]
            edge = self._edge(o, market, portfolio)
            quotes[oid] = None
            if edge is None:
                continue
            grid = self.grid(tick)
            best_m, best_v = None, 0.0
            for m, s in zip(grid, self.survival(p, grid)):
                v = (m + edge + self.win_bonus) * s
                if m + edge >= self.min_profit and v > best_v:
                    best_m, best_v = m, v
            if best_m is None:
                continue
            ref = prices[p]
            price = ref + best_m if side == "BUY" else ref - best_m
            if price <= 0:
                continue
            quotes[oid] = q = round_quote(price, tick, side)
            self.sent[oid] = (p, side, ref, q)
        if len(self.sent) > 800:
            self.sent = dict(list(self.sent.items())[-400:])
        return quotes
    def on_customer_result(self, result):
        try:
            rec = self.sent.get(result["order_id"])
            if rec is None:
                return
            p, side, ref, mine = rec
            sgn = 1.0 if side == "BUY" else -1.0
            if result["status"] == "filled" and result.get("price") is not None:
                if result.get("traded"):
                    self.add_obs(p, sgn * (mine - ref) + 0.005)   # threshold was at least our markup
                else:
                    self.add_obs(p, sgn * (result["price"] - ref))
            elif mine is not None:
                self.add_obs(p, sgn * (mine - ref) - 0.005)       # nobody won at our markup
        except Exception:
            pass
    def hedge(self, market, portfolio):
        try:
            return self._hedge(market, portfolio)
        except Exception:
            return []
    def _hedge(self, market, portfolio):
        prods, prices = market["products"], market["prices"]
        pos = {p: float(portfolio["positions"].get(p, 0.0)) for p in prods}
        start = dict(pos)
        legs = []
        def tradable(p):
            return prods[p].get("tradable_against_exchange", True)
        def add(p, d):
            s = prods[p]
            hi, lo = s.get("max_long"), s.get("max_short")
            if d > 0 and hi is not None:
                d = min(d, max(hi - pos[p], 0.0))
            if d < 0 and lo is not None:
                d = max(d, min(-lo - pos[p], 0.0))
            q = round_lot(abs(d), s["lot_size"])
            if q <= 0 or not tradable(p):
                return 0.0
            q = q if d > 0 else -q
            pos[p] += q
            legs.append((p, q))
            return q
        for p, (b, k) in self.formula.items():
            if p not in prices or b not in prices or not (tradable(p) and tradable(b)):
                continue
            gap = prices[p] - k * prices[b]
            entry = max(self.arb_entry, 1.5 * (self.fee(market, p) + k * self.fee(market, b)))
            if abs(gap) > entry:
                s = prods[p]
                lim = (s.get("max_short") if gap > 0 else s.get("max_long")) or 0
                strength = min(1.0, (abs(gap) - entry) / max(self.arb_full - entry, 1e-9))
                target = -(1 if gap > 0 else -1) * round(lim * strength)
                if (gap > 0 and pos[p] > target) or (gap < 0 and pos[p] < target):
                    add(p, target - pos[p])
        trig, to = (1.0, 1.0) if self.trim_to_cap else (0.85, 0.7)
        for p, s in prods.items():
            hi, lo = s.get("max_long"), s.get("max_short")
            if hi and pos[p] > hi * trig:
                add(p, hi * to - pos[p])
            elif lo and pos[p] < -lo * trig:
                add(p, -lo * to - pos[p])
        expo = {}
        for p, q in pos.items():
            if q:
                b, k = self.formula[p] if self.pair(market, p) else (p, 1.0)
                expo[b] = expo.get(b, 0.0) + k * q
        for b, e in expo.items():
            if abs(e) < 1.0:
                continue
            for p, (bb, k) in self.formula.items():
                if bb != b or p not in prices or not tradable(p) or not tradable(b):
                    continue
                gap = prices[p] - k * prices[b]
                cost_p = (self.fee(market, p) - (gap if e > 0 else -gap)) / k   # sell p when long
                if cost_p < self.fee(market, b):
                    e += k * add(p, -e / k)
            if tradable(b) and abs(e) >= prods[b]["lot_size"]:
                add(b, -e)
        net = {}
        for p, q in legs:
            net[p] = net.get(p, 0.0) + q
        legs = [(p, q) for p, q in net.items() if q]
        out = [(p, "BUY" if q > 0 else "SELL", float(abs(q))) for p, q in legs]
        out.sort(key=lambda t: 0 if start[t[0]] and (start[t[0]] > 0) == (t[1] == "SELL") else 1)
        return out