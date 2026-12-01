"""Build the E15 "ideas" bots: each parent bot plus every idea as a constructor option, OFF by default.

    python3 round8/strategies/make_ideas.py            # writes best_r8_ideas.py, raj_r8_v3_ideas.py, harsh_r8_ideas.py

best_r8_ideas.py with q_alpha=1.0 is harsh_r8_v1 (best_r8 = harsh_r8_v1 + q_alpha 2.0, nothing else). Every edit is a textual
patch with an exact anchor (asserted to occur exactly the expected number of times), so the defaults run the parent's code
path unchanged. Ideas and option names: round8/IDEAS_TESTS.md.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

PARAMS_FULL = (", small_bonus=0.0, small_max=4, vol_pow=0.0, hl_lognorm=False, hl_sigma=0.4, settle_trunc=False, "
               "settle_lag=1.4, late_book=False, late_gamma=1.0, b2_front=1.0, b2_k=None, b3=False, b3_pnl_step=8000.0, "
               "b3_lo=0.5, b3_hi=2.0, b3_teams=23, b3_reach=0.3, b4=False, b4_from=60, b4_every=10, b4_min=3, b4_max=9, "
               "ev_cut=None, ev_pre=1, room_frac=None, room_base=True")
PARAMS_R7 = (", small_bonus=0.0, small_max=4, vol_pow=0.0, hl_lognorm=False, hl_sigma=0.4, b3=False, b3_pnl_step=8000.0, "
             "b3_lo=0.5, b3_hi=2.0, b3_teams=23, b3_reach=0.3")

INIT_COMMON = '''        # ---- E15 idea options (round8/IDEAS_TESTS.md, round8/strategies/make_ideas.py). All OFF by default = the parent bot.
        self.small_bonus = float(small_bonus); self.small_max = float(small_max)   # S1: extra currency per fill, size <= small_max
        self.vol_pow = float(vol_pow)          # S2: volume bonus x (notional / interval median notional) ** vol_pow
        self.hl_lognorm = bool(hl_lognorm); self.hl_sigma = float(hl_sigma)   # S4: E[0.5 ** (t / HL)], HL lognormal
        self.b3 = bool(b3); self.b3_pnl_step = float(b3_pnl_step); self.b3_lo = float(b3_lo); self.b3_hi = float(b3_hi)
        self.b3_teams = int(b3_teams); self.b3_reach = float(b3_reach); self.m_ord = 1.0; self.m_vol = 1.0   # B3
        self.b3_log = []
'''
INIT_FULL_EXTRA = '''        self.settle_trunc = bool(settle_trunc); self.settle_lag = float(settle_lag)   # S6: horizon cut at settlement
        self.late_book = bool(late_book); self.late_gamma = float(late_gamma)         # B1: book to the end, late gamma
        self.b2_front = float(b2_front); self.b2_k = None if b2_k is None else float(b2_k)   # B2: book split
        self.b4 = bool(b4); self.b4_from = int(b4_from); self.b4_every = int(b4_every)    # B4: learn the horizon
        self.b4_min = int(b4_min); self.b4_max = int(b4_max); self.b4_S = None; self.b4_n = None; self.b4_rec = {}
        self.b4_log = []
        self.ev_cut = None if ev_cut is None else float(ev_cut); self.ev_pre = int(ev_pre); self.ev_mask = None   # B6
        self._tr = None
        # S7: keep limit room for customer flow: the book and the intra-interval trades may use only room_frac of each
        # interval limit (base products only if room_base); quotes keep the full worst-case cap
        self.room_frac = None if room_frac is None else float(room_frac); self.room_base = bool(room_base)
'''

METHODS_COMMON = '''
    # ---------------------------------------------------------------------------------------------------- E15 ideas
    def _q_init(self, n):
        """S4: a lognormal half-life (sigma hl_sigma, mean = the published one, as rfq/engine.py draws it per trade) makes
        the expected remaining impact E[0.5 ** (t / HL)], slower than 0.5 ** (t / mean). Gauss-Hermite nodes: one
        exponential state per node; I = weights @ states is that expectation for every impact, whatever its age."""
        u, w = np.polynomial.hermite.hermgauss(9)
        s = self.hl_sigma
        x = np.exp(s * math.sqrt(2.0) * u - s * s / 2.0)
        self.q_w = w / w.sum()
        self.q_hl = self.hl[None, :] * x[:, None]
        self.Iq = np.zeros((len(u), n))
        self.Rq = np.zeros((len(u), n))

    def _q_decay(self, cur, Q, dt):
        """Decay `cur` (I or Rv) by dt seconds under S4; adds made to it since the last decay go to every node."""
        Q += (cur - self.q_w @ Q)[None, :]
        Q *= 0.5 ** (dt / self.q_hl)
        return self.q_w @ Q

    def _bonus_x(self, qty, notional):
        """S1 / S2 / B3 bonus (bps of notional; the parent's formula when all are off)."""
        vb = self.flow_bonus_bps / self.tilt
        if self.b3:
            vb = vb * self.m_vol
        if self.vol_pow:
            med = float(np.median(notional)) if len(notional) else 1.0
            vb = vb * (notional / max(med, 1e-9)) ** self.vol_pow
        ob = self.tilt * self.order_bonus * (self.m_ord if self.b3 else 1.0)
        if self.small_bonus:
            ob = ob + self.small_bonus * (qty <= self.small_max)
        return self.lam * (vb + ob / notional * 1e4)

    def _adapt_b3(self, k, pnl):
        """B3: points-optimal flow emphasis. From every result's winner (self.riv: fills, notional, flow value per rival)
        project the session-end orders and notional of us and of every plausibly eligible rival, find our dense rank in
        each flow ranking and the points one place up (or kept against the rival just below) are worth under the
        quadratic rule (weight P/2 each, in units of the PnL ranking's P), and what closing that gap would cost at our
        current flow price. Compare with what the same money is worth in the PnL ranking (one place ~ b3_pnl_step of
        PnL, worth ~8.5 % of P near the top). m_ord / m_vol scale the order and volume bonuses towards that ratio."""
        n_int = self.n_intervals or 400
        if k < self.adapt_from or not self.riv or self.my_fills <= 0:
            return
        N = float(self.b3_teams)
        grow = n_int / max(k, 1.0)                       # everyone keeps their pace: counts scale to the session end
        other = max(0.0, pnl - self.flow_pnl)            # as _adapt: a rival counts if its flow loss fits kappa x this
        elig = [(nf, nn) for nf, nn, fv in self.riv.values() if fv + self.kappa * other > 0]
        cost = max(1e-9, -self.flow_pnl)                 # what our flow has cost so far (expected value of the fills)
        rho_pnl = ((N / N) ** 2 - ((N - 1) / N) ** 2) / self.b3_pnl_step     # PnL points per currency, near the top

        def rho(mine, others, unit_cost):
            above = sorted({x for x in others if x > mine})
            below = sorted({x for x in others if x <= mine}, reverse=True)
            r = len(above)
            val = 0.0
            if above:
                gap = (above[0] - mine) * grow
                if gap <= self.b3_reach * mine * grow:
                    up = 0.5 * (((N - r + 1) / N) ** 2 - ((N - r) / N) ** 2)
                    val = max(val, up / max(gap * unit_cost, 1e-9))
            if below:
                gap = (mine - below[0]) * grow
                if gap <= self.b3_reach * mine * grow:
                    dn = 0.5 * (((N - r) / N) ** 2 - ((N - r - 1) / N) ** 2)
                    val = max(val, dn / max(gap * unit_cost, 1e-9))
            return val

        r_o = rho(self.my_fills, [e[0] for e in elig], cost / self.my_fills)
        r_v = rho(self.my_notional, [e[1] for e in elig], cost / max(self.my_notional, 1e-9))
        t_o = min(self.b3_hi, max(self.b3_lo, r_o / rho_pnl))
        t_v = min(self.b3_hi, max(self.b3_lo, r_v / rho_pnl))
        self.m_ord = 0.9 * self.m_ord + 0.1 * t_o
        self.m_vol = 0.9 * self.m_vol + 0.1 * t_v
        self.tilt = 1.0
        if getattr(self, "trace", False):
            self.b3_log.append((k, self.m_ord, self.m_vol, r_o / rho_pnl, r_v / rho_pnl))
'''

METHODS_FULL = '''
    def _trunc(self, k):
        """S6 / B1: intervals of a customer's horizon still before settlement, from this interval's match (None = no cut).
        Settlement is on the fair 1 interval after the close, ~settle_lag intervals after the last match."""
        if not self.n_intervals:
            return None
        left = float(self.n_intervals) - k + self.settle_lag
        if self.settle_trunc or (self.late_book and left < self.h + 1):
            return max(0.0, left)
        return None

    def _gk(self):
        return self.gap_k if self.b2_k is None else self.b2_k

    def _ev_update(self, k, market):
        """B6: products whose settlement depends on a leg with an announced event window open (from ev_pre intervals
        before the window to its last interval): the book and the gap trades there are scaled by ev_cut."""
        try:
            evs = market.get("events") or []
            legs = np.zeros(len(self.legs), dtype=bool)
            lc = {p: j for j, p in enumerate(self.legs)}
            for e in evs:
                j = lc.get(e.get("product_id"))
                if j is None:
                    continue
                if int(e.get("first_interval", 0)) - self.ev_pre <= k <= int(e.get("last_interval", -1)):
                    legs[j] = True
            self.ev_mask = (self.W[:, legs] != 0).any(1) if legs.any() else None
        except Exception:
            self.ev_mask = None

    def _b4_update(self, k, fair, pi=None, sd=None, ci=None):
        """B4: learn the customer horizon. For every RFQ batch of the last b4_max intervals, accumulate the customer-weighted
        sign x (fair move over L intervals) / sd_p, for L = 1..b4_max. A pure-sign customer with horizon H gives a profile
        proportional to min(L, H): it rises to H, then stays flat. Least squares over H in [b4_min, b4_max] picks H."""
        try:
            Lm = self.b4_max
            if self.b4_S is None:
                self.b4_S = np.zeros(Lm + 1); self.b4_n = np.zeros(Lm + 1)
            if pi is not None and len(pi):
                w = np.array(self.cd)[ci] * sd / np.sqrt(np.maximum(self.var_p[pi], 1e-12))
                self.b4_rec[k] = (pi, w)
            for L in range(1, Lm + 1):
                rec = self.b4_rec.get(k - L); f0 = self.fair_open.get(k - L)
                if rec is None or f0 is None:
                    continue
                p_, w_ = rec
                self.b4_S[L] += float(w_ @ np.log(fair[p_] / f0[p_]))
                self.b4_n[L] += float(w_ @ w_)
            for kk in [kk for kk in self.b4_rec if kk < k - Lm]:
                del self.b4_rec[kk]
            if k >= self.b4_from and k % self.b4_every == 0 and (self.b4_n[1:] > 0).all():
                L = np.arange(1, Lm + 1, dtype=float)
                c = self.b4_S[1:] / self.b4_n[1:]
                wt = self.b4_n[1:] / L                      # the move's variance grows with L
                best, bh = None, self.h
                for H in range(self.b4_min, Lm + 1):
                    f = np.minimum(L, H)
                    a = float((wt * f * c).sum() / (wt * f * f).sum())
                    sse = float((wt * (c - a * f) ** 2).sum())
                    if a > 0 and (best is None or sse < best):
                        best, bh = sse, H
                self.b4_log.append((k, bh))
                self.h = int(bh)
        except Exception:
            self.failed += 1; self.last_error = traceback.format_exc()
'''


def sub(src, old, new, count=1):
    n = src.count(old)
    assert n == count, f"anchor found {n} times (want {count}): {old[:90]!r}"
    return src.replace(old, new)


def common(src, params, init, methods):
    # constructor signature: close of the __init__ argument list
    m = re.search(r"    def __init__\(self, .*?\):\n", src, re.S)
    sig = m.group(0)
    src = src.replace(sig, sig[:-3] + params + "):\n", 1)
    # init block right after the signature
    src = src.replace(sig[:-3] + params + "):\n", sig[:-3] + params + "):\n" + init, 1)
    # S4 decay of our own impact
    src = sub(src, "        if dt > 0:\n            self.I *= 0.5 ** (dt / self.hl)\n",
              "        if dt > 0:\n            if self.hl_lognorm:\n                self.I = self._q_decay(self.I, self.Iq, dt)\n"
              "            else:\n                self.I *= 0.5 ** (dt / self.hl)\n")
    # S1 / S2 / B3 bonus
    old = "        bonus = self.lam * (self.flow_bonus_bps / self.tilt + self.tilt * self.order_bonus / notional * 1e4)\n"
    src = sub(src, old, old + "        if self.small_bonus or self.vol_pow or self.b3:\n            bonus = self._bonus_x(qty, notional)\n")
    # B3 after the parent's controller
    old = "                self._adapt(k, float(pnl))\n"
    src = sub(src, old, old + "                if self.b3:\n                    self._adapt_b3(k, float(pnl))\n")
    # methods: before `def quote(`
    src = sub(src, "    def quote(self, orders, market, portfolio):\n", methods + "\n    def quote(self, orders, market, portfolio):\n")
    return src


def full(src):
    src = common(src, PARAMS_FULL, INIT_COMMON + INIT_FULL_EXTRA, METHODS_COMMON + METHODS_FULL)
    # S4 setup (after Rv exists) and rival-impact decay
    old = "        self.Rv = np.zeros(n)                      # RIVALS' outstanding impact in each screen price (log), tracked\n"
    src = sub(src, old, old + "        if self.hl_lognorm:\n            self._q_init(n)\n")
    src = sub(src, "                if dt > 0:\n                    self.Rv *= 0.5 ** (dt / self.hl)\n",
              "                if dt > 0:\n                    if self.hl_lognorm:\n                        self.Rv = self._q_decay(self.Rv, self.Rq, dt)\n"
              "                    else:\n                        self.Rv *= 0.5 ** (dt / self.hl)\n")
    # S6 / B1: truncated horizon in M_now (no bridge), the bridge sums and M (_post)
    src = sub(src, "        M_now = np.zeros(len(self.legs))\n        for a in range(h):\n            Aa = self.A.get(k - a)\n"
                   "            if Aa is not None:\n                M_now += Aa * (h - a) / h\n",
              "        M_now = np.zeros(len(self.legs))\n        tr = self._tr = self._trunc(k)\n        for a in range(h):\n"
              "            Aa = self.A.get(k - a)\n            if Aa is not None:\n"
              "                M_now += (Aa * (h - a) / h) if tr is None else (Aa * min(h - a, tr + 1.0) / h)\n")
    src = sub(src, "            mn += s\n            mp += s * ((h - 1 - a) / (h - a))\n",
              "            tr = self._tr\n            if tr is None:\n                mn += s\n                mp += s * ((h - 1 - a) / (h - a))\n"
              "            else:\n                mn += s * min(1.0, (tr + 1.0) / (h - a))\n                mp += s * (min(h - 1 - a, tr) / (h - a))\n")
    src = sub(src, "            if Aa is not None:\n                M += Aa * (h - 1 - a) / h\n",
              "            if Aa is not None:\n                M += (Aa * (h - 1 - a) / h) if self._tr is None else (Aa * min(h - 1 - a, self._tr) / h)\n")
    old = "        self.capL_s = cap * self.slong; self.capS_s = cap * self.sshort; self.capG_s = cap * self.g_slim\n"
    src = sub(src, old, old + "        if self.room_frac is not None:\n"
              "            sel = np.zeros(n, dtype=bool) if self.room_base else np.ones(n, dtype=bool)\n"
              "            if self.room_base:\n                sel[self.leg_idx] = True\n"
              "            self.capL_b = np.where(sel, np.minimum(self.capL_i, self.room_frac * self.ilong), self.capL_i)\n"
              "            self.capS_b = np.where(sel, np.minimum(self.capS_i, self.room_frac * self.ishort), self.capS_i)\n"
              "        else:\n            self.capL_b = self.capL_i; self.capS_b = self.capS_i\n")
    src = sub(src, "            capL, capS = self.capL_i, self.capS_i\n", "            capL, capS = self.capL_b, self.capS_b\n")
    old = "        capL = self.capL_i.tolist(); capS = self.capS_i.tolist(); capG = self.capG_i.tolist()\n"
    if src.count(old) == 1:                      # harsh_v1 family _gap (raj_v3's _gap reads the limits inline)
        src = sub(src, old, "        capL = self.capL_b.tolist(); capS = self.capS_b.tolist(); capG = self.capG_i.tolist()\n")
    else:
        src = sub(src, "            room = cap * self.ilong[i] - up[i] if s > 0 else cap * self.ishort[i] + dn[i]\n",
                  "            room = self.capL_b[i] - up[i] if s > 0 else self.capS_b[i] + dn[i]\n")
    # B4: keep fair_open etc. for b4_max intervals; learn after the scoring
    src = sub(src, "        lim = k - h - 1\n", "        lim = k - (max(h, self.b4_max) if self.b4 else h) - 1\n")
    old = "        if A is None:\n            A = np.zeros(len(self.legs))\n        self.A[k] = A\n"
    src = sub(src, old, "        if self.b4:\n            self._b4_update(k, fair, *((pi, sd, ci) if orders else (None, None, None)))\n"
              "        if self.ev_cut is not None:\n            self._ev_update(k, market)\n" + old)
    # B1 / B2 / B6 in the book
    src = sub(src, "        if left is not None and left < self.book_stop:\n            return []\n        if int(portfolio",
              "        if left is not None and left < self.book_stop and not self.late_book:\n            return []\n        if int(portfolio")
    src = sub(src, "        size = np.floor(self.liq * net / self.book_gamma)\n",
              "        gm = self.book_gamma\n        if self.late_book and left is not None and left < self.h:\n            gm = self.late_gamma\n"
              "        size = np.floor(self.liq * net / gm)\n"
              "        if self.b2_front != 1.0:\n            size = np.floor(size * self.b2_front)\n"
              "        if self.ev_cut is not None and self.ev_mask is not None:\n            size = np.where(self.ev_mask, np.floor(size * self.ev_cut), size)\n")
    # B2 / B6 in the intra-interval trades
    src = sub(src, "        size = np.floor(self.gap_k * self.liq * net)\n",
              "        size = np.floor(self._gk() * self.liq * net)\n"
              "        if self.ev_cut is not None and self.ev_mask is not None:\n            size = np.where(self.ev_mask, np.floor(size * self.ev_cut), size)\n")
    src = sub(src, "            if self.gap_k > 0 and self.book_k == self.k:\n", "            if self._gk() > 0 and self.book_k == self.k:\n")
    return src


def r7(src):
    src = common(src, PARAMS_R7, INIT_COMMON, METHODS_COMMON)
    old = "        self.I = np.zeros(n)"
    assert src.count(old) == 1
    i = src.index(old); j = src.index("\n", i) + 1
    src = src[:j] + "        if self.hl_lognorm:\n            self._q_init(n)\n" + src[j:]
    return src


def build(name, out, fn, note):
    src = (HERE / name).read_text()
    new = fn(src)
    new = new.replace('"""', '"""' + note + "\n\n", 1)
    (HERE / out).write_text(new)
    compile(new, out, "exec")
    print("wrote", out)


NOTE = ("E15 ideas build of {p} (round8/strategies/make_ideas.py; do not edit by hand). Every idea option is OFF by default "
        "and the defaults are {p} exactly. Options: round8/IDEAS_TESTS.md.")

if __name__ == "__main__":
    build("best_r8.py", "best_r8_ideas.py", full, NOTE.format(p="best_r8 (q_alpha=1.0: harsh_r8_v1)"))
    build("raj_r8_v3.py", "raj_r8_v3_ideas.py", full, NOTE.format(p="raj_r8_v3"))
    build("harsh_r8.py", "harsh_r8_ideas.py", r7, NOTE.format(p="harsh_r8"))
