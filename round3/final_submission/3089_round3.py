"""Round 3 dealer, team 3089: trend-following factor book + aggressive quotes to every customer, fills hedged to the book.

Strategy (numbers and tests in round3/experiments_log.md and round3/explanations/strategy.md):
  1. Trend book (the PnL). A and B trend: an EWMA of past log moves (half-life 20 ticks) predicts the next moves (t ~ +6 on
     the history). The bot holds a near-full position in the trend direction in each factor, X_A = A + C and X_B = B + C:
     up to 100 during the session and 75 at settlement (A, B 50 each plus C 25).
  2. Informed flow (a small tilt). FK5S, H3VN and MR8Y's RFQs lead the drift in the history. Their net signed RFQ count per
     factor adds to the forecast with a small weight. Every RFQ is visible whether or not we win it.
  3. Quotes (volume and orders points). Every customer gets fair -/+ edge with edge = -0.05 x the product's vol scale:
     slightly through fair, to win most RFQs. Fair is the settlement formula (C = A + B, not C's exchange price), shifted by
     one tick of expected drift. C quotes are skewed by the C inventory.
  4. Hedging. After every fill the A/B book is traded back to target minus the C position, so customer fills (informed or
     not) carry only one tick of risk. C is traded on the exchange only to stay inside its cap, to line up with the factor
     targets at the close, or when the C - (A + B) gap is beyond 0.12 (C settles at A + B, so the gap is locked in).

Standard library + rfq.sdk only; no file I/O; every method wrapped in try/except; all parameters defaulted.
"""
import math

from rfq.sdk import round_quote

FACTOR = {"A": (1.0, 0.0), "B": (0.0, 1.0), "C": (1.0, 1.0)}       # exposure of one unit to the factors A and B
SIG = {"A": 0.00318, "B": 0.00399}                                 # per-tick log-return sd (r3_data.csv)
VOL_SCALE = {"A": 1.0, "B": 0.62, "C": 1.18}                       # per-tick price sd relative to A
INFORMED = ("FK5S", "H3VN", "MR8Y")                                # ids whose RFQs lead the drift in the history
LIMITS = {"A": (50.0, 100.0), "B": (50.0, 100.0), "C": (25.0, 50.0)}   # (end, during), if market["products"] lacks them


class Dealer:
    def __init__(self, mom_hl=20.0, mom_sat=0.05, flow_w=0.01, flow_lam=0.9, book=100.0, book_end=75.0, band=4.0,
                 edge=-0.05, drift_beta=0.3, informed_edge=0.0, c_cap=40.0, arb_thr=0.12, arb_size=20.0,
                 c_skew=0.002, informed=INFORMED):
        # trend: z = EWMA(half-life mom_hl ticks) of log moves / tick sd; |forecast| >= mom_sat gives a full book
        self.mom_hl, self.mom_sat = mom_hl, mom_sat
        # informed flow: forecast += flow_w x sqrt(20 / RFQs per interval) x EWMA(flow_lam per interval) of the net signed
        # informed RFQ count per factor (history fit 0.016 at 20 RFQs per interval; 0.01 for robustness to wrong ids)
        self.flow_w, self.flow_lam = flow_w, flow_lam
        self.book, self.book_end, self.band = book, book_end, band     # max factor exposure during / at settlement
        self.edge = edge                       # quote edge vs fair (price units for A, scaled by VOL_SCALE)
        self.drift_beta = drift_beta           # quote fair shifted by drift_beta x EWMA tick move
        self.informed_edge = informed_edge     # extra edge for the informed ids (0: hedging makes their flow cheap)
        self.c_cap, self.arb_thr, self.arb_size, self.c_skew = c_cap, arb_thr, arb_size, c_skew
        self.informed = set(informed or ())
        self.lam = 0.5 ** (1.0 / mom_hl)
        self.m = {"A": 0.0, "B": 0.0}          # EWMA of log tick moves
        self.last = {}                         # last log price per factor
        self.pv = None
        self.flow = {"A": 0.0, "B": 0.0}
        self.flow_iv = None
        self.n_rfq = 20.0
        self.seen = set()

    # ------------------------------------------------------------------------------------------
    # state
    # ------------------------------------------------------------------------------------------
    def _update(self, market):
        pv = market.get("price_version")
        if pv is not None and pv == self.pv:
            return
        # the runner can skip updates when behind: spread the move over the ticks it covers
        n = 1
        if isinstance(pv, int) and isinstance(self.pv, int) and pv > self.pv:
            n = min(pv - self.pv, 50)
        self.pv = pv
        px = market.get("prices", {})
        for k in "AB":
            p = px.get(k)
            if not p or p <= 0:
                continue
            lp = math.log(p)
            if k in self.last:
                decay = self.lam ** n
                self.m[k] = decay * self.m[k] + (1 - decay) * (lp - self.last[k]) / n
            self.last[k] = lp

    def _see_orders(self, orders, market):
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
                fa, fb = FACTOR.get(o.get("product_id"), (0.0, 0.0))
                self.flow["A"] += s * fa
                self.flow["B"] += s * fb

    def _target(self, k, cap):
        f = self.m[k] / SIG[k] + self.flow_w * math.sqrt(20.0 / max(1.0, self.n_rfq)) * self.flow[k]
        return max(-cap, min(cap, cap * f / self.mom_sat))

    # ------------------------------------------------------------------------------------------
    # quoting
    # ------------------------------------------------------------------------------------------
    def quote(self, orders, market, portfolio):
        try:
            self._update(market)
            self._see_orders(orders, market)
            px = market["prices"]
            fair = {"A": px["A"], "B": px["B"], "C": px["A"] + px["B"]}
            # one tick of expected drift: we hold the fill until the next hedge
            mu = {k: self.drift_beta * self.m[k] * px[k] for k in "AB"}
            mu["C"] = mu["A"] + mu["B"]
            c = portfolio.get("positions", {}).get("C", 0.0)
            products = market.get("products", {})
            out = {}
            for o in orders:
                pid = o.get("product_id")
                if pid not in fair:
                    out[o["order_id"]] = None
                    continue
                buy = o["side"] == "BUY"            # customer buys: we sell
                e = self.edge * VOL_SCALE[pid]
                if o.get("customer_id") in self.informed:
                    e += self.informed_edge
                ref = fair[pid] + mu[pid]
                if pid == "C":
                    ref -= self.c_skew * c          # long C: cheaper asks, lower bids
                p = ref + e if buy else ref - e
                if not p > 0:
                    out[o["order_id"]] = None
                    continue
                tick = products.get(pid, {}).get("tick_size", 0.01)
                out[o["order_id"]] = float(round_quote(p, tick, o["side"]))
            return out
        except Exception:  # noqa: BLE001
            return {}

    # ------------------------------------------------------------------------------------------
    # exchange book
    # ------------------------------------------------------------------------------------------
    def hedge(self, market, portfolio):
        try:
            self._update(market)
            closing = bool(market.get("closing"))
            prods = market.get("products", {})
            pos = {k: portfolio.get("positions", {}).get(k, 0.0) for k in "ABC"}

            def lim(k):
                p = prods.get(k, {})
                if closing:
                    return min(p.get("max_long", LIMITS[k][0]), p.get("max_short", LIMITS[k][0]))
                return min(p.get("interval_max_long", LIMITS[k][1]), p.get("interval_max_short", LIMITS[k][1]))

            px = market["prices"]
            gap = px["C"] - px["A"] - px["B"]
            cap = self.book_end if closing else self.book
            # C: gap arb when wide; at the close line it up with the factor targets; otherwise only back inside its cap
            c = pos["C"]
            cap_c = lim("C") if closing else min(self.c_cap, lim("C"))
            c_tgt = c
            if not closing and self.arb_thr is not None:
                if gap > self.arb_thr:
                    c_tgt = min(c, -self.arb_size)
                elif gap < -self.arb_thr:
                    c_tgt = max(c, self.arb_size)
            if closing:
                ta, tb = self._target("A", cap), self._target("B", cap)
                want = 0.0 if ta * tb <= 0 else math.copysign(min(abs(ta), abs(tb)), ta)
                if abs(want - c) >= self.band:
                    c_tgt = want
            c_tgt = max(-cap_c, min(cap_c, c_tgt))
            trades = []
            dc = round(c_tgt - c)
            if dc:
                trades.append(("C", "BUY" if dc > 0 else "SELL", float(abs(dc))))
                c += dc
            # A, B: factor target minus the C position, inside the limit that binds now
            for k in "AB":
                cur = pos[k]
                L = lim(k)
                tgt = max(-L, min(L, self._target(k, cap) - c))
                d = round(tgt - cur)
                if d and (abs(d) >= self.band or abs(cur) > L or closing):
                    trades.append((k, "BUY" if d > 0 else "SELL", float(abs(d))))
            return trades
        except Exception:  # noqa: BLE001
            return []
