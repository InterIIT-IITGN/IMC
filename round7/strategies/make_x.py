"""Experimental bot kalp_r7_x.py = kalp_r7_port.py (the final's settings) + switches tested after the R6 results
(round7/R6_RESULTS.md). Defaults reproduce the port exactly.      python round7/strategies/make_x.py

book_mode="incr": the row-0 book ADDS to the position every interval while the remaining expected move beats the fee and
the impact still outstanding (the port holds a fixed stock k(m - fee)/gamma and never adds once it is there).
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
s = (HERE / "kalp_r7_port.py").read_text(encoding="utf-8")


def rep(old, new, count=1):
    global s
    assert s.count(old) >= 1, old
    s = s.replace(old, new, count)


rep("                 hedge_mode=\"limits\",",
    "                 hedge_mode=\"limits\",\n"
    "                 # --- experimental (make_x.py): incremental book, target-aware quotes\n"
    "                 book_mode=\"target\", incr_gamma=None, incr_w=1.0, incr_cap=1.0, tq=0.0, tq_credit=0.0,")
rep("        self.hedge_mode = hedge_mode",
    "        self.hedge_mode = hedge_mode\n"
    "        self.book_mode = book_mode; self.incr_gamma = incr_gamma; self.incr_w = incr_w; self.incr_cap = incr_cap\n"
    "        self.tq = tq; self.tq_credit = tq_credit; self._tk_k = None; self._tk = None")
rep("    def _targets(self, k):", "    def _targets(self, k, pos=None):")
rep("        if not self.book_formula:\n            t = np.where(self.is_ind, t, 0.0)\n        return np.trunc(t)",
    "        if self.book_mode == \"incr\" and pos is not None:\n"
    "            if self._tk_k == k and self._tk is not None:\n"
    "                return self._tk\n"
    "            I = self.own_I * self.incr_w\n"
    "            eb = mp - I - self.fee; es = I - mp - self.fee\n"
    "            g = (self.incr_gamma or self.book_gamma) * (1.0 + self.crowd_w * self.crowd)\n"
    "            dq = np.where(eb > 0, self.liq * eb / g, np.where(es > 0, -self.liq * es / g, 0.0)) * self.book_scale\n"
    "            cl = self.incr_cap * self.book_frac * lim_l; cs = self.incr_cap * self.book_frac * lim_s\n"
    "            t = np.where(dq > 0, np.maximum(pos, np.minimum(pos + dq, cl)),\n"
    "                         np.where(dq < 0, np.minimum(pos, np.maximum(pos + dq, -cs)), pos))\n"
    "            if not self.book_formula:\n"
    "                t = np.where(self.is_ind, t, pos)\n"
    "            t = np.trunc(t)\n"
    "            self._tk_k = k; self._tk = t\n"
    "            return t\n"
    "        if not self.book_formula:\n            t = np.where(self.is_ind, t, 0.0)\n        return np.trunc(t)")
rep("        tgt = self._targets(k)\n        mp = self._mp_book\n        self.c_sign = np.sign(mp)\n        d = tgt - pos_f\n"
    "        buy = (tgt > 0) & (d >= self.book_min)\n        sell = (tgt < 0) & (d <= -self.book_min)",
    "        tgt = self._targets(k, pos_f)\n        mp = self._mp_book\n        self.c_sign = np.sign(mp)\n        d = tgt - pos_f\n"
    "        buy = (tgt > 0) & (d >= self.book_min)\n        sell = (tgt < 0) & (d <= -self.book_min)\n"
    "        if self.book_mode == \"incr\":\n            buy = d >= self.book_min; sell = d <= -self.book_min")
rep("        tgt = self._targets(k)\n        cand = np.arange(len(self.prods)) if self.book_formula else self.ind_rows",
    "        tgt = self._targets(k, pos.copy())\n        cand = np.arange(len(self.prods)) if self.book_formula else self.ind_rows")
rep("            if t > 0 and t - pos[i] >= self.book_min:\n                self._trade(trades, i, t - pos[i], pos, book=True, limit=lim)",
    "            if self.book_mode == \"incr\":\n"
    "                if abs(t - pos[i]) >= self.book_min:\n"
    "                    if lim is not None:\n"
    "                        lim = self.fair[i] * math.exp(a if t > pos[i] else -a)\n"
    "                    self._trade(trades, i, t - pos[i], pos, book=True, limit=lim)\n"
    "            elif t > 0 and t - pos[i] >= self.book_min:\n                self._trade(trades, i, t - pos[i], pos, book=True, limit=lim)")
(HERE / "kalp_r7_x.py").write_text(s, encoding="utf-8")
print("wrote kalp_r7_x.py")
