"""Generate round2/candidates/pts_f2_00_base.py from kalp_r2_v4.py: v4 + aggression knobs.

Knobs (all default to v4 behaviour):
  win_bonus   value of winning an RFQ per unit, in vol-scaled price units (A units x product vol):
              each RFQ maximises (edge + win_bonus*vol) * P(win)^theta   (>0: tighter quotes)
  theta       exponent on P(win) in that objective (>1: tighter)
  target_pw   if set: quantile mode, pick the most dealer-favourable price whose modelled P(win) >= target_pw
  wt_target   if set: closed-loop win-rate control per product (integral controller on the win_bonus)
  wt_gain     controller gain (bonus change per unit of win-rate error per RFQ batch)
  bonus_max   clip of the controller bonus
  min_edge    floor edge (per unit, vol units); may be negative
"""
import sys

src = open("round2/strategies/kalp_r2_v4.py", encoding="utf-8").read()


def rep(old, new, count=1):
    global src
    assert old in src, old[:70]
    src = src.replace(old, new, count)


rep(src[:src.index("from bisect")],
    '"""pts_f2_00_base: kalp_r2_v4 + aggression knobs for competition points (see round2/notes/f2_aggression.md).\n\n'
    'win_bonus / theta / target_pw / wt_target change how tightly each RFQ is priced; defaults = v4.\n"""\n')
rep("                 factor_hedge_band=None,\n",
    "                 factor_hedge_band=None,\n"
    "                 win_bonus=0.0, theta=1.0, target_pw=None, wt_target=None, wt_gain=0.02, bonus_max=0.5,\n")
rep("        self.first_version = None\n\n        self.hist = {}",
    "        self.first_version = None\n"
    "        self.win_bonus, self.theta, self.target_pw = win_bonus, theta, target_pw\n"
    "        self.wt_target, self.wt_gain, self.bonus_max = wt_target, wt_gain, bonus_max\n"
    "        self.bonus = {k: win_bonus for k in W}           # per product; moved by the win-rate controller\n"
    "        self.wr = {k: [0.0, 0.0] for k in W}             # per product: quoted, won (this interval)\n"
    "        self.quoted_oid = set()\n\n        self.hist = {}")
# win-rate bookkeeping at result time
rep("""            if expired:
                self.stats["expired"] += 1
            elif result.get("traded"):""", """            if o is not None and oid in self.quoted_oid:
                w = self.wr[o["product_id"]]
                w[0] += 1.0
                w[1] += 1.0 if result.get("traded") else 0.0
            if expired:
                self.stats["expired"] += 1
            elif result.get("traded"):""")
# objective
rep("""        best, best_ev, best_pw = None, 0.0, 0.0
        for p in cands:
            e = sgn * (p - r)
            if e < floor_edge - 1e-12:
                continue
            x = sgn * (p - ref) / v
            idx = bisect_right(ts, x + 1e-12) - 1
            beat = ss[idx] if idx >= 0 else 1.0                # P(best rival worse than x)
            pw = beat * self._p_hidden(sgn * (p - mid))
            ev = e * pw
            if ev > best_ev:
                best, best_ev, best_pw = p, ev, pw
        return best, best_ev, best_pw""", """        best, best_ev, best_pw = None, 0.0, 0.0
        bonus = self.bonus[k] * v
        best_e = -1e18
        for p in cands:
            e = sgn * (p - r)
            if e < floor_edge - 1e-12:
                continue
            x = sgn * (p - ref) / v
            idx = bisect_right(ts, x + 1e-12) - 1
            beat = ss[idx] if idx >= 0 else 1.0                # P(best rival worse than x)
            pw = beat * self._p_hidden(sgn * (p - mid))
            if self.target_pw is not None:                     # quantile mode
                if pw >= self.target_pw and e > best_e:
                    best, best_e, best_pw = p, e, pw
                    best_ev = max((e + bonus) * pw, 1e-9)
                continue
            ev = (e + bonus) * (pw ** self.theta)
            if ev > best_ev:
                best, best_ev, best_pw = p, ev, pw
        return best, best_ev, best_pw""")
# remember which orders we quoted + controller update, once per new interval
rep("""        for oid, price in quotes.items():
            if price is not None:
                self.my_quote[oid] = price
        return quotes""", """        for oid, price in quotes.items():
            if price is not None:
                self.my_quote[oid] = price
                self.quoted_oid.add(oid)
        return quotes""")
rep("""        self.interval = iv
        self.cur_ids = [o["order_id"] for o in orders]""", """        self.interval = iv
        if self.wt_target is not None:
            for k, w in self.wr.items():
                if w[0] >= 2:
                    err = self.wt_target - w[1] / w[0]
                    self.bonus[k] = min(self.bonus_max, max(-self.bonus_max, self.bonus[k] + self.wt_gain * err * min(w[0], 10) / 10))
                    self.wr[k] = [0.0, 0.0]
        if len(self.quoted_oid) > 2000:
            self.quoted_oid = set(list(self.quoted_oid)[-600:])
        self.cur_ids = [o["order_id"] for o in orders]""")
open("round2/candidates/pts_f2_00_base.py", "w", encoding="utf-8").write(src)
print("written", len(src))
