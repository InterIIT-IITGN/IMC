"""Team 3089, Round 5 dealer core (kalp_r5): formula gap arb + two-book customer pricing + budget/points controller.

Built into a single submission file by round5/strategies/build_bot.py (embeds the settlement rules and history priors
as MODEL, since submissions may not read files). Standard library + numpy + rfq.sdk only. Every callback is wrapped.

A. Fair value: every rule resolved to the base (LAST_PRICE) products, rand() at its midpoint.
B. Arb: formula product i holds -sign(gap_i) x limit_i when |gap_i| > a*fee_i + b*sd_i (hysteresis: keep otherwise).
   Base products hold `hedge_ratio` x the opposite of the formula book's base exposure (band `hedge_band`).
C. Limits: targets inside the during-session limits; end limits in the closing window; products whose settlement sd
   per unit (rand) exceeds `rand_cap` are flat in the closing window.
D. Pricing per RFQ: reservation = expected next price -/+ (fee + min_edge) adjusted for customer type; subsidy from two
   books (orders: c_o per order on products priced <= p_max; volume: beta bps on products priced >= p_min), capped by
   the learnt clearing subsidy + 1 tick, by the flow budget (share of realised PnL), and by pacing.
E. Points controller (optional): live tallies of every dealer's orders and notional from on_customer_result; scale the
   books up when a rival leads by less than `rank_margin`, down when we lead comfortably.
"""
import math

import numpy as np

try:
    from rfq.sdk import round_quote
except Exception:  # pragma: no cover
    round_quote = None

MODEL = {}  # @@MODEL@@ (replaced by build_bot.py)


def _parse_rule(text):
    """Linear rule -> (weights {product: w}, constant, (lo, hi) or None). Organisers' grammar, linear terms only."""
    s = text.replace(" ", "")
    if s.upper() == "LAST_PRICE":
        return None
    rand = None
    out = {}
    const = 0.0
    i = 0
    n = len(s)
    while i < n:
        sign = 1.0
        if s[i] in "+-":
            sign = -1.0 if s[i] == "-" else 1.0
            i += 1
        if s.startswith("rand(", i):
            j = s.index(")", i)
            lo, hi = s[i + 5:j].split(",")
            lo, hi = float(lo), float(hi)
            rand = (lo, hi) if sign > 0 else (-hi, -lo)
            i = j + 1
            continue
        j = i
        while j < n and s[j] not in "+-":
            j += 1
        term = s[i:j]
        i = j
        if "*" in term:
            a, b = term.split("*")
            if a[:1].isalpha():
                a, b = b, a
            out[b] = out.get(b, 0.0) + sign * float(a)
        elif term[:1].isalpha():
            out[term] = out.get(term, 0.0) + sign
        else:
            const += sign * float(term)
    return out, const, rand


class Dealer:
    def __init__(self, a=1.0, b=0.25, size_frac=1.0, hedge_ratio=0.0, hedge_band=10.0,
                 rand_cap=1000.0, close_rand_flat=True, sd_halflife=200.0,
                 min_edge=0.0, smart_ticks=1.0, dumb_ticks=0.0, use_types=True,
                 c_o=0.0, p_max=400.0, beta_bps=0.0, p_min=5000.0, size10_only_vol=False,
                 budget_frac=0.15, budget_seed=2000.0, learn=True, learn_q=0.7, learn_step=1.0, learn_cap=3.0,
                 pace_early=1.0, pace_late=1.0, n_int_guess=100, rank_ctrl=False, rank_margin=0.1,
                 dumb_mult=1.0, smart_mult=1.0, smart_decline10=False, giant_penalty=1e9, giant_qty_ok=True,
                 quote_none_without_subsidy=False, bid_mode="book", lam_o=30.0, lam_v=0.0, min_samples=8,
                 window=60, value_pace=True, flow_w=0.0, flow_cur=0.025, flow_prev=0.025, flow_base_th=1.0,
                 flow_base_size=1.0, flow_k0=1e9, flow_learn=True, type_learn=False, type_k=200.0,
                 type_prior=0.45, type_lag=2, clear_model="bucket", auto_n=30, rls_forget=0.999,
                 alloc=False, alloc_share=0.1, ctrl=False, ctrl_lead=0.15, ctrl_up=1.06, ctrl_down=0.97,
                 ctrl_max=3.0, ctrl_min=0.5):
        self.p = dict(a=a, b=b, size_frac=size_frac, hedge_ratio=hedge_ratio, hedge_band=hedge_band,
                      rand_cap=rand_cap, close_rand_flat=close_rand_flat, sd_halflife=sd_halflife, min_edge=min_edge,
                      smart_ticks=smart_ticks, dumb_ticks=dumb_ticks, use_types=use_types, c_o=c_o, p_max=p_max,
                      beta_bps=beta_bps, p_min=p_min, size10_only_vol=size10_only_vol, budget_frac=budget_frac,
                      budget_seed=budget_seed, learn=learn, learn_q=learn_q, learn_step=learn_step, learn_cap=learn_cap,
                      pace_early=pace_early, pace_late=pace_late, n_int_guess=n_int_guess, rank_ctrl=rank_ctrl,
                      rank_margin=rank_margin, dumb_mult=dumb_mult, smart_mult=smart_mult,
                      smart_decline10=smart_decline10, giant_penalty=giant_penalty, giant_qty_ok=giant_qty_ok,
                      quote_none_without_subsidy=quote_none_without_subsidy, bid_mode=bid_mode, lam_o=lam_o,
                      lam_v=lam_v, min_samples=min_samples, window=window, value_pace=value_pace, flow_w=flow_w,
                      flow_cur=flow_cur, flow_prev=flow_prev, flow_base_th=flow_base_th, flow_base_size=flow_base_size,
                      flow_k0=flow_k0, flow_learn=flow_learn, type_learn=type_learn, type_k=type_k,
                      type_prior=type_prior, type_lag=type_lag, clear_model=clear_model, auto_n=auto_n,
                      rls_forget=rls_forget, alloc=alloc, alloc_share=alloc_share, ctrl=ctrl, ctrl_lead=ctrl_lead,
                      ctrl_up=ctrl_up, ctrl_down=ctrl_down, ctrl_max=ctrl_max, ctrl_min=ctrl_min)
        self.ready = False
        self.spent = 0.0
        self.wins = 0
        self.notional = 0.0
        self.tally = {}          # dealer -> [orders, notional]
        self.me = None
        self.clear = {}          # bucket -> list of recent clearing subsidies per unit
        self.ref = {}            # order_id -> (reference price at our last quote, product index, side, qty, subsidy)
        self.boost = 1.0
        self.last_pnl = 0.0
        self.err = 0
        self.m_o = 1.0; self.m_v = 1.0; self.ctrl_iv = None
        self.rls_P = np.eye(5) * 100.0; self.rls_w = np.array([2.0, 0.4, 0.0, 0.3, 0.0]); self.rls_n = 0; self.rls_s2 = 1.0

    # ------------------------------------------------------------------ model
    def _init(self, market):
        prods = market["products"]
        ids = sorted(prods)
        key = None
        for k, m in MODEL.items():
            if set(m["ids"]) == set(ids):
                key = k
        m = MODEL[key] if key else None
        self.ids = ids
        self.n = len(ids)
        self.idx = {p: i for i, p in enumerate(ids)}
        rules = {}
        if m:
            for p, t in m["rules"].items():
                r = _parse_rule(t)
                if r is not None and p in self.idx:
                    rules[p] = r
        order = [p for p in (m["order"] if m else []) if p in rules]
        base = [p for p in ids if p not in rules]
        self.base = np.array([self.idx[p] for p in base], int)
        self.form = np.array([self.idx[p] for p in order], int)
        bpos = {p: k for k, p in enumerate(base)}
        nb = len(base)
        W = np.zeros((self.n, nb)); c = np.zeros(self.n); rv = np.zeros(self.n)
        rload = {}
        for p in base:
            W[self.idx[p], bpos[p]] = 1.0
        for p in order:
            w, const, rnd = rules[p]
            i = self.idx[p]
            row = np.zeros(nb); cc = const
            loads = {}
            for q, x in w.items():
                j = self.idx.get(q)
                if j is None:
                    continue
                row += x * W[j]; cc += x * c[j]
                for r, y in rload.get(q, {}).items():
                    loads[r] = loads.get(r, 0.0) + x * y
            if rnd is not None:
                cc += (rnd[0] + rnd[1]) / 2
                loads[p] = loads.get(p, 0.0) + 1.0
                rv_own = (rnd[1] - rnd[0]) ** 2 / 12
                self._rv = getattr(self, "_rv", {}); self._rv[p] = rv_own
            rload[p] = loads
            W[i] = row; c[i] = cc
        rvd = getattr(self, "_rv", {})
        for p, loads in rload.items():
            rv[self.idx[p]] = sum(y * y * rvd.get(r, 0.0) for r, y in loads.items())
        self.W, self.c = W, c
        self.settle_sd = np.sqrt(rv)
        g = lambda k, d: np.array([float(prods[p].get(k) if prods[p].get(k) is not None else d) for p in ids])
        self.fee = g("fee_per_unit", 0.0); self.tick = g("tick_size", 0.01); self.lot = g("lot_size", 1.0)
        self.end_l = g("max_long", 1e9); self.end_s = g("max_short", 1e9)
        self.int_l = g("interval_max_long", 1e9); self.int_s = g("interval_max_short", 1e9)
        self.pen = g("breach_penalty_per_unit", 0.0)
        sd = np.full(self.n, 0.5)
        tsd = np.full(self.n, 1.0)
        if m:
            for p, v in m.get("gap_sd", {}).items():
                if p in self.idx:
                    sd[self.idx[p]] = v
            for p, v in m.get("tick_sd", {}).items():
                if p in self.idx:
                    tsd[self.idx[p]] = v
        self.gvar = sd ** 2
        self.tick_sd = tsd
        self.phi = float(m.get("phi", 0.93)) if m else 0.93
        self.state = np.zeros(self.n)
        self.types = m.get("types", {}) if m else {}
        self.is_form = np.zeros(self.n, bool); self.is_form[self.form] = True
        self.sdD = np.ones(len(self.base))
        if m and m.get("sdD"):
            self.sdD = np.array([m["sdD"].get(p, 1.0) for p in base], float)
        self.D_cur = np.zeros(len(self.base)); self.D_prev = np.zeros(len(self.base)); self.D_iv = None
        # online regression of the base move over an interval (row 0 to the next row 0, in tick sd) on (D_cur, D_prev)
        self.fS = np.zeros((2, 2)); self.fb = np.zeros(2); self.f_x0 = None; self.f_last = None
        self.fbeta = np.array([self.p["flow_cur"], self.p["flow_prev"]]) * 10.0
        # online customer markouts: id -> [n, sum of side x move / tick sd over type_lag intervals]; pending RFQs
        self.cmark = {}; self.cpend = []
        self.alpha_sd = 1.0 - 0.5 ** (1.0 / max(1.0, self.p["sd_halflife"]))
        self.ready = True

    def _prices(self, market):
        pr = market["prices"]
        return np.array([pr[p] for p in self.ids], float)

    def _pos(self, portfolio):
        ps = portfolio.get("positions", {})
        return np.array([ps.get(p, 0.0) for p in self.ids], float)

    def _cust_weight(self, c):
        """Customer weight in the flow demand: shrunk online markout / prior size (smart prior +1, dumb -1, normal 0)."""
        ty = self.types.get(c, "normal")
        pm = self.p["type_prior"] * (1.0 if ty == "smart" else (-1.0 if ty == "dumb" else 0.0))
        n, sm = self.cmark.get(c, (0.0, 0.0))
        k = self.p["type_k"]
        return ((sm + k * pm) / (n + k)) / self.p["type_prior"]

    def _flow(self, market):
        """Expected base drift per tick (price units) from smart (+) / dumb (-) RFQs of this and the previous interval."""
        iv = market.get("interval_id")
        if iv != self.D_iv:
            px = market["prices"]
            xb = np.array([px[self.ids[b]] for b in self.base], float)
            tsd = np.maximum(self.tick_sd[self.base], 1e-9)
            if self.p["flow_learn"] and self.f_x0 is not None and self.f_last is not None:
                y = (xb - self.f_x0) / tsd
                A = np.stack([self.f_last[0], self.f_last[1]], 1)      # nb x 2
                self.fS += A.T @ A; self.fb += A.T @ y
                k0 = self.p["flow_k0"]
                prior = np.array([self.p["flow_cur"], self.p["flow_prev"]]) * 10.0
                M = self.fS + k0 * np.eye(2)
                try:
                    self.fbeta = np.maximum(0.0, np.linalg.solve(M, self.fb + k0 * prior))
                except Exception:
                    pass
            pxa = None
            if self.p["type_learn"]:
                pxa = np.array([px[p] for p in self.ids], float)
                lag = int(self.p["type_lag"])
                keep = []
                for rec in self.cpend:
                    if iv - rec[0] >= lag:
                        c, i, sg, p0 = rec[1], rec[2], rec[3], rec[4]
                        mv = sg * (pxa[i] - p0) / max(self.tick_sd[i], 1e-9)
                        st = self.cmark.setdefault(c, [0.0, 0.0])
                        st[0] += 1.0; st[1] += mv
                    else:
                        keep.append(rec)
                self.cpend = keep
            D = np.zeros(len(self.base))
            for o in market.get("active_orders") or ():
                c = o.get("customer_id")
                i = self.idx.get(o["product_id"])
                if i is None:
                    continue
                sg = 1.0 if o["side"] == "BUY" else -1.0
                if self.p["type_learn"]:
                    self.cpend.append((iv, c, i, sg, pxa[i]))
                    w_c = self._cust_weight(c)
                    if w_c == 0.0:
                        continue
                else:
                    ty = self.types.get(c, "normal")
                    if ty == "normal":
                        continue
                    w_c = 1.0 if ty == "smart" else -1.0
                D += w_c * sg * float(o["quantity"]) * self.W[i]
            self.D_prev = self.D_cur if self.D_iv is not None else np.zeros(len(self.base))
            self.D_cur = D / self.sdD
            self.D_iv = iv
            self.f_x0 = xb
            self.f_last = (self.D_cur.copy(), self.D_prev.copy())
        tsd = self.tick_sd[self.base]
        return (self.fbeta[0] * self.D_cur + self.fbeta[1] * self.D_prev) / 10.0 * tsd * self.p["flow_w"]

    # ------------------------------------------------------------------ arb targets
    def _targets(self, px, pos, closing, drift=None):
        P = self.p
        fair = self.W @ px[self.base] + self.c
        gap = px - fair
        if drift is not None and P["flow_w"]:
            # effective gap: the gap net of the move the flow drift implies over the gap's life (1 / (1 - phi) ticks)
            gap = gap - (self.W @ drift) / max(1e-6, 1.0 - self.phi) * self.is_form
        F = self.form
        g = gap[F]
        self.gvar[F] += self.alpha_sd * (g * g - self.gvar[F])
        sd = np.sqrt(self.gvar[F])
        th = P["a"] * self.fee[F] + P["b"] * sd
        s = self.state[F]
        s = np.where(g > th, -1.0, np.where(g < -th, 1.0, s))
        self.state[F] = s
        if closing:
            Ll, Ls = self.end_l, self.end_s
        else:
            Ll, Ls = self.int_l, self.int_s
        T = np.zeros(self.n)
        lim = np.where(s > 0, Ll[F], Ls[F]) * P["size_frac"]
        lim = np.floor(lim / self.lot[F] + 1e-9) * self.lot[F]
        T[F] = s * lim
        if closing and P["close_rand_flat"]:
            risky = self.settle_sd[F] * np.abs(T[F]) > P["rand_cap"]
            T[F] = np.where(risky, 0.0, T[F])
        B = self.base
        if len(B):
            expo = T[F] @ self.W[F]
            tb = -P["hedge_ratio"] * expo
            if drift is not None and P["flow_w"] and not closing:
                strong = np.abs(drift) * 10.0 > P["flow_base_th"] * 2.0 * self.fee[B]
                lim = np.minimum(Ll[B], Ls[B]) * P["flow_base_size"]
                tb = tb + np.where(strong, np.sign(drift) * lim, 0.0)
            tb = np.clip(tb, -Ls[B], Ll[B])
            tb = np.round(tb / self.lot[B]) * self.lot[B]
            cur = pos[B]
            keep = (np.abs(tb - cur) <= P["hedge_band"]) & (cur <= Ll[B]) & (cur >= -Ls[B])
            T[B] = np.where(keep, cur, tb)
        self.gap = gap
        return T

    def hedge(self, market, portfolio):
        try:
            if not self.ready:
                self._init(market)
            px = self._prices(market)
            pos = self._pos(portfolio)
            closing = bool(market.get("closing"))
            drift = self._flow(market) if self.p["flow_w"] else None
            T = self._targets(px, pos, closing, drift)
            self.last_px = px
            self.last_pnl = float(portfolio.get("pnl", 0.0))
            d = T - pos
            d = np.where(np.abs(d) >= self.lot - 1e-9, d, 0.0)
            nz = np.nonzero(d)[0]
            out = []
            for i in nz:
                q = float(abs(d[i]))
                out.append((self.ids[i], "BUY" if d[i] > 0 else "SELL", q))
            return out
        except Exception:
            self.err += 1
            return []

    # ------------------------------------------------------------------ pricing
    def _bucket(self, price, qty):
        return (int(math.log(max(price, 1e-6)) * 2), int(qty))

    def _clear_est(self, b):
        h = self.clear.get(b)
        if not h:
            return None
        v = sorted(h)
        return v[min(len(v) - 1, int(self.p["learn_q"] * len(v)))]

    def _ctrl_step(self, iv):
        """Once per interval: raise the orders / notional value when the best rival is within ctrl_lead of us (or ahead),
        lower it when we lead by more than 2 x ctrl_lead. Uses the live tallies of every winner (on_customer_result)."""
        if iv == self.ctrl_iv or not self.tally:
            return
        self.ctrl_iv = iv
        P = self.p
        mine = self.tally.get(self.me, [0, 0.0]) if self.me else [0, 0.0]
        others = [v for k, v in self.tally.items() if k != self.me]
        if not others:
            return
        bo = max(v[0] for v in others); bv = max(v[1] for v in others)
        for attr, me_v, best in (("m_o", mine[0], bo), ("m_v", mine[1], bv)):
            m = getattr(self, attr)
            if me_v < best * (1 + P["ctrl_lead"]):
                m *= P["ctrl_up"]
            elif me_v > best * (1 + 2 * P["ctrl_lead"]):
                m *= P["ctrl_down"]
            setattr(self, attr, min(P["ctrl_max"], max(P["ctrl_min"], m)))

    @staticmethod
    def _xfeat(ref, q, k):
        lp = math.log(max(ref, 1e-6)) - 6.5
        return np.array([1.0, lp, lp * lp, math.log(q / 4.0), k / 100.0])

    def _rls_update(self, x, y):
        lam = self.p["rls_forget"]
        Px = self.rls_P @ x
        g = Px / (lam + x @ Px)
        e = y - x @ self.rls_w
        self.rls_w = self.rls_w + g * e
        self.rls_P = (self.rls_P - np.outer(g, Px)) / lam
        self.rls_n += 1
        self.rls_s2 = 0.995 * self.rls_s2 + 0.005 * e * e

    def _smooth_bid(self, ref, q, k, base_cost, V, t, room):
        """Best (z, EV) with P(win | z) from the lognormal clearing model."""
        x = self._xfeat(ref, q, k)
        mu = float(x @ self.rls_w); sd = math.sqrt(max(self.rls_s2, 0.05))
        lo = -base_cost
        best_z, best_ev = lo, 0.0
        if lo > 0:
            best_ev = 0.5 * (1 + math.erf((math.log(lo) - mu) / sd / math.sqrt(2))) * V
        for u in (-1.5, -1.0, -0.5, -0.25, 0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5):
            zb = math.exp(mu + u * sd) + t
            if zb <= lo:
                continue
            c = q * (zb + base_cost)
            if c > room:
                break
            pw = 0.5 * (1 + math.erf(u / math.sqrt(2)))
            ev = pw * (V - c)
            if ev > best_ev:
                best_ev, best_z = ev, zb
        return best_z, best_ev

    def quote(self, orders, market, portfolio):
        try:
            if not self.ready:
                self._init(market)
            P = self.p
            px = self._prices(market)
            fair = self.W @ px[self.base] + self.c
            gap = px - fair
            nxt = px - (1.0 - self.phi) * gap * self.is_form          # expected price when we hedge
            pnl = float(portfolio.get("pnl", 0.0))
            if P["ctrl"]:
                self._ctrl_step(market.get("interval_id"))
            bmult = max(self.m_o, self.m_v) if P["ctrl"] else 1.0
            budget = P["budget_seed"] + min(0.9, P["budget_frac"] * bmult) * max(0.0, pnl + self.spent)
            room = budget - self.spent
            k = int(market.get("interval_id", 1))
            frac = min(1.0, k / max(1.0, P["n_int_guess"]))
            pace = P["pace_early"] + (P["pace_late"] - P["pace_early"]) * frac
            boost = self.boost * pace
            out = {}
            cands = []
            for o in orders:
                i = self.idx.get(o["product_id"])
                if i is None:
                    continue
                q = float(o["quantity"]); buy = o["side"] == "BUY"
                ref = px[i]
                ty = self.types.get(o.get("customer_id"), "normal") if P["use_types"] else "normal"
                adj = P["min_edge"] + self.fee[i]
                if ty == "smart":
                    if P["smart_decline10"] and q >= 10:
                        out[o["order_id"]] = None
                        self.ref[o["order_id"]] = (ref, i, 1 if buy else -1, q, 0.0, k)
                        continue
                    adj += P["smart_ticks"] * self.tick_sd[i] * (q / 10.0)
                elif ty == "dumb":
                    adj -= P["dumb_ticks"] * self.tick_sd[i] * (q / 10.0)
                sg = 1.0 if buy else -1.0
                base_cost = sg * (nxt[i] - ref) + adj          # cost per unit of a quote at the exchange price (z = 0)
                mult = P["dumb_mult"] if ty == "dumb" else (P["smart_mult"] if ty == "smart" else 1.0)
                hist = self.clear.get(self._bucket(ref, q)) if P["bid_mode"] == "value" else None
                nh = len(hist) if hist else 0
                use_smooth = (P["bid_mode"] == "value" and P["clear_model"] in ("smooth", "auto") and self.rls_n >= 50
                              and (P["clear_model"] == "smooth" or nh < P["auto_n"]))
                ev_rec = 0.0
                if use_smooth:
                    V = (P["lam_o"] * self.m_o + P["lam_v"] * self.m_v * ref * q / 1e6) * mult * (boost if P["value_pace"] else self.boost)
                    best_z, ev_rec = self._smooth_bid(ref, q, k, base_cost, V, self.tick[i], room)
                    sub = max(0.0, best_z + base_cost)
                elif hist is not None and len(hist) >= P["min_samples"]:
                    # value-based bid: maximise P(win | z) x (V - q x cost(z)); z = price given away vs the exchange price
                    V = (P["lam_o"] * self.m_o + P["lam_v"] * self.m_v * ref * q / 1e6) * mult * (boost if P["value_pace"] else self.boost)
                    zs = sorted(hist)
                    n = len(zs)
                    t = self.tick[i]
                    best_z, best_ev = -base_cost, 0.0
                    lo = -base_cost
                    p0 = sum(1 for z in zs if z < lo) / n
                    best_ev = p0 * V
                    for kk, z in enumerate(zs):
                        zb = z + t
                        if zb <= lo:
                            continue
                        c = q * (zb + base_cost)
                        if c > room:
                            break
                        ev = (kk + 1) / n * (V - c)
                        if ev > best_ev:
                            best_ev, best_z = ev, zb
                    sub = best_z + base_cost        # subsidy per unit relative to the break-even quote
                    sub = max(0.0, sub)
                    ev_rec = best_ev
                else:
                    # subsidy per unit from the two books
                    sub = 0.0
                    if P["c_o"] > 0 and ref <= P["p_max"]:
                        sub = max(sub, P["c_o"] / q)
                    if P["beta_bps"] > 0 and ref >= P["p_min"] and (q >= 10 or not P["size10_only_vol"]):
                        sub = max(sub, P["beta_bps"] * ref / 1e4)
                    if self.pen[i] >= P["giant_penalty"] and not P["giant_qty_ok"]:
                        sub = 0.0
                    sub *= boost * mult
                    if sub > 0 and P["learn"]:
                        est = self._clear_est(self._bucket(ref, q))
                        if est is not None:
                            need = est + P["learn_step"] * self.tick[i] + base_cost
                            sub = min(sub, need) if need > 0 else 0.0
                    if sub * q > room:
                        sub = max(0.0, room / q)
                if sub <= 0 and P["quote_none_without_subsidy"]:
                    out[o["order_id"]] = None
                    continue
                t = self.tick[i]

                def _px(sb):
                    pr = (nxt[i] + adj - sb) if buy else (nxt[i] - adj + sb)
                    if round_quote is not None:
                        return round_quote(pr, t, o["side"])
                    return (math.ceil(pr / t - 1e-9) if buy else math.floor(pr / t + 1e-9)) * t
                price = _px(sub)
                if price <= 0:
                    out[o["order_id"]] = None
                    continue
                cands.append((o["order_id"], price, _px(0.0) if sub > 0 else price, ev_rec, sub * q))
                out[o["order_id"]] = price
                self.ref[o["order_id"]] = (ref, i, 1 if buy else -1, q, ref - price if buy else price - ref, k)
            if P["alloc"] and cands:
                cap = P["alloc_share"] * max(0.0, room)
                used = 0.0
                for oid, p_sub, p0, ev, cost in sorted(cands, key=lambda c: -(c[3] / c[4]) if c[4] > 0 else 0.0):
                    if cost <= 0:
                        continue
                    if used + cost <= cap:
                        used += cost
                    else:
                        out[oid] = p0 if p0 > 0 else None
                        r = self.ref.get(oid)
                        if r and p0 > 0:
                            self.ref[oid] = (r[0], r[1], r[2], r[3], (r[0] - p0) if r[2] > 0 else (p0 - r[0]), r[5])
            return out
        except Exception:
            self.err += 1
            return {}

    # ------------------------------------------------------------------ results
    def on_customer_result(self, result):
        try:
            oid = result.get("order_id")
            info = self.ref.pop(oid, None)
            w = result.get("winner")
            pr = result.get("price")
            if w and pr is not None:
                t = self.tally.setdefault(w, [0, 0.0])
                t[0] += 1; t[1] += float(result.get("quantity", 0.0)) * float(pr)
            if result.get("traded"):
                self.me = w
                if info:
                    sub = info[4]
                    if sub > 0:
                        self.spent += sub * info[3]
            if info and pr is not None and (self.p["learn"] or self.p["bid_mode"] == "value"):
                ref, i, sg, q = info[0], info[1], info[2], info[3]
                zz = (ref - pr) if sg > 0 else (pr - ref)
                if zz > 0 and self.p["clear_model"] != "bucket":
                    self._rls_update(self._xfeat(ref, q, info[5] if len(info) > 5 else 50), math.log(zz))
                z = (ref - pr) if sg > 0 else (pr - ref)
                b = self._bucket(ref, q)
                h = self.clear.setdefault(b, [])
                h.append(max(0.0, z))
                if len(h) > self.p["window"]:
                    del h[0]
            if self.p["rank_ctrl"] and len(self.tally) > 1 and self.me:
                mine = self.tally.get(self.me, [0, 0.0])
                best_other = max((v[0] for k, v in self.tally.items() if k != self.me), default=0)
                if best_other > mine[0] * (1 - self.p["rank_margin"]):
                    self.boost = min(3.0, self.boost * 1.002)
                elif best_other < mine[0] * (1 - 2 * self.p["rank_margin"]):
                    self.boost = max(0.3, self.boost * 0.998)
        except Exception:
            self.err += 1
