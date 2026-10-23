"""PERSONA: Cointegration AS - Raj v4 style: shifts its reservation price on the B-2A basis gap, volatility-scaled Avellaneda-Stoikov inventory skew, directional toxic-flow penalty.

Reservation price: fair is shifted toward where the basis gap (B - 2A) is expected to close
(A up / B down when B is rich) before the move happens. Inventory skew is scaled by realised
EWMA volatility (Avellaneda-Stoikov style). Post-fill drift is tracked per product and a
toxic product gets a wider quote. Hedges go through the cheapest leg.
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
    D = dict(_Core.D, edge=0.07, min_edge=0.025, up=0.0035, dn=0.006, band=1.0, skew_k=0.1, headroom=0.92, tox_add=0.02, tox_thr=0.015, g=0.2)

    def __init__(self, seed=24, rules=None, **kw):
        super().__init__(seed, rules, **kw)

    def _shift(self, pid, market, pos):
        pr = market["prices"]
        s = 0.0
        for f, r in self.rules.items():
            if len(r) != 1:
                continue
            (b, c), = r.items()
            gap = pr[f] - c * pr[b]
            if pid == f:
                s -= 0.5 * self.p["g"] * gap
            elif pid == b:
                s += 0.5 * self.p["g"] * gap / c
        return max(min(s, 0.15), -0.15)

    def _skew(self, pid, market, pos):
        pr = market["products"][pid]
        p0 = pos.get(pid, 0.0)
        lim = pr["max_long"] if p0 >= 0 else pr["max_short"]
        return self.p["skew_k"] * self._vabs(pid, market["prices"][pid]) * p0 / max(lim, 1.0) * 3.0

    def _plan(self, market, portfolio, pos):
        return self._cheap_plan(market, pos)
