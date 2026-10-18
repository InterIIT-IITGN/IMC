"""Parametric rival dealers for large simulated fields (cheap enough for 1000 products x 20 dealers).

ProDealer: a competent but simple team bot.
  fair      published-formula value (if use_formula) else the exchange price
  edge      fee + edge_vol * per-update vol (EWMA) + inventory skew
  hedge     reduces each product's position by hedge_frac per update once |pos| > hedge_min
            (formula-aware netting when use_formula: exposure hedged in the base products)
Variety across a field comes from random parameters (see field_from_spec in sim/runner.py).
"""
import math
import re

from rfq.sdk import round_lot, round_quote


def _parse(text):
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


class Dealer:
    def __init__(self, settlement_rules=None, edge_vol=0.5, min_edge_ticks=1, skew=0.5,
                 hedge_frac=1.0, hedge_min=1.0, use_formula=True, decline_prob=0.0, seed=0):
        self.rules = {k: _parse(v) for k, v in (settlement_rules or {}).items()}
        self.edge_vol, self.min_edge_ticks, self.skew = edge_vol, min_edge_ticks, skew
        self.hedge_frac, self.hedge_min, self.use_formula = hedge_frac, hedge_min, use_formula
        self.decline_prob = decline_prob
        self.var = {}
        self.last = {}
        self.weights = None
        import random
        self.rng = random.Random(seed)
        self.declined = {}

    def _setup(self, products):
        if self.weights is not None:
            return
        W = {}

        def exp(p, d=0):
            if p in W:
                return W[p]
            r = self.rules.get(p) if self.use_formula else None
            if r is None or d > 20:
                W[p] = ({p: 1.0}, 0.0)
                return W[p]
            w, c = {}, r.get("", 0.0)
            for name, coef in r.items():
                if name:
                    sw, sc = exp(name, d + 1)
                    c += coef * sc
                    for b, x in sw.items():
                        w[b] = w.get(b, 0.0) + coef * x
            W[p] = (w, c)
            return W[p]
        for p in products:
            exp(p)
        self.weights = W

    def _vol(self, p, prices):
        x = prices[p]
        if p in self.last:
            d = x - self.last[p]
            self.var[p] = 0.95 * self.var.get(p, d * d) + 0.05 * d * d
        self.last[p] = x
        return math.sqrt(self.var.get(p, (0.003 * x) ** 2))

    def fair(self, p, prices):
        w, c = self.weights[p]
        try:
            return c + sum(k * prices[b] for b, k in w.items())
        except KeyError:
            return prices[p]

    def quote(self, orders, market, portfolio):
        try:
            prices = market["prices"]
            specs = market["products"]
            self._setup(specs)
            pos = portfolio.get("positions", {})
            out = {}
            for o in orders:
                oid, p, side = o["order_id"], o["product_id"], o["side"]
                if oid not in self.declined:
                    self.declined[oid] = self.rng.random() < self.decline_prob
                if self.declined[oid]:
                    out[oid] = None
                    continue
                s = specs[p]
                vol = self._vol(p, prices)
                fee = (s.get("fee_per_unit", 0.0) + prices[p] * s.get("multiplier", 1.0) * s.get("fee_rate", 0.0)) / s.get("multiplier", 1.0)
                lim = max(s.get("max_long") or 1.0, 1.0)
                f = self.fair(p, prices)
                edge = max(fee + self.edge_vol * vol, self.min_edge_ticks * s["tick_size"])
                inv = pos.get(p, 0.0) / lim
                if side == "BUY":    # we sell
                    px = f + edge - self.skew * vol * inv
                else:
                    px = f - edge - self.skew * vol * inv
                out[oid] = round_quote(max(px, s["tick_size"]), s["tick_size"], side)
            if len(self.declined) > 5000:
                self.declined = {}
            return out
        except Exception:
            return {}

    def hedge(self, market, portfolio):
        try:
            specs = market["products"]
            self._setup(specs)
            pos = {p: q for p, q in portfolio.get("positions", {}).items() if q}
            if not pos:
                return []
            target = {}
            if self.use_formula:
                expo = {}
                for p, q in pos.items():
                    w, _ = self.weights.get(p, ({p: 1.0}, 0.0))
                    for b, k in w.items():
                        expo[b] = expo.get(b, 0.0) + k * q
                # hold formula products, hedge their exposure in the bases
                for p, q in pos.items():
                    if self.weights.get(p, ({p: 1.0},))[0] != {p: 1.0}:
                        target[p] = q
                for b, e in expo.items():
                    target[b] = pos.get(b, 0.0) - e
            else:
                target = {p: 0.0 for p in pos}
            trades = []
            for p, q0 in pos.items():
                s = specs.get(p) or {}
                hi, sh = s.get("max_long"), s.get("max_short")
                if hi is not None and q0 > hi:
                    target[p] = min(target.get(p, q0), hi)
                if sh is not None and q0 < -sh:
                    target[p] = max(target.get(p, q0), -sh)
            for p, tgt in target.items():
                s = specs.get(p)
                if s is None or not s.get("tradable_against_exchange", True):
                    continue
                cur = pos.get(p, 0.0)
                d = tgt - cur
                if abs(d) < self.hedge_min:
                    continue
                q = round_lot(abs(d) * self.hedge_frac, s["lot_size"])
                hi = s.get("max_long")
                lo = -s["max_short"] if s.get("max_short") is not None else None
                # stay within limits (a trade that reduces a breach is always fine)
                if d > 0 and hi is not None and cur + q > hi:
                    q = round_lot(max(hi - cur, 0.0), s["lot_size"]) if cur < hi else q
                if d < 0 and lo is not None and cur - q < lo:
                    q = round_lot(max(cur - lo, 0.0), s["lot_size"]) if cur > lo else q
                if q > 0:
                    trades.append((p, "BUY" if d > 0 else "SELL", float(q)))
            return trades
        except Exception:
            return []
