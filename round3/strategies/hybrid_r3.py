"""Round 3 hybrid dealer: ace_r3_final trend/hedge core (C-book, tuned trend) + Harsh-style budgeted quoting (order and notional
subsidies, clearing-price learner).

ace_r3_final docstring follows.
Round 3 final dealer, team 3089 (= ace_r3 with tuned trend parameters).

Trend book (A, B EWMA momentum, half-life 25 ticks, near-saturated) + informed-flow tilt (weight 0.02) + C held as extra A+B trend
exposure when the two trends agree (c_book 50) + every customer fill hedged to the book + adaptive volume controller (leads the best
eligible rival on orders and notional) capped by a PnL guard (g0 0.3). Tuning and out-of-sample results: round3/experiments_log.md.

Round 3 ace dealer (research, builds on merged_r3): + C as extra trend exposure during the session.

Round 3 merged dealer (kalp_r3_v2 + sayeed_r3_mm): adaptive volume controller, size-dependent edge, PnL guard.

Additions over kalp_r3_v2 (all switchable, defaults = v2 behaviour except where noted in the experiments log):
  * size_mult: the per-unit part of the edge is scaled by size (Sayeed: a size-2 RFQ buys an order cheaply, size 10 is dear).
  * guard: aggression level is capped by g(session PnL): g0 at the start, 1 once the book has earned guard_full,
    0 when the session is in the red (Sayeed's eligibility guard, applied to the controller's level).

kalp_r3_v2 docstring follows.
Round 3 dealer v2, team 3089: v1 (trend book + hedged quoting) + a volume controller that pays only what it takes to lead.

Volume controller: every customer result names the winner, so the bot counts, within the session, its own filled orders and
notional and those of the best single rival. Quote aggressiveness is a level in [0, 1] mapping to
    per-unit edge  = edge_lo + level x (edge_hi - edge_lo)          (x the product's vol scale)
    per-order part = level x order_hi / size                        (a fixed "win bonus" per order, cheap on small RFQs)
After every match: behind the best rival on orders or notional (ratio < 1 + margin) -> level up; comfortably ahead
(ratio > 1 + 3 x margin) -> level down. The cap (level 1) bounds the cost.
Only rivals that can plausibly stay eligible count: for every RFQ we lose we know the winning price and our fair at the
time, so each rival's customer-edge giveaway is tallied; a rival paying away more than rival_budget per session (pro rata
over the intervals so far) cannot be covered by any realistic trend book, would score nothing, and is ignored.

v1 docstring follows.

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
    def __init__(self, mom_hl=25.0, mom_sat=0.02, flow_w=0.02, flow_lam=0.9, book=100.0, book_end=75.0, band=4.0,
                 edge=-0.05, drift_beta=0.3, informed_edge=0.0, c_cap=40.0, arb_thr=0.12, arb_size=20.0,
                 c_skew=0.003, informed=INFORMED, edge_order=0.0, adaptive=True, edge_lo=0.01, edge_hi=-0.06,
                 order_hi=-0.45, level0=0.8, step=0.2, margin=0.05, warmup=2, rival_budget=150.0, intervals=10,
                 c_book=50.0, c_band=8.0, size_mult=None, g0=0.3, guard_full=60.0, guard_floor=0.0, guard_lo=-140.0,
                 q_g0=0.7, q_full=80.0, sub_order=0.8, sub_volume=0.08, learn=True, lo_ratio=1.08, hi_ratio=1.3, budget=400.0,
                 edge_safe=0.02):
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
        self.edge_order = edge_order           # fixed (non-adaptive) per-order part: per-unit edge += edge_order / size
        # volume controller (see the module docstring)
        self.adaptive, self.edge_lo, self.edge_hi, self.order_hi = adaptive, edge_lo, edge_hi, order_hi
        self.level, self.step, self.margin, self.warmup = level0, step, margin, warmup
        self.orders_by, self.notional_by = {}, {}       # dealer id ("us" for us) -> filled orders / notional this session
        self.giveaway_by = {}                           # rival id -> customer edge paid away vs our fair (price units)
        self.rival_budget, self.intervals = rival_budget, intervals
        self.size_mult = {int(k): v for k, v in (size_mult or {}).items()}                # quantity -> multiplier on the per-unit part of the edge
        self.g0, self.guard_full, self.guard_floor, self.guard_lo = g0, guard_full, guard_floor, guard_lo
        self.c_book, self.c_band = c_book, c_band         # C held as extra A+B trend exposure when the two trends agree
        self.c_goal = 0.0
        self.q_g0, self.q_full, self.sub_order, self.sub_volume, self.learn = q_g0, q_full, sub_order, sub_volume, learn
        self.lo_ratio, self.hi_ratio, self.budget, self.edge_safe = lo_ratio, hi_ratio, budget, edge_safe
        self.clearing = {}
        self.g = 1.0
        self.fair_at = {}                               # order_id -> (buy, fair) at our latest quote
        self.ctl_iv = None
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

    def _control(self, iv):
        """Once per interval: move the aggression level toward 'just ahead of the best plausible rival' (orders and notional)."""
        if iv == self.ctl_iv:
            return
        self.ctl_iv = iv
        if not self.adaptive or not isinstance(iv, int) or iv < 3:
            return
        allowed = self.budget * (iv - 1) / max(1.0, float(self.intervals))
        rivals = [k for k in self.orders_by if k != "us" and self.giveaway_by.get(k, 0.0) < allowed]
        if not rivals:
            self.level = max(0.0, self.level - self.step)
            return
        ro = max(self.orders_by[k] for k in rivals)
        rn = max(self.notional_by[k] for k in rivals)
        ratio = min(self.orders_by.get("us", 0) / max(ro, 1), self.notional_by.get("us", 0.0) / max(rn, 1.0))
        if ratio < self.lo_ratio:
            self.level = min(1.0, self.level + self.step)
        elif ratio > self.hi_ratio:
            self.level = max(0.0, self.level - self.step)

    def _edges(self):
        """(per-unit edge for A, per-order part) at the current level."""
        if not self.adaptive:
            return self.edge, self.edge_order
        lv = min(self.level, self.g)
        return self.edge_lo + lv * (self.edge_hi - self.edge_lo), lv * self.order_hi

    def _guard(self, portfolio):
        """Cap on the aggression level from this session's PnL: g0 at the start, 1 at guard_full, guard_floor below guard_lo."""
        if self.g0 >= 1.0 or not self.guard_full:
            self.g = 1.0
            return
        pnl = portfolio.get("pnl", 0.0) or 0.0
        if pnl >= 0:
            g = self.g0 + (1.0 - self.g0) * pnl / self.guard_full
        else:
            g = self.g0 - (self.g0 - self.guard_floor) * min(1.0, pnl / self.guard_lo)
        self.g = max(self.guard_floor, min(1.0, g))

    def on_customer_result(self, result):
        try:
            who = "us" if result.get("traded") else result.get("winner")
            price = result.get("price")
            if not who or price is None:
                return
            q = float(result.get("quantity") or 0.0)
            info = self.fair_at.pop(result.get("order_id"), None)
            if info is not None and who != "us":
                buy, fair, bucket = info
                edge = price - fair if buy else fair - price
                self.giveaway_by[who] = self.giveaway_by.get(who, 0.0) - edge * q
                old, n = self.clearing.get(bucket, (edge, 0))
                self.clearing[bucket] = (0.7 * old + 0.3 * max(-0.6, min(0.4, edge)), n + 1)
            self.orders_by[who] = self.orders_by.get(who, 0) + 1
            self.notional_by[who] = self.notional_by.get(who, 0.0) + q * float(price)
        except Exception:  # noqa: BLE001
            pass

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
            self._control(market.get("interval_id"))
            px = market["prices"]
            fair = {"A": px["A"], "B": px["B"], "C": px["A"] + px["B"]}
            # one tick of expected drift: we hold the fill until the next hedge
            mu = {k: self.drift_beta * self.m[k] * px[k] for k in "AB"}
            mu["C"] = mu["A"] + mu["B"]
            pos = portfolio.get("positions", {})
            c = pos.get("C", 0.0)
            # formula-marked session PnL (C's temporary exchange gap removed) funds the subsidies
            pnl = float(portfolio.get("pnl", 0.0) or 0.0) - c * (px["C"] - fair["C"])
            g = 1.0 if self.q_full <= 0 else max(0.0, min(1.0, self.q_g0 + (1 - self.q_g0) * pnl / self.q_full))
            products = market.get("products", {})
            out = {}
            for o in orders:
                pid = o.get("product_id")
                if pid not in fair or o.get("side") not in ("BUY", "SELL"):
                    out[o["order_id"]] = None
                    continue
                buy = o["side"] == "BUY"            # customer buys: we sell
                q = max(1.0, float(o.get("quantity") or 1.0))
                tick = products.get(pid, {}).get("tick_size", 0.01)
                bucket = (pid, buy, q <= 4)
                safe = self.edge_safe * VOL_SCALE[pid]
                if self.adaptive:
                    e = safe - g * self.level * (self.sub_order / q + self.sub_volume * fair[pid] / 100.0)
                else:
                    e = self.edge * VOL_SCALE[pid]
                if self.learn and bucket in self.clearing:
                    learned, n = self.clearing[bucket]
                    if n >= 2:
                        e = max(e, min(safe, learned - tick))
                ref = fair[pid] + mu[pid]
                if pid == "C":
                    ref -= self.c_skew * (c - self.c_goal)          # long C: cheaper asks, lower bids
                self.fair_at[o["order_id"]] = (buy, fair[pid], bucket)
                p = ref + e if buy else ref - e
                if not p > 0:
                    out[o["order_id"]] = None
                    continue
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
            cap_c = lim("C") if closing else min(max(self.c_cap, self.c_book), lim("C"))
            c_tgt = c
            c_want = 0.0
            if not closing:
                if self.arb_thr is not None:
                    if gap > self.arb_thr:
                        c_tgt = min(c, -self.arb_size)
                    elif gap < -self.arb_thr:
                        c_tgt = max(c, self.arb_size)
                if self.c_book > 0:
                    sa, sb = self._target("A", 1.0), self._target("B", 1.0)
                    if sa * sb > 0:
                        c_want = math.copysign(min(self.c_book, cap_c) * min(abs(sa), abs(sb)), sa)
                    if abs(c_want - c) >= self.c_band and abs(gap) <= self.arb_thr:
                        c_tgt = c_want
            else:
                ta, tb = self._target("A", cap), self._target("B", cap)
                want = 0.0 if ta * tb <= 0 else math.copysign(min(abs(ta), abs(tb)), ta)
                if abs(want - c) >= self.band:
                    c_tgt = want
            c_tgt = max(-cap_c, min(cap_c, c_tgt))
            self.c_goal = c_want
            trades = []
            dc = round(c_tgt - c)
            if dc:
                trades.append(("C", "BUY" if dc > 0 else "SELL", float(abs(dc))))
                c += dc
            # A, B: factor target (book x forecast, plus the C book) minus the C position, inside the limit that binds now
            for k in "AB":
                cur = pos[k]
                L = lim(k)
                tgt = max(-L, min(L, self._target(k, cap) + (c_want if not closing else 0.0) - c))
                d = round(tgt - cur)
                if d and (abs(d) >= self.band or abs(cur) > L or closing):
                    trades.append((k, "BUY" if d > 0 else "SELL", float(abs(d))))
            return trades
        except Exception:  # noqa: BLE001
            return []
