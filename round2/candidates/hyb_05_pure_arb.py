"""hyb_05_pure_arb: the Round 1 champion style: no customer quotes, only the exchange gap arb.

Exchange trading: YES (that is the whole bot).
Trades C-2A, D-2B and E-(C+D) and holds to settlement, flipping only when a gap crosses the opposite
threshold, at the largest size the end-of-session limits allow (sizes are re-solved on every direction
change to maximise the locked gap, so A and B legs can use up to +-50). A baseline for the field: this is
what 19 of 23 teams earned their Round 1 PnL from. Optional quote_edge > 0 also quotes every RFQ at
fair +- quote_edge x vol; the default is no quotes at all.
"""

import math

from rfq.sdk import round_quote

VOL = {"A": 1.0, "B": 0.62, "C": 2.0, "D": 1.24, "E": 2.33}


class _ArbMixin:
    """Exchange gap arbitrage held to settlement (the Round 1 winning trade, on three gaps).

    gap C = C - 2A, gap D = D - 2B, gap E = E - C - D. At settlement each gap is exactly 0, so a position
    opened at |gap| > arb_thr locks in about |gap| per unit, less fees. dir -1 = gap rich (short the formula
    product, long its legs), +1 = cheap. Flip only when the gap crosses the other threshold, at full size.
    Sizes come from the end-of-session limits (x arb_frac) so no leg can breach: the C gap uses C and A,
    the D gap D and B, the E gap E with C and D; sizes are re-solved on every direction change.
    The arb inventory is tracked separately (arb_pos); the quoting layer sees only the rest of each
    position, with its limits shifted by the arb position.
    """
    def _arb_init(self, frac, thr):
        self.arb_frac, self.arb_thr = frac, thr
        self.arb_dir = {"C": 0, "D": 0, "E": 0}
        self.arb_size = {"C": 0, "D": 0, "E": 0}
        self.arb_pos = {k: 0.0 for k in "ABCDE"}
        self._arb_resize = True
        self._arb_iv = 1
        self.arb_units = 0.0

    @staticmethod
    def _gaps(px):
        return {"C": px["C"] - 2 * px["A"], "D": px["D"] - 2 * px["B"], "E": px["E"] - px["C"] - px["D"]}

    @staticmethod
    def _lims(prod, end):
        big = 1e9
        el, es = prod.get("max_long"), prod.get("max_short")
        il, is_ = prod.get("interval_max_long", el), prod.get("interval_max_short", es)
        el = big if el is None else el
        es = big if es is None else es
        il = el if il is None else il
        is_ = es if is_ is None else is_
        return (el, es) if end else (il, is_)

    def _arb_caps(self, products):
        caps = {}
        for k in "ABCDE":
            p = products.get(k, {})
            vals = [x for x in (p.get("max_long"), p.get("max_short")) if x is not None]
            caps[k] = (min(vals) if vals else 50.0) * self.arb_frac
        return caps

    def _arb_sizes(self, dirs, gaps, caps):
        """Integer sizes (c, d, e) maximising the locked gap, every leg inside its (scaled) end limit."""
        dc, dd, de = dirs["C"], dirs["D"], dirs["E"]
        fee = {"C": 0.04, "D": 0.04, "E": 0.07}
        gain = {k: max(abs(gaps[k]) - fee[k], 1e-6) for k in "CDE"}
        best, best_v = (0, 0, 0), -1.0
        for e in range(0, int(caps["E"]) + 1 if de else 1):
            c = d = 0
            if dc:
                cm = caps["C"] + e if dc == de else caps["C"] - e
                c = max(0, int(min(caps["A"] / 2.0, cm)))
            if dd:
                dm = caps["D"] + e if dd == de else caps["D"] - e
                d = max(0, int(min(caps["B"] / 2.0, dm)))
            v = gain["C"] * c + gain["D"] * d + gain["E"] * e
            if v > best_v:
                best, best_v = (c, d, e), v
        return best

    def _arb_trades(self, market, pos, closing):
        """Trades that move the arb inventory to its target. Never takes a position past the limit that binds."""
        px = market["prices"]
        if not all(k in px for k in "ABCDE"):
            return []
        products = market["products"]
        g = self._gaps(px)
        for k in "CDE":
            if g[k] > self.arb_thr and self.arb_dir[k] != -1:
                self.arb_dir[k], self._arb_resize = -1, True
            elif g[k] < -self.arb_thr and self.arb_dir[k] != 1:
                self.arb_dir[k], self._arb_resize = 1, True
        if self._arb_resize:
            c, d, e = self._arb_sizes(self.arb_dir, g, self._arb_caps(products))
            self.arb_size = {"C": c, "D": d, "E": e}
            self._arb_resize = False
        c = self.arb_dir["C"] * self.arb_size["C"]
        d = self.arb_dir["D"] * self.arb_size["D"]
        e = self.arb_dir["E"] * self.arb_size["E"]
        target = {"A": -2 * c, "B": -2 * d, "C": c - e, "D": d - e, "E": e}
        end = bool(closing) or self._arb_iv >= getattr(self, "N", 20)
        want = []
        for k in "ABCDE":
            q = target[k] - self.arb_pos[k]
            if abs(q) >= 1:
                want.append((abs(pos.get(k, 0.0) + q) - abs(pos.get(k, 0.0)), k, q))
        want.sort()                                   # reducing trades first
        out = []
        for _, k, q in want:
            prod = products.get(k)
            if not prod or not prod.get("tradable_against_exchange", True):
                continue
            hi, lo = self._lims(prod, end)
            p0 = pos.get(k, 0.0)
            new = p0 + q
            if new > hi:
                q = max(0.0, hi - p0) if p0 <= hi else (q if q < 0 else 0.0)
            elif new < -lo:
                q = min(0.0, -lo - p0) if p0 >= -lo else (q if q > 0 else 0.0)
            q = float(int(q))                         # whole lots, toward zero
            if q == 0:
                continue
            out.append((k, "BUY" if q > 0 else "SELL", abs(q)))
            self.arb_pos[k] += q
            pos[k] = p0 + q
            self.arb_units += abs(q)
        return out

    def _guard(self, market, pos, closing):
        """Trade only the units that would otherwise be charged a breach penalty."""
        out = []
        for k, p_k in pos.items():
            prod = market["products"].get(k)
            if not prod or not prod.get("tradable_against_exchange", True):
                continue
            hi, lo = self._lims(prod, closing)
            lot = prod.get("lot_size", 1) or 1
            if p_k > hi:
                out.append((k, "SELL", float(math.ceil((p_k - hi) / lot - 1e-9) * lot)))
            elif p_k < -lo:
                out.append((k, "BUY", float(math.ceil((-lo - p_k) / lot - 1e-9) * lot)))
        return out

    def _arb_shifted(self, market, portfolio):
        """(market, portfolio) as the quoting layer should see them: arb inventory removed, limits shifted."""
        pos = dict(portfolio.get("positions", {}))
        prods = {}
        for k, p in market["products"].items():
            a = self.arb_pos.get(k, 0.0)
            q = dict(p)
            for key in ("max_long", "interval_max_long"):
                if q.get(key) is not None:
                    q[key] = q[key] - a
            for key in ("max_short", "interval_max_short"):
                if q.get(key) is not None:
                    q[key] = q[key] + a
            prods[k] = q
            pos[k] = pos.get(k, 0.0) - a
        m2 = dict(market)
        m2["products"] = prods
        p2 = dict(portfolio)
        p2["positions"] = pos
        return m2, p2


class Dealer(_ArbMixin):
    def __init__(self, arb_frac=1.0, arb_thr=0.10, quote_edge=0.0, penalty_guard=True):
        self.penalty_guard = penalty_guard
        self.quote_edge = quote_edge
        self.N = 20
        self._arb_init(arb_frac, arb_thr)

    def quote(self, orders, market, portfolio):
        try:
            if not self.quote_edge:
                return {}
            px = market["prices"]
            fair = {"A": px["A"], "B": px["B"], "C": 2 * px["A"], "D": 2 * px["B"], "E": 2 * px["A"] + 2 * px["B"]}
            out = {}
            for o in orders:
                k = o["product_id"]
                e = self.quote_edge * VOL.get(k, 1.0)
                p = fair[k] + e if o["side"] == "BUY" else fair[k] - e
                out[o["order_id"]] = None if p <= 0 else round_quote(p, market["products"][k]["tick_size"], o["side"])
            return out
        except Exception:  # noqa: BLE001
            return {}

    def hedge(self, market, portfolio):
        try:
            self._arb_iv = market.get("interval_id") or 1
            closing = bool(market.get("closing"))
            pos = dict(portfolio.get("positions", {}))
            trades = self._arb_trades(market, pos, closing)
            if self.penalty_guard:
                trades += self._guard(market, pos, closing)
            return trades
        except Exception:  # noqa: BLE001
            return []
