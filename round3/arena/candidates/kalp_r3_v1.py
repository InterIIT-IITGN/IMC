"""Round 3 dealer, team 3089: trend-following factor book + tight quotes to everyone, fills hedged to the book's target.

Why (round3/experiments_log.md, round3/analysis/momentum.py, signal.py):
  - A and B trend (variance ratio ~3 over a session). An EWMA of past tick moves predicts the next moves with t ~ +6 on the
    history; holding up to the limits in the trend direction earned ~+400 per session on the real path, ~100x what
    customer edge earns. This is where the PnL (weight P) comes from.
  - The informed customers' flow (FK5S, H3VN, MR8Y) adds a smaller, independent forecast of the same drift (t ~ +2 after
    momentum). We see every RFQ whether or not we win it, so it is used as a signal, not avoided.
  - Customer fills are therefore never held as risk: after every fill the exchange book is traded back to the target, so an
    informed fill costs only one tick of drift plus a fee. That lets us quote everyone tight and buy volume and order
    points (half the round's points) cheaply.
  - C settles at A + B: C is priced at A + B (not its exchange price) and C inventory is hedged with A and B, which locks in
    the C gap; C itself is traded on the exchange only to respect its limits or when the gap is wide (gap arb).

Factors: X_A = A + C, X_B = B + C (C carries one unit of each).
"""
import math

from rfq.sdk import round_quote

FACTOR = {"A": (1.0, 0.0), "B": (0.0, 1.0), "C": (1.0, 1.0)}
SIG = {"A": 0.00318, "B": 0.00399}                 # per-tick log-return sd (r3_data.csv)
INFORMED = ("FK5S", "H3VN", "MR8Y")                # ids whose RFQs lead the drift in the history (round3/analysis/)
LIMITS = {"A": (50.0, 100.0), "B": (50.0, 100.0), "C": (25.0, 50.0)}   # (end, during) defaults if market lacks them


class Dealer:
    def __init__(self, mom_hl=20.0, mom_sat=0.05, flow_w=0.01, flow_lam=0.9, book=100.0, book_end=75.0,
                 band=4.0, edge=0.01, edge_size=None, drift_beta=0.3, informed_edge=0.0, c_cap=40.0,
                 arb_thr=0.12, arb_size=20.0, c_skew=0.002, informed=INFORMED, momentum=True, hedge_fills=True,
                 online_k=0.0, online_lag=3, prior=1.0, learn_q=None, edge_floor=-0.03, learn_min=20, edge_order=0.0):
        # trend: EWMA half-life in ticks of the log moves; z = EWMA / tick sd; |z| >= mom_sat gives a full book
        self.mom_hl, self.mom_sat = mom_hl, mom_sat
        # informed flow: forecast += flow_w x sqrt(20 / RFQs per interval) x EWMA(lam per interval) of the net signed
        # informed RFQ count per factor. 0.016 = history fit (joint regression with momentum, 20 RFQs per interval);
        # the sqrt keeps the flow's forecast variance fixed when the RFQ count changes (50 live)
        self.flow_w, self.flow_lam = flow_w, flow_lam
        self.book, self.book_end, self.band = book, book_end, band       # max factor exposure, during / at settlement
        self.edge = edge                       # quote edge vs fair (price units, scaled by product vol below)
        self.edge_size = edge_size or {}       # optional per-size extra edge {"2": -0.01, ...}
        self.edge_order = edge_order           # per-order part of the edge: per-unit edge += edge_order / size
        self.drift_beta = drift_beta           # quote fair shifted by drift_beta x EWMA tick move (one tick of drift risk)
        self.informed_edge = informed_edge     # extra edge for the informed ids
        self.c_cap, self.arb_thr, self.arb_size, self.c_skew = c_cap, arb_thr, arb_size, c_skew
        self.informed = set(informed or ())
        self.momentum, self.hedge_fills = momentum, hedge_fills
        # online detection: every RFQ's side is marked against the factor move over the next online_lag intervals; a
        # customer's flow weight = prior (hard-coded ids) + online_k x clip(markout t-stat, -3, 3)
        self.online_k, self.online_lag, self.prior = online_k, online_lag, prior
        # clearing-price learner: the winning edge (vs our fair at our last quote) of every RFQ we did not win, per
        # product; quote edge = clip(learn_q quantile of them - 0.01, edge_floor, edge) once learn_min are seen
        self.learn_q, self.edge_floor, self.learn_min = learn_q, edge_floor, learn_min
        self.fair_at = {}                      # order_id -> (product, side, fair used)
        self.won_edges = {"A": [], "B": [], "C": []}
        self.pending = []                      # (interval, customer, side, (fa, fb), log prices then)
        self.score, self.count = {}, {}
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
        if pv == self.pv:
            return
        self.pv = pv
        px = market["prices"]
        for k in "AB":
            p = px.get(k)
            if not p or p <= 0:
                continue
            lp = math.log(p)
            if k in self.last:
                self.m[k] = self.lam * self.m[k] + (1 - self.lam) * (lp - self.last[k])
            self.last[k] = lp

    def _see_orders(self, orders, market):
        iv = market.get("interval_id")
        if iv != self.flow_iv:
            self.flow_iv = iv
            if orders:
                self.n_rfq = float(len(orders))
            for k in "AB":
                self.flow[k] *= self.flow_lam
            if self.online_k:
                self._mark(iv)
        for o in orders:
            oid = o["order_id"]
            if oid in self.seen:
                continue
            self.seen.add(oid)
            cid = o.get("customer_id")
            s = 1.0 if o["side"] == "BUY" else -1.0
            fa, fb = FACTOR.get(o["product_id"], (0.0, 0.0))
            if self.online_k and iv is not None and len(self.last) == 2:
                self.pending.append((iv, cid, s, (fa, fb), (self.last["A"], self.last["B"])))
            w = self._weight(cid)
            if w:
                self.flow["A"] += w * s * fa
                self.flow["B"] += w * s * fb

    def _weight(self, cid):
        w = self.prior if cid in self.informed else 0.0
        if self.online_k and self.count.get(cid):
            t = self.score[cid] / math.sqrt(self.count[cid])
            w += self.online_k * max(-3.0, min(3.0, t))
        return w

    def _mark(self, iv):
        keep = []
        for item in self.pending:
            iv0, cid, s, (fa, fb), (la, lb) = item
            if iv - iv0 < self.online_lag:
                keep.append(item)
                continue
            n = math.sqrt(10.0 * self.online_lag)
            mv = (fa * (self.last["A"] - la) / SIG["A"] + fb * (self.last["B"] - lb) / SIG["B"]) / n / math.sqrt(fa + fb)
            self.score[cid] = self.score.get(cid, 0.0) + s * mv
            self.count[cid] = self.count.get(cid, 0) + 1
        self.pending = keep

    def _forecast(self, k):
        z = self.m[k] / SIG[k] if self.momentum else 0.0
        return z + self.flow_w * math.sqrt(20.0 / max(1.0, self.n_rfq)) * self.flow[k]

    def _target(self, k, cap):
        f = self._forecast(k)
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
            # one tick of expected drift: we are exposed to the fill until the next hedge
            mu = {k: self.drift_beta * self.m[k] * px[k] for k in "AB"}
            mu["C"] = mu["A"] + mu["B"]
            pos = portfolio.get("positions", {})
            c = pos.get("C", 0.0)
            out = {}
            for o in orders:
                pid = o["product_id"]
                if pid not in fair:
                    out[o["order_id"]] = None
                    continue
                buy = o["side"] == "BUY"            # customer buys: we sell
                scale = 1.18 if pid == "C" else 0.62 if pid == "B" else 1.0
                e = self.edge * scale
                if self.learn_q is not None:
                    w = self.won_edges[pid]
                    if len(w) >= self.learn_min:
                        srt = sorted(w[-200:])
                        target = srt[int(self.learn_q * (len(srt) - 1))] - 0.01
                        e = max(self.edge_floor * scale, min(e, target))
                    else:
                        e = self.edge_floor * scale
                e += self.edge_size.get(str(int(o["quantity"])), 0.0)
                e += self.edge_order / max(1.0, float(o["quantity"]))
                if o.get("customer_id") in self.informed:
                    e += self.informed_edge
                ref = fair[pid] + mu[pid]
                self.fair_at[o["order_id"]] = (pid, buy, fair[pid])
                if pid == "C":
                    ref -= self.c_skew * c          # long C: cheaper asks, lower bids
                p = ref + e if buy else ref - e
                if p <= 0:
                    out[o["order_id"]] = None
                    continue
                tick = market["products"][pid].get("tick_size", 0.01)
                out[o["order_id"]] = float(round_quote(p, tick, o["side"]))
            return out
        except Exception:  # noqa: BLE001
            return {}

    def on_customer_result(self, result):
        try:
            info = self.fair_at.pop(result.get("order_id"), None)
            if info is None or result.get("traded") or result.get("price") is None or self.learn_q is None:
                return
            pid, buy, fair = info
            self.won_edges[pid].append((result["price"] - fair) if buy else (fair - result["price"]))
        except Exception:  # noqa: BLE001
            pass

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
            # C: gap arb when wide, otherwise only back inside its cap
            c = pos["C"]
            cap_c = lim("C") if closing else min(self.c_cap, lim("C"))
            c_tgt = c
            if not closing and self.arb_thr is not None:
                if gap > self.arb_thr:
                    c_tgt = min(c, -self.arb_size)
                elif gap < -self.arb_thr:
                    c_tgt = max(c, self.arb_size)
            cap = self.book_end if closing else self.book
            if closing:
                # at settlement C is one unit of each factor: hold it when both factor targets agree in sign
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
                # hedge_fills off: hold customer inventory, trade only to get back inside the limits
                tgt = self._target(k, cap) - c if self.hedge_fills else cur
                L = lim(k)
                tgt = max(-L, min(L, tgt))
                d = round(tgt - cur)
                if abs(d) >= self.band or abs(cur) > L or (closing and d):
                    if d:
                        trades.append((k, "BUY" if d > 0 else "SELL", float(abs(d))))
            return trades
        except Exception:  # noqa: BLE001
            return []
