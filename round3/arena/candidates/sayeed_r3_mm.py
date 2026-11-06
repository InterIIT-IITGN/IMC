"""Round 3 market maker (Sayeed): drift-aware inventory target + per-RFQ priced quotes + an eligibility guard.

What this market rewards, and how the bot answers it:
  1. Inventory target, not flat. A and B drift within a session (variance ratio ~3 over 100 ticks), so the bot keeps a
     factor book in the drift direction: X_A = A + C and X_B = B + C, EWMA momentum (half-life mom_hl ticks) plus a small
     tilt from the informed ids' net RFQ side (FK5S, H3VN, MR8Y lead the drift in r3_rfqs.csv). Every customer fill is
     hedged back to that target on the exchange, so adverse selection costs one tick plus a fee.
  2. Quotes priced per RFQ. The orders ranking counts RFQs and the volume ranking counts notional, so a size-2 RFQ buys an
     order at a fifth of the edge cost of a size-10 one. Edge = edge_small for sizes <= small_max, edge_big otherwise,
     times the product's volatility scale; C quotes off A + B (its settlement value) with an inventory skew.
  3. Eligibility guard. Aggressive (through-fair) edges are only paid for out of PnL the book has already earned in this
     session: the aggression weight g rises from g0 at the start to 1 once the session PnL reaches guard_full. If prices
     do not trend live, the bot falls back towards edge_safe and stays PnL positive instead of going ineligible.
  4. C gap. C settles at A + B, so a C - (A + B) gap beyond arb_thr is locked in by trading C against the book.

Standard library + rfq.sdk only; no file I/O; every method wrapped in try/except; all parameters defaulted.
"""
import math

from rfq.sdk import round_quote

FACTOR = {"A": (1.0, 0.0), "B": (0.0, 1.0), "C": (1.0, 1.0)}
SIG = {"A": 0.00318, "B": 0.00399}                       # per-tick log-return sd (r3_data.csv)
VOL_SCALE = {"A": 1.0, "B": 0.62, "C": 1.18}             # per-tick price sd relative to A
INFORMED = ("FK5S", "H3VN", "MR8Y")
LIMITS = {"A": (50.0, 100.0), "B": (50.0, 100.0), "C": (25.0, 50.0)}   # (end, during) if market["products"] lacks them


class Dealer:
    def __init__(self, mom_hl=20.0, mom_sat=0.05, flow_w=0.01, flow_lam=0.9, book=100.0, book_end=75.0, band=4.0,
                 edge_small=-0.08, edge_big=-0.03, small_max=4, edge_safe=0.02, g0=0.7, guard_full=60.0,
                 drift_beta=0.3, c_skew=0.002, c_cap=40.0, arb_thr=0.12, arb_size=20.0, informed=INFORMED):
        self.mom_hl, self.mom_sat = mom_hl, mom_sat
        self.flow_w, self.flow_lam = flow_w, flow_lam
        self.book, self.book_end, self.band = book, book_end, band
        # quote edges (price units for A, scaled by VOL_SCALE); negative = through fair
        self.edge_small, self.edge_big, self.small_max = edge_small, edge_big, small_max
        # guard: edge = edge_safe + g x (edge_rfq - edge_safe), g from g0 (session start) to 1 (session PnL >= guard_full)
        self.edge_safe, self.g0, self.guard_full = edge_safe, g0, guard_full
        self.drift_beta, self.c_skew, self.c_cap = drift_beta, c_skew, c_cap
        self.arb_thr, self.arb_size = arb_thr, arb_size
        self.informed = set(informed or ())
        self.lam = 0.5 ** (1.0 / mom_hl)
        self.m = {"A": 0.0, "B": 0.0}
        self.last = {}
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
        n = 1
        if isinstance(pv, int) and isinstance(self.pv, int) and pv > self.pv:
            n = min(pv - self.pv, 50)          # the runner can skip stale updates: spread the move over the gap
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

    def _guard(self, portfolio):
        if self.guard_full is None or self.guard_full <= 0:
            return 1.0
        pnl = portfolio.get("pnl", 0.0) or 0.0
        return max(0.0, min(1.0, self.g0 + (1.0 - self.g0) * pnl / self.guard_full))

    # ------------------------------------------------------------------------------------------
    # quoting
    # ------------------------------------------------------------------------------------------
    def quote(self, orders, market, portfolio):
        try:
            self._update(market)
            self._see_orders(orders, market)
            px = market["prices"]
            fair = {"A": px["A"], "B": px["B"], "C": px["A"] + px["B"]}
            mu = {k: self.drift_beta * self.m[k] * px[k] for k in "AB"}
            mu["C"] = mu["A"] + mu["B"]
            c = portfolio.get("positions", {}).get("C", 0.0)
            g = self._guard(portfolio)
            products = market.get("products", {})
            out = {}
            for o in orders:
                pid = o.get("product_id")
                if pid not in fair:
                    out[o["order_id"]] = None
                    continue
                buy = o["side"] == "BUY"            # customer buys: we sell
                e_rfq = self.edge_small if o.get("quantity", 10) <= self.small_max else self.edge_big
                e = (self.edge_safe + g * (e_rfq - self.edge_safe)) * VOL_SCALE[pid]
                ref = fair[pid] + mu[pid]
                if pid == "C":
                    ref -= self.c_skew * c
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
