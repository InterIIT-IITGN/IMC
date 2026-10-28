"""Round 3 port of kalp_r2_v7 (round3/arena/make_ports.py): legacy quoting + R3 chassis (see the end of the file)."""
"""kalp_r2_v7: v6 without the VPIN / flow-alpha / per-customer toxicity layers (shelved in round2/shelved_vpin/). v5 + per-order shadow value lam_o (wins orders points at ~no PnL cost). v4 market making + capacity-aware exchange gap arbitrage. Built for COMPETITION POINTS.

Points = ((N-r)/N)^2 x weight on three rankings: average PnL (100), customer notional (50), customer orders
filled (50); a team with average PnL <= 0 scores nothing. So the bot needs (1) a steady positive PnL cushion,
which is what the arb gives (~+28 per session, sd ~9, independent of the customers), and (2) customer volume and
orders, which the v4 quoting layer wins.

Arb: C-2A, D-2B and E-(C+D) exchange gaps (each exactly 0 at settlement): open when |gap| > arb_thr, hold to
settlement, flip only on a sign change, at the largest size the legs allow (arb_frac x the end-of-session limits).
The arb legs are factor-neutral (X_A = A+2C+2E and X_B = B+2D+2E unchanged), so the quoting layer sees only the
non-arb inventory with its limits shifted by the arb position (it never fights the arb), and its worst-case
fill budget uses the real remaining room. Exchange trading is the arb legs and the penalty guard only.

Aggression knobs (defaults = v4): edge_bias, floor_scale, win_exp. See round2/explanations/kalp_r2_v5.md.
"""
from bisect import bisect_left, bisect_right
from collections import deque
import math

from rfq.sdk import round_quote

W = {"A": (1.0, 0.0), "B": (0.0, 1.0), "C": (1.0, 1.0)}
PRODUCTS = ("A", "B", "C")
INF = float("inf")


def fair_values(prices):
    a, b = prices["A"], prices["B"]
    return {"A": a, "B": b, "C": a + b}


class _Quoter:
    def __init__(self, total_intervals=10, sig_a=0.32, sig_b=0.20, horizon=10,
                 min_edge=0.02, kappa=0.4, kappa_factor=0.0, ramp=6, oversub=1.0,
                 dead_zone=0.5, gamma=5e-5, factor_mode="two", batch_iter=3, batch_mix=0.5, quad=False,
                 factor_hedge_band=None,
                 edge_bias=0.0, floor_scale=1.0, win_exp=1.0,
                 hidden_lo=0.03, hidden_hi=0.30, prior_n=12, prior_w=4.0, max_samples=160,
                 penalty_guard=True):
        self.N = total_intervals
        self.sig = {"A": sig_a, "B": sig_b}                     # per-update move sd of the factors
        self.H = horizon                                        # markout horizon, updates
        self.min_edge = min_edge                                # per unit, x product vol (A units)
        self.kappa, self.kappa_f = kappa, kappa_factor          # skew strength (x product vol per full limit)
        self.ramp, self.oversub = ramp, oversub
        self.h_lo, self.h_hi = hidden_lo, hidden_hi
        self.prior_n, self.prior_w, self.max_samples = prior_n, prior_w, max_samples
        self.km_cache = {}
        self.penalty_guard = penalty_guard
        # product skew starts only past dead_zone x effective limit, so the product limits get used;
        # risk is controlled at factor level: reservation shift = gamma x factor exposure x factor
        # variance over the rest of the session (Avellaneda-Stoikov). factor_mode "one" applies it only
        # where it makes a quote more conservative (never gives edge away to unwind)
        self.dead_zone, self.gamma, self.factor_mode = dead_zone, gamma, factor_mode
        # batch awareness: all RFQs of an interval match at once, so price each against the exposure
        # expected after this match (current + batch_mix x expected fills), re-solved batch_iter times;
        # quad adds the variance a fill itself adds (0.5 gamma T sigma^2 w^2 q per unit)
        self.batch_iter, self.batch_mix, self.quad = batch_iter, batch_mix, quad
        # OFF by default (team rule: no hedging). If set, trade A / B on the exchange to keep each factor's
        # exposure within +-band. Exists only to measure what hedging would buy.
        self.factor_hedge_band = factor_hedge_band
        # aggression knobs (defaults = v4): edge_bias shifts every quote by edge_bias x product vol
        # (+ wider, - tighter); floor_scale scales the minimum edge; win_exp is the exponent on the win
        # probability in the objective (p - r) x P(win)^win_exp (> 1 values winning more)
        self.edge_bias, self.floor_scale, self.win_exp = edge_bias, floor_scale, win_exp
        self.first_version = None

        self.hist = {}                      # price_version -> (A, B)
        self.last_version = 0
        self.interval = None
        self.orders = {}                    # order_id -> order (current and recent)
        self.mid_at = {}                    # order_id -> (exchange price, fair) at the latest quote
        self.my_quote = {}                  # order_id -> our latest price
        self.cur_ids = []
        # rival clearing offsets, per (product, size): deque of (offset vs mid, offset vs fair) in vol units
        self.rival = {}
        self.stats = {"won": 0, "lost": 0, "expired": 0}

    # ------------------------------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------------------------------
    def vol(self, k):
        wa, wb = W[k]
        return math.sqrt((wa * self.sig["A"]) ** 2 + (wb * self.sig["B"]) ** 2) / self.sig["A"]

    def sig_h(self, k):
        wa, wb = W[k]
        return math.sqrt(self.H * ((wa * self.sig["A"]) ** 2 + (wb * self.sig["B"]) ** 2))

    def limits(self, product, closing_cap):
        lo = product.get("interval_max_long", product.get("max_long"))
        so = product.get("interval_max_short", product.get("max_short"))
        el, es = product.get("max_long"), product.get("max_short")
        big = 1e9
        lo = big if lo is None else lo
        so = big if so is None else so
        el = lo if el is None else el
        es = so if es is None else es
        return (el, es) if closing_cap else (lo, so), (el, es), (lo, so)

    def eff_limit(self, iv, inter, end):
        """Skew reference: interval limit, tightening linearly to the end limit over the last `ramp` intervals."""
        start = self.N - self.ramp
        if iv <= start:
            return inter
        f = min(1.0, (iv - start) / max(1, self.ramp))
        return inter + f * (end - inter)

    # ------------------------------------------------------------------------------------------
    # learning
    # ------------------------------------------------------------------------------------------
    def _observe_prices(self, market):
        v = market.get("price_version", 0)
        p = market["prices"]
        if "A" in p and "B" in p:
            self.hist[v] = (p["A"], p["B"])
        self.last_version = max(self.last_version, v)
        if len(self.hist) > 400:
            for old in sorted(self.hist)[:-300]:
                del self.hist[old]

    def _new_interval(self, market, orders):
        iv = market.get("interval_id")
        if iv == self.interval:
            return
        self.interval = iv
        self.cur_ids = [o["order_id"] for o in orders]
        for o in orders:
            self.orders[o["order_id"]] = o
        if len(self.orders) > 600:
            keep = set(self.cur_ids)
            for oid in list(self.orders)[:-300]:
                if oid not in keep:
                    self.orders.pop(oid, None)
                    self.mid_at.pop(oid, None)
                    self.my_quote.pop(oid, None)

    def on_customer_result(self, result):
        try:
            oid = result.get("order_id")
            o = self.orders.get(oid)
            expired = result.get("status") == "expired"
            if expired:
                self.stats["expired"] += 1
            elif result.get("traded"):
                self.stats["won"] += 1
            else:
                self.stats["lost"] += 1
            if not o or oid not in self.mid_at:
                return
            k = o["product_id"]
            mid, fair = self.mid_at[oid]
            v = self.vol(k)
            sgn = 1 if o["side"] == "BUY" else -1       # ask side: higher price = worse for the customer
            key = (k, int(o["quantity"]))
            dq = self.rival.setdefault(key, deque(maxlen=self.max_samples))
            if expired:
                # no rival quote was acceptable to the customer: no binding rival (an event at +inf)
                dq.append((INF, INF, False))
            else:
                price = result["price"]
                # if we won, the best rival was at least as bad as our price: right-censored there
                dq.append((sgn * (price - mid) / v, sgn * (price - fair) / v, bool(result.get("traded"))))
            self.km_cache.pop(key, None)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------------------------------
    # quoting
    # ------------------------------------------------------------------------------------------
    def _km(self, samples):
        """Weighted Kaplan-Meier survival of the best rival offset: returns (thresholds, S) with
        S[i] = P(rival offset > thresholds[i]); P(rival > x) = S at the last threshold <= x."""
        pts = sorted(samples)                    # (value, censored, weight)
        n = sum(w for _, _, w in pts)
        ts, ss = [], []
        surv = 1.0
        i = 0
        while i < len(pts):
            t = pts[i][0]
            d = c = 0.0
            while i < len(pts) and pts[i][0] == t:
                if pts[i][1]:
                    c += pts[i][2]
                else:
                    d += pts[i][2]
                i += 1
            if d > 0 and n > 0 and t < INF:
                surv *= max(0.0, 1.0 - d / n)
                ts.append(t)
                ss.append(surv)
            n -= d + c
        return ts, ss

    def _rival_model(self, k, q):
        key = (k, q)
        hit = self.km_cache.get(key)
        if hit:
            return hit
        dq = self.rival.get(key) or ()
        prior = []
        if self.prior_n > 1:
            w = self.prior_w / self.prior_n
            prior = [(-0.10 + 0.25 * i / (self.prior_n - 1), False, w) for i in range(self.prior_n)]
        frame = "mid"
        exact = [x for x in dq if not x[2] and x[0] < INF]
        if len(exact) >= 15:
            def var(v):
                m = sum(v) / len(v)
                return sum((x - m) ** 2 for x in v) / len(v)
            if var([x[1] for x in exact]) < var([x[0] for x in exact]):
                frame = "fair"
        j = 0 if frame == "mid" else 1
        samples = [(x[j], x[2], 1.0) for x in dq] + prior
        ts, ss = self._km(samples)
        self.km_cache[key] = (ts, ss, frame)
        return self.km_cache[key]

    def _p_hidden(self, off_abs):
        if off_abs <= self.h_lo:
            return 1.0
        if off_abs >= self.h_hi:
            return 0.0
        return (self.h_hi - off_abs) / (self.h_hi - self.h_lo)

    def _best_price(self, o, r, floor_edge, mid, fair, tick):
        """Price maximising (p - r) * P(win) for one RFQ, in our-favour sign convention."""
        k = o["product_id"]
        q = int(o["quantity"])
        v = self.vol(k)
        sgn = 1 if o["side"] == "BUY" else -1
        ts, ss, frame = self._rival_model(k, q)
        ref = mid if frame == "mid" else fair
        bonus = self.lam_o
        floor = r + sgn * floor_edge
        cands = {floor}
        for t in ts:
            cands.add(ref + sgn * t * v - sgn * tick)          # one tick better than that rival level
        for i in range(1, 10):                                 # points on the hidden-limit curve
            cands.add(mid + sgn * (self.h_lo + (self.h_hi - self.h_lo) * i / 10))
        best, best_ev, best_pw = None, 0.0, 0.0
        for p in cands:
            e = sgn * (p - r)
            if e < floor_edge - 1e-12:
                continue
            x = sgn * (p - ref) / v
            idx = bisect_right(ts, x + 1e-12) - 1
            beat = ss[idx] if idx >= 0 else 1.0                # P(best rival worse than x)
            pw = beat * self._p_hidden(sgn * (p - mid))
            ev = e * pw ** self.win_exp + pw * bonus / q      # per unit; bonus = shadow value of one fill
            if ev > best_ev:
                best, best_ev, best_pw = p, ev, pw
        return best, best_ev, best_pw

    def quote(self, orders, market, portfolio):
        try:
            return self._quote(orders, market, portfolio)
        except Exception:  # noqa: BLE001
            return {}

    def _quote(self, orders, market, portfolio):
        self._observe_prices(market)
        self._new_interval(market, orders)
        prices = market["prices"]
        fair = fair_values(prices)
        products = market["products"]
        pos = portfolio.get("positions", {})
        iv = market.get("interval_id") or 1
        final = iv >= self.N

        # factor exposure and the variance it carries to settlement
        xa = sum(W[k][0] * pos.get(k, 0.0) for k in W)
        xb = sum(W[k][1] * pos.get(k, 0.0) for k in W)
        v_now = market.get("price_version", 1)
        if self.first_version is None:
            self.first_version = v_now
        t_rem = max(1.0, self.N * 10 + 4 - (v_now - self.first_version))
        risk_a = self.gamma * t_rem * self.sig["A"] ** 2 * xa
        risk_b = self.gamma * t_rem * self.sig["B"] ** 2 * xb

        quad_unit = {k: 0.5 * self.gamma * t_rem * ((W[k][0] * self.sig["A"]) ** 2 + (W[k][1] * self.sig["B"]) ** 2)
                     for k in W} if self.quad else {k: 0.0 for k in W}
        xa0, xb0 = xa, xb
        for _ in range(max(1, self.batch_iter)):
            cand, exp_a, exp_b = self._price_batch(orders, market, prices, fair, products, pos, iv, final,
                                                   risk_a, risk_b, quad_unit, xa, xb)
            xa = xa0 + self.batch_mix * exp_a
            xb = xb0 + self.batch_mix * exp_b
            risk_a = self.gamma * t_rem * self.sig["A"] ** 2 * xa
            risk_b = self.gamma * t_rem * self.sig["B"] ** 2 * xb
        return self._allocate(cand, pos, products)

    def _price_batch(self, orders, market, prices, fair, products, pos, iv, final, risk_a, risk_b,
                     quad_unit, xa, xb):
        cand = []
        exp_a = exp_b = 0.0
        for o in orders:
            k = o["product_id"]
            if k not in fair or k not in products:
                continue
            prod = products[k]
            tick = prod.get("tick_size", 0.01)
            cap, end, inter = self.limits(prod, final)
            v = self.vol(k)
            p_k = pos.get(k, 0.0)
            # skew: positive skew lowers our reservation (we are long, want to sell)
            el = self.eff_limit(iv, inter[0] if p_k >= 0 else inter[1], end[0] if p_k >= 0 else end[1])
            u = p_k / max(1.0, el)
            excess = max(0.0, abs(u) - self.dead_zone) / max(1e-9, 1.0 - self.dead_zone)
            skew = self.kappa * v * self.sig["A"] * math.copysign(excess, u)
            sgn = 1 if o["side"] == "BUY" else -1
            fs = W[k][0] * risk_a + W[k][1] * risk_b
            if self.factor_mode == "two" or sgn * (-fs) > 0:
                skew += fs
            if self.kappa_f:
                # factor exposure as a share of the factor's interval capacity (A + 2C + 2E limits: 100+100+80)
                skew += self.kappa_f * self.sig["A"] * (W[k][0] * xa / 280.0 + W[k][1] * xb / 280.0) * 4
            r = fair[k] - skew + sgn * quad_unit[k] * o["quantity"]
            floor_edge = self.min_edge * self.floor_scale * v * self.sig["A"] / 0.32
            self.mid_at[o["order_id"]] = (prices[k], fair[k])
            p, ev, pw = self._best_price(o, r, floor_edge, prices[k], fair[k], tick)
            if p is not None and self.edge_bias:
                p = p + sgn * self.edge_bias * v
            cand.append((ev * o["quantity"], o, p, cap))
            if p is not None and ev > 0:
                d = -sgn * o["quantity"] * pw                 # expected change of our position
                exp_a += d * W[k][0]
                exp_b += d * W[k][1]
        return cand, exp_a, exp_b

    def _allocate(self, cand, pos, products):
        # worst-case budget per product side, best expected profit first
        room = {}
        quotes = {}
        cand.sort(key=lambda c: -c[0])
        for ev, o, p, cap in cand:
            k = o["product_id"]
            oid = o["order_id"]
            if p is None or ev <= 0 or p <= 0:
                quotes[oid] = None
                continue
            buy_side = o["side"] == "SELL"          # customer sells -> we buy
            key = (k, buy_side)
            if key not in room:
                p_k = pos.get(k, 0.0)
                room[key] = (cap[0] - p_k) if buy_side else (cap[1] + p_k)
                room[key] *= self.oversub
            if o["quantity"] > room[key] + 1e-9:
                quotes[oid] = None
                continue
            room[key] -= o["quantity"]
            tick = products[k].get("tick_size", 0.01)
            quotes[oid] = round_quote(p, tick, o["side"])
        for oid, price in quotes.items():
            if price is not None:
                self.my_quote[oid] = price
        return quotes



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
    def _arb_init(self, frac, thr, gaps="CDE"):
        self.arb_frac, self.arb_thr = frac, thr
        self.arb_gaps = "".join(k for k in "CDE" if k in gaps)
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
        for k in self.arb_gaps:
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

    def _arb_potential(self, products):
        """Largest |position| the arb can ever hold in each product, given the selected gaps and capacity share."""
        caps = self._arb_caps(products)
        c_max = min(caps["A"] / 2.0, caps["C"]) if "C" in self.arb_gaps else 0.0
        d_max = min(caps["B"] / 2.0, caps["D"]) if "D" in self.arb_gaps else 0.0
        e_max = caps["E"] if "E" in self.arb_gaps else 0.0
        return {"A": 2.0 * c_max, "B": 2.0 * d_max, "C": c_max + e_max, "D": d_max + e_max, "E": e_max}

    def _arb_target_pos(self):
        """Positions the arb is steering to (direction x size per gap, mapped to legs)."""
        c = self.arb_dir["C"] * self.arb_size["C"]
        d = self.arb_dir["D"] * self.arb_size["D"]
        e = self.arb_dir["E"] * self.arb_size["E"]
        return {"A": -2.0 * c, "B": -2.0 * d, "C": c - e, "D": d - e, "E": float(e)}

    def _arb_shifted(self, market, portfolio):
        """(market, portfolio) as the quoting layer should see them.

        Inventory = actual - arb position (what the quoting layer owns). Limits seen by the quoting layer:
          reserve "sym" (default): interval limits shrink by the arb's potential size arb_frac x end limit on BOTH
              sides (the arb may sit on either side and flips in one step, so no flip can be blocked by quoting
              inventory); end limits shift by the arb TARGET (directional: what binds at settlement).
          reserve "target": both shifted by the arb target;  "pos": both shifted by what the arb holds now.
        """
        pos = dict(portfolio.get("positions", {}))
        tgt = self._arb_target_pos()
        potential = self._arb_potential(market["products"])
        prods = {}
        for k, p in market["products"].items():
            a = self.arb_pos.get(k, 0.0)
            q = dict(p)
            end_l, end_s = p.get("max_long"), p.get("max_short")
            if self.reserve == "sym":
                pot = potential.get(k, 0.0)
                t_end = tgt.get(k, 0.0)
                for key in ("interval_max_long", "interval_max_short"):
                    if q.get(key) is not None:
                        q[key] = q[key] - pot
                if q.get("max_long") is not None:
                    q["max_long"] = q["max_long"] - t_end
                if q.get("max_short") is not None:
                    q["max_short"] = q["max_short"] + t_end
            else:
                t = tgt.get(k, 0.0) if self.reserve == "target" else a
                for key in ("max_long", "interval_max_long"):
                    if q.get(key) is not None:
                        q[key] = q[key] - t
                for key in ("max_short", "interval_max_short"):
                    if q.get(key) is not None:
                        q[key] = q[key] + t
            prods[k] = q
            pos[k] = pos.get(k, 0.0) - a
        m2 = dict(market)
        m2["products"] = prods
        p2 = dict(portfolio)
        p2["positions"] = pos
        return m2, p2


class Dealer(_ArbMixin, _Quoter):
    """v4 quoting on the non-arb inventory + gap arb on the exchange (capacity share arb_frac)."""
    def __init__(self, total_intervals=10, sig_a=0.32, sig_b=0.20, horizon=10, min_edge=0.02, kappa=0.4, kappa_factor=0.0, ramp=6, oversub=0.4, dead_zone=0.5, gamma=5e-5, factor_mode="two", batch_iter=3, batch_mix=0.5, quad=False, factor_hedge_band=None, edge_bias=0.0, floor_scale=1.0, win_exp=1.0, hidden_lo=0.03, hidden_hi=0.30, prior_n=12, prior_w=4.0, max_samples=160, penalty_guard=True,
                 arb=False, arb_frac=1.0, arb_thr=0.10, reserve="sym", arb_gaps="CD", lam_o=0.4):
        _Quoter.__init__(self, total_intervals=total_intervals, sig_a=sig_a, sig_b=sig_b, horizon=horizon, min_edge=min_edge, kappa=kappa, kappa_factor=kappa_factor, ramp=ramp, oversub=oversub, dead_zone=dead_zone, gamma=gamma, factor_mode=factor_mode, batch_iter=batch_iter, batch_mix=batch_mix, quad=quad, factor_hedge_band=factor_hedge_band, edge_bias=edge_bias, floor_scale=floor_scale, win_exp=win_exp, hidden_lo=hidden_lo, hidden_hi=hidden_hi, prior_n=prior_n, prior_w=prior_w, max_samples=max_samples, penalty_guard=penalty_guard)
        self.lam_o = lam_o
        self.arb_on = bool(arb)
        self.reserve = reserve
        self._arb_init(arb_frac, arb_thr, arb_gaps)

    def quote(self, orders, market, portfolio):
        try:
            self._arb_iv = market.get("interval_id") or 1
            if not self.arb_on:
                return self._quote(orders, market, portfolio)
            m2, p2 = self._arb_shifted(market, portfolio)
            return self._quote(orders, m2, p2)
        except Exception:  # noqa: BLE001
            return {}

    def hedge(self, market, portfolio):
        try:
            self._observe_prices(market)
            self._arb_iv = market.get("interval_id") or 1
            closing = bool(market.get("closing"))
            pos = dict(portfolio.get("positions", {}))
            trades = self._arb_trades(market, pos, closing) if self.arb_on else []
            if self.penalty_guard:
                trades += self._guard(market, pos, closing)
            return trades
        except Exception:  # noqa: BLE001
            return []


# ==============================================================================================
# Round 3 chassis (appended by round3/arena/make_ports.py; the code above is the legacy bot, with
# its constants retuned for products A, B, C = A + B).
#
# The legacy bot keeps its quoting brain. The chassis owns the inventory:
#   * a trend book on the factors X_A = A + C and X_B = B + C (EWMA momentum + informed-flow tilt),
#     every fill hedged back to it, C gap arb, closing alignment (same as 3089_round3 / sayeed_r3_mm);
#   * the legacy quote() sees positions relative to the book target, so its inventory skew and limit
#     logic act on the deviation from the book, not on the book itself;
#   * the legacy quote() sees A, B, C shifted by drift_beta x the EWMA tick move (one tick of drift).
# ==============================================================================================
import math as _m

_R3_FACTOR = {"A": (1.0, 0.0), "B": (0.0, 1.0), "C": (1.0, 1.0)}
_R3_SIG = {"A": 0.00318, "B": 0.00399}
_R3_INFORMED = ("FK5S", "H3VN", "MR8Y")
_R3_LIMITS = {"A": (50.0, 100.0), "B": (50.0, 100.0), "C": (25.0, 50.0)}


class _R3Book:
    def __init__(self, mom_hl=20.0, mom_sat=0.05, flow_w=0.01, flow_lam=0.9, book=100.0, book_end=75.0, band=4.0,
                 c_cap=40.0, arb_thr=0.12, arb_size=20.0, informed=_R3_INFORMED):
        self.mom_sat, self.flow_w, self.flow_lam = mom_sat, flow_w, flow_lam
        self.book, self.book_end, self.band = book, book_end, band
        self.c_cap, self.arb_thr, self.arb_size = c_cap, arb_thr, arb_size
        self.informed = set(informed or ())
        self.lam = 0.5 ** (1.0 / mom_hl)
        self.m = {"A": 0.0, "B": 0.0}
        self.last, self.pv = {}, None
        self.flow, self.flow_iv, self.n_rfq, self.seen = {"A": 0.0, "B": 0.0}, None, 20.0, set()

    def update(self, market):
        pv = market.get("price_version")
        if pv is not None and pv == self.pv:
            return
        n = 1
        if isinstance(pv, int) and isinstance(self.pv, int) and pv > self.pv:
            n = min(pv - self.pv, 50)
        self.pv = pv
        px = market.get("prices", {})
        for k in "AB":
            p = px.get(k)
            if not p or p <= 0:
                continue
            lp = _m.log(p)
            if k in self.last:
                d = self.lam ** n
                self.m[k] = d * self.m[k] + (1 - d) * (lp - self.last[k]) / n
            self.last[k] = lp

    def see(self, orders, market):
        iv = market.get("interval_id")
        if iv != self.flow_iv:
            self.flow_iv = iv
            if orders:
                self.n_rfq = float(len(orders))
            for k in "AB":
                self.flow[k] *= self.flow_lam
        for o in orders:
            oid = o.get("order_id")
            if oid in self.seen:
                continue
            self.seen.add(oid)
            if o.get("customer_id") in self.informed:
                s = 1.0 if o.get("side") == "BUY" else -1.0
                fa, fb = _R3_FACTOR.get(o.get("product_id"), (0.0, 0.0))
                self.flow["A"] += s * fa
                self.flow["B"] += s * fb

    def factor_target(self, k, cap):
        f = self.m[k] / _R3_SIG[k] + self.flow_w * _m.sqrt(20.0 / max(1.0, self.n_rfq)) * self.flow[k]
        return max(-cap, min(cap, cap * f / self.mom_sat))

    def lim(self, market, k, closing):
        p = market.get("products", {}).get(k, {})
        if closing:
            return min(p.get("max_long", _R3_LIMITS[k][0]), p.get("max_short", _R3_LIMITS[k][0]))
        return min(p.get("interval_max_long", _R3_LIMITS[k][1]), p.get("interval_max_short", _R3_LIMITS[k][1]))

    def targets(self, market, pos):
        """Per-product targets {A, B, C} the hedge trades to."""
        closing = bool(market.get("closing"))
        px = market["prices"]
        gap = px["C"] - px["A"] - px["B"]
        cap = self.book_end if closing else self.book
        c = pos.get("C", 0.0)
        cap_c = self.lim(market, "C", closing) if closing else min(self.c_cap, self.lim(market, "C", closing))
        c_tgt = c
        if not closing and self.arb_thr is not None:
            if gap > self.arb_thr:
                c_tgt = min(c, -self.arb_size)
            elif gap < -self.arb_thr:
                c_tgt = max(c, self.arb_size)
        if closing:
            ta, tb = self.factor_target("A", cap), self.factor_target("B", cap)
            want = 0.0 if ta * tb <= 0 else _m.copysign(min(abs(ta), abs(tb)), ta)
            if abs(want - c) >= self.band:
                c_tgt = want
        c_tgt = float(round(max(-cap_c, min(cap_c, c_tgt))))
        out = {"C": c_tgt}
        for k in "AB":
            L = self.lim(market, k, closing)
            out[k] = float(round(max(-L, min(L, self.factor_target(k, cap) - c_tgt))))
        return out

    def hedge(self, market, portfolio):
        closing = bool(market.get("closing"))
        pos = {k: portfolio.get("positions", {}).get(k, 0.0) for k in "ABC"}
        tgt = self.targets(market, pos)
        trades = []
        dc = round(tgt["C"] - pos["C"])
        if dc:
            trades.append(("C", "BUY" if dc > 0 else "SELL", float(abs(dc))))
        for k in "AB":
            cur, L = pos[k], self.lim(market, k, closing)
            d = round(tgt[k] - cur)
            if d and (abs(d) >= self.band or abs(cur) > L or closing):
                trades.append((k, "BUY" if d > 0 else "SELL", float(abs(d))))
        return trades

    def relative(self, market, portfolio):
        """Portfolio with positions replaced by their deviation from the book's targets."""
        pos = {k: portfolio.get("positions", {}).get(k, 0.0) for k in "ABC"}
        try:
            tgt = self.targets(market, pos)
        except Exception:  # noqa: BLE001
            return portfolio
        out = dict(portfolio)
        out["positions"] = {k: pos[k] - tgt[k] for k in "ABC"}
        return out

    def shifted(self, market, beta):
        if not beta:
            return market
        px = dict(market.get("prices", {}))
        mu = {k: beta * self.m[k] * px[k] for k in "AB" if k in px}
        for k, v in mu.items():
            px[k] += v
        if "C" in px:
            px["C"] += sum(mu.values())
        out = dict(market)
        out["prices"] = px
        return out


_LegacyDealer = Dealer


class Dealer(_LegacyDealer):
    def __init__(self, r3_book=True, drift_beta=0.3, mom_hl=20.0, mom_sat=0.05, flow_w=0.01, book=100.0,
                 book_end=75.0, arb_thr=0.12, arb_size=20.0, **legacy):
        super().__init__(**legacy)
        self._r3_on, self._r3_beta = bool(r3_book), drift_beta
        self._r3 = _R3Book(mom_hl=mom_hl, mom_sat=mom_sat, flow_w=flow_w, book=book, book_end=book_end,
                           arb_thr=arb_thr, arb_size=arb_size)
        self._r3_mkt = None

    def _r3_view(self, market, portfolio):
        if not self._r3_on or not market or "prices" not in market:
            return market, portfolio
        try:
            self._r3.update(market)
            return self._r3.shifted(market, self._r3_beta), self._r3.relative(market, portfolio)
        except Exception:  # noqa: BLE001
            return market, portfolio

    def on_market(self, market, portfolio, exchange=None):
        self._r3_mkt = market
        if hasattr(_LegacyDealer, "on_market"):
            m, p = self._r3_view(market, portfolio)
            return _LegacyDealer.on_market(self, m, p, exchange)
        return None

    def quote(self, orders, market, portfolio):
        if self._r3_on:
            try:
                self._r3.update(market)
                self._r3.see(orders, market)
            except Exception:  # noqa: BLE001
                pass
        m, p = self._r3_view(market, portfolio)
        return _LegacyDealer.quote(self, orders, m, p)

    def on_fill(self, fill, portfolio, exchange=None):
        if hasattr(_LegacyDealer, "on_fill"):
            m = self._r3_mkt
            p = self._r3_view(m, portfolio)[1] if m else portfolio
            return _LegacyDealer.on_fill(self, fill, p, exchange)
        return None

    def hedge(self, market, portfolio):
        if not self._r3_on:
            return _LegacyDealer.hedge(self, market, portfolio)
        try:
            self._r3.update(market)
            self._r3_mkt = market
            return self._r3.hedge(market, portfolio)
        except Exception:  # noqa: BLE001
            return []
