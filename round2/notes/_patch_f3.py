import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
def rep(old, new):
    global s
    assert old in s, old[:70]
    s = s.replace(old, new, 1)

rep(s[:s.index("Formula fair value")], '"""pts_f3: kalp_r2_v4 with a SHADOW VALUE PER FILL, to win customer volume and order points. ')
rep("See round2/explanations/kalp_r2_v4.md.", "See round2/notes/f3_allocation.md.")
rep("factor_hedge_band=None,\n",
    "factor_hedge_band=None,\n"
    "                 lam_o=0.0, lam_v=0.0, prod_w=None, size_w=None, neg_allow=None, bias_prod=None, bias_size=None,\n")
rep("        self.first_version = None\n",
    "        self.first_version = None\n"
    "        # points allocation. A fill is worth lam_o (PnL units per order won, the ORDERS ranking) plus lam_v per\n"
    "        # 1000 of notional (the VOLUME ranking); the price maximises P(win) x (q x edge + that bonus), so a fixed\n"
    "        # per-order bonus tightens small orders most. prod_w / size_w scale the bonus per product / size.\n"
    "        # neg_allow: edge per unit (x product vol) we may give up below the reservation price (None = floor only).\n"
    "        # bias_prod / bias_size: plain additive offsets in vol units after the price is chosen (+ wider, - tighter).\n"
    "        self.lam_o, self.lam_v = lam_o, lam_v\n"
    "        self.prod_w, self.size_w = dict(prod_w or {}), {int(k): v for k, v in (size_w or {}).items()}\n"
    "        self.neg_allow = neg_allow\n"
    "        self.bias_prod, self.bias_size = dict(bias_prod or {}), {int(k): v for k, v in (bias_size or {}).items()}\n")
a = s.index("    def _best_price(self")
b = s.index("    def quote(self, orders, market, portfolio):")
new = '''    def _best_price(self, o, r, floor_edge, mid, fair, tick):
        """Price maximising P(win) x (q x edge + fill bonus) for one RFQ, in our-favour sign convention.
        Returns (price, value per unit, P(win))."""
        k = o["product_id"]
        q = int(o["quantity"])
        v = self.vol(k)
        sgn = 1 if o["side"] == "BUY" else -1
        ts, ss, frame = self._rival_model(k, q)
        ref = mid if frame == "mid" else fair
        w = self.prod_w.get(k, 1.0) * self.size_w.get(q, 1.0)
        bonus = w * (self.lam_o + self.lam_v * q * mid / 1000.0)
        lo = floor_edge if self.neg_allow is None else -self.neg_allow * v
        cands = {r + sgn * lo}
        for t in ts:
            cands.add(ref + sgn * t * v - sgn * tick)          # one tick better than that rival level
        for i in range(1, 10):                                 # points on the hidden-limit curve
            cands.add(mid + sgn * (self.h_lo + (self.h_hi - self.h_lo) * i / 10))

        def win(p):
            x = sgn * (p - ref) / v
            idx = bisect_right(ts, x + 1e-12) - 1
            beat = ss[idx] if idx >= 0 else 1.0                # P(best rival worse than x)
            return beat * self._p_hidden(sgn * (p - mid))

        best, best_val, best_pw = None, 0.0, 0.0
        for p in cands:
            e = sgn * (p - r)
            if e < lo - 1e-12:
                continue
            pw = win(p)
            val = pw * (q * e + bonus)
            if val > best_val:
                best, best_val, best_pw = p, val, pw
        if best is None:
            return None, 0.0, 0.0
        shift = self.bias_prod.get(k, 0.0) + self.bias_size.get(q, 0.0)
        if shift:
            p2 = best + sgn * shift * v
            if sgn * (p2 - r) < lo - 1e-12:
                p2 = r + sgn * lo
            best, best_pw = p2, win(p2)
            best_val = best_pw * (q * sgn * (best - r) + bonus)
            if best_val <= 0:
                best_val = 1e-6 * q
        return best, best_val / q, best_pw

'''
s = s[:a] + new + s[b:]
open(p, "w", encoding="utf-8").write(s)
print("patched")
