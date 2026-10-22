"""PERSONA: Markup Maximiser - Raj v1 style: learns P(win | markup) from every RFQ result and quotes the markup maximising expected profit, using B-vs-2A fair value.

Keeps a window of observed 'winning thresholds' T per product (best rival markup, or the
customer limit). P(win | m) is the share of thresholds >= m (blended with a demo prior); the
quote markup maximises (m + formula_edge - hedge_cost) * P(win|m). Quotes are placed around
the exchange price, and the formula gap (B rich/cheap vs 2*A) is treated as extra edge.
"""
import random
from rfq.sdk import round_lot, round_quote

DEFAULT_RULES = {"B": {"A": 2.0}}  # formula product -> {base product: coefficient}; B settles at 2*A

class _Core:
    D = dict(edge=0.08, min_edge=0.03, max_edge=0.25, up=0.004, dn=0.006, bonus=0.0,
             skew=0.05, headroom=1.0, band=0.0, fw=0.5, maxq=1e9, jit=0.004,
             tox_add=0.0, tox_thr=0.03)
    def __init__(self, seed=1, rules=None, **kw):
        self.p = dict(self.D)
        self.p.update(kw)
        self.rng = random.Random(seed)
        self.rules = dict(DEFAULT_RULES if rules is None else rules)
        self.edge, self.myq, self.px, self.vol = {}, {}, {}, {}
        self.tox, self.fills, self.jit = {}, [], {}
        self.ready = False
    # ---- setup / state ------------------------------------------------
    def _setup(self, market):
        prods = market["products"]
        self.rules = {f: r for f, r in self.rules.items()
                      if f in prods and all(b in prods and b not in self.rules for b in r)}
        self.ready = True
    def _scale(self, pid, market):
        ip = market["products"][pid].get("initial_price") or market["prices"].get(pid) or 100.0
        return max(ip, 1e-9) / 100.0
    def _form(self, pid, prices):
        r = self.rules.get(pid)
        return sum(c * prices[b] for b, c in r.items()) if r else prices[pid]
    def _fair(self, pid, prices):
        px = prices[pid]
        return px + self.p["fw"] * (self._form(pid, prices) - px)
    def _vabs(self, pid, px):
        return self.vol.get(pid, 0.003) * px
    def _expo(self, pos):
        e = {}
        for pid, v in pos.items():
            if pid not in self.rules:
                e[pid] = e.get(pid, 0.0) + v
        for f, r in self.rules.items():
            for b, c in r.items():
                e[b] = e.get(b, 0.0) + c * pos.get(f, 0.0)
        return e
    def on_market(self, market, portfolio=None, exchange=None):
        try:
            if not self.ready:
                self._setup(market)
            pr = market["prices"]
            for k, v in pr.items():
                o = self.px.get(k)
                if o:
                    r = abs(v - o) / o
                    self.vol[k] = 0.85 * self.vol.get(k, r) + 0.15 * r
            for pid, sgn, ref in self.fills:
                if pid in pr and ref:
                    d = -sgn * (pr[pid] - ref) / ref * 100.0
                    self.tox[pid] = 0.9 * self.tox.get(pid, 0.0) + 0.1 * d
            self.fills = []
            self.px = dict(pr)
            self.jit = {}
            if len(self.myq) > 400:
                self.myq = {}
        except Exception:
            pass
    def on_fill(self, fill, portfolio=None, exchange=None):
        try:
            if fill.get("source") == "customer":
                pid = fill["product_id"]
                self.fills.append((pid, 1 if fill["side"] == "BUY" else -1, self.px.get(pid)))
        except Exception:
            pass
    def on_customer_result(self, result):
        try:
            m = self.myq.pop(result.get("order_id"), None)
            if m is not None:
                self._learn(m, result)
        except Exception:
            pass
    def _learn(self, m, r):
        pid = m[0]
        e = self.edge.get(pid, self.p["edge"])
        if r.get("traded"):
            e += self.p["up"]
        elif r.get("status") == "filled":
            e -= self.p["dn"]
        self.edge[pid] = min(max(e, self.p["min_edge"]), self.p["max_edge"])
    # ---- quoting ------------------------------------------------------
    def _edge(self, pid, o, fair, market, pos):
        e = self.edge.get(pid, self.p["edge"]) - self.p["bonus"]
        return max(self.p["min_edge"], e) * self._scale(pid, market)
    def _shift(self, pid, market, pos):  # additive reservation-price shift (alpha)
        return 0.0
    def _skew(self, pid, market, pos):  # price units, positive when long
        pr = market["products"][pid]
        p0 = pos.get(pid, 0.0)
        lim = pr["max_long"] if p0 >= 0 else pr["max_short"]
        return self.p["skew"] * self._scale(pid, market) * p0 / max(lim, 1.0)
    def _one(self, o, market, pos, com):
        pid, side, q = o["product_id"], o["side"], o["quantity"]
        pr = market["products"][pid]
        p0 = pos.get(pid, 0.0)
        c = com.setdefault(pid, [0.0, 0.0])
        h = self.p["headroom"]
        if q > self.p["maxq"]:
            return None
        if side == "BUY":  # customer buys, we go short
            if p0 - c[1] - q < -pr["max_short"] * h:
                return None
        elif p0 + c[0] + q > pr["max_long"] * h:
            return None
        fair = self._fair(pid, market["prices"]) + self._shift(pid, market, pos)
        e = self._edge(pid, o, fair, market, pos)
        oid = o["order_id"]
        if oid not in self.jit:
            self.jit[oid] = self.rng.uniform(-1, 1) * self.p["jit"] * self._scale(pid, market)
        e += self.jit[oid]
        if self.p["tox_add"] and self.tox.get(pid, 0.0) > self.p["tox_thr"]:
            e += self.p["tox_add"] * self._scale(pid, market)
        sk = self._skew(pid, market, pos)
        price = (fair + e - sk) if side == "BUY" else (fair - e - sk)
        if price <= 0:
            return None
        if side == "BUY":
            c[1] += q
        else:
            c[0] += q
        self.myq[oid] = (pid, side, price, fair, e, q)
        return round_quote(price, pr["tick_size"], side)
    def quote(self, orders, market, portfolio):
        out = {}
        try:
            if not self.ready:
                self._setup(market)
            pos, com = portfolio["positions"], {}
            for o in orders:
                try:
                    out[o["order_id"]] = self._one(o, market, pos, com)
                except Exception:
                    out[o["order_id"]] = None
        except Exception:
            pass
        return out
    # ---- hedging ------------------------------------------------------
    def hedge(self, market, portfolio):
        try:
            if not self.ready:
                self._setup(market)
            return self._plan(market, portfolio, dict(portfolio["positions"]))
        except Exception:
            return []
    def _plan(self, market, portfolio, pos):
        return self._flat(market, pos)
    def _flat(self, market, pos, band=None, frac=1.0):
        band = 0.0 if market.get("closing") else (self.p["band"] if band is None else band)
        out = []
        for b, e in self._expo(pos).items():
            pr = market["products"].get(b)
            if pr is None or not pr.get("tradable_against_exchange", True) or abs(e) <= band:
                continue
            q = round_lot(abs(e) * frac, pr["lot_size"])
            cur = pos.get(b, 0.0)
            room = (cur + pr["max_short"]) if e > 0 else (pr["max_long"] - cur)
            if room < q:
                q = round_lot(max(room, 0.0), pr["lot_size"])
            if q > 0:
                out.append((b, "SELL" if e > 0 else "BUY", q))
        return out
    def _cheap_plan(self, market, pos, band=None):
        """Route base exposure through a single-base formula product when its mispricing makes that cheaper."""
        out, pos2 = [], dict(pos)
        prices, prods = market["prices"], market["products"]
        if market.get("closing"):
            band = 0.0
        e_all = self._expo(pos)
        for f, r in self.rules.items():
            if len(r) != 1:
                continue
            (b, c), = r.items()
            if c <= 0 or not prods[f].get("tradable_against_exchange", True):
                continue
            e = e_all.get(b, 0.0)
            if abs(e) <= (self.p["band"] if band is None else band):
                continue
            gap = prices[f] - c * prices[b]
            fee_f = prods[f].get("fee_per_unit", 0.0)
            cost = ((c * prices[b] - prices[f]) if e > 0 else gap) / c + fee_f / c
            if cost >= prods[b].get("fee_per_unit", 0.0):
                continue
            q = round_lot(abs(e) / c, prods[f]["lot_size"])
            cur = pos.get(f, 0.0)
            room = (cur + prods[f]["max_short"]) if e > 0 else (prods[f]["max_long"] - cur)
            q = round_lot(max(min(q, room), 0.0), prods[f]["lot_size"])
            if q > 0:
                out.append((f, "SELL" if e > 0 else "BUY", q))
                pos2[f] = cur + (-q if e > 0 else q)
        return out + self._flat(market, pos2, band)

class Dealer(_Core):
    D = dict(_Core.D, fw=0.0, edge=0.08, hedge_cost=0.03, prior_w=8.0, win=70, band=1.0, skew=0.05, headroom=0.95)

    def __init__(self, seed=21, rules=None, **kw):
        super().__init__(seed, rules, **kw)

    PRIOR = (0.033, 0.04, 0.048, 0.056, 0.065, 0.075, 0.087, 0.101, 0.12, 0.149)
    GRID = tuple(0.02 + 0.01 * i for i in range(17))

    def _learn(self, m, r):
        pid, side, price, fair, e, q = m
        if r.get("traded"):
            t = e / getattr(self, "_sc", {}).get(pid, 1.0) + 0.02  # censored: threshold at least our markup
        elif r.get("status") == "filled" and r.get("price") is not None:
            t = ((r["price"] - fair) if side == "BUY" else (fair - r["price"])) / getattr(self, "_sc", {}).get(pid, 1.0)
        else:
            t = e / getattr(self, "_sc", {}).get(pid, 1.0) - 0.015  # nobody acceptable: threshold below our markup
        buf = self.edge.setdefault(pid, [])
        buf.append(t)
        if len(buf) > self.p["win"]:
            del buf[0]

    def _edge(self, pid, o, fair, market, pos):
        sc = self._scale(pid, market)
        self.__dict__.setdefault("_sc", {})[pid] = sc
        obs = self.edge.get(pid, [])
        w = self.p["prior_w"] / len(self.PRIOR)
        px = market["prices"][pid]
        gap = (px - self._form(pid, market["prices"])) if o["side"] == "BUY" else (self._form(pid, market["prices"]) - px)
        gap /= sc
        best, bv = 0.08, -1e9
        n = len(obs) + self.p["prior_w"]
        for m in self.GRID:
            win = sum(w for t in self.PRIOR if t >= m) + sum(1 for t in obs if t >= m)
            v = (m + max(min(gap, 0.1), -0.1) - self.p["hedge_cost"]) * win / n
            if v > bv:
                bv, best = v, m
        return best * sc
