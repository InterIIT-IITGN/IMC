"""Build round9/strategies/kalp_r9_v1.py from raj_r9_v3.py (exact text patches, every anchor asserted once).

Quote-engine options. With the defaults kalp_r9_v1 behaves like raj_r9_v3 (grid -40, learner per customer, no alpha slope).
  grid_lo     deepest edge considered (bps of fair). raj_v3 stops at -40; the live R7 winners' median edge was -57 on size-2
              RFQs and about -100 on independent products, so those orders could not be won. Below -40 the grid steps by 4.
  rival_key   "cust": one clearing curve per customer (raj_v3). "class": one per customer class (smart / neutral / dumb by
              embedded accuracy) x notional bucket: live clearing edges depend on size far more than on who asks.
  edge_beta   rivals see the same RFQ signal, so their edge moves with our alpha. True: learn the slope b online and learn
              the clearing curve in the frame e + b x alpha.
  q_alpha, l2_cut            weight of our expected move in the quote value; refuse fills with a worse expected move
  order_val_max, flow_val_max  caps on the bonuses (the controller's lam reaches 20: without a cap it would pay any price)
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
src = (HERE / "raj_r9_v3.py").read_text(encoding="utf-8")


def rep(old, new, n=1):
    global src
    assert src.count(old) == n, (src.count(old), old)
    src = src.replace(old, new)


rep('cust_mix=False, mix_pi=0.9,', 'grid_lo=-40.0, rival_key="cust", edge_beta=False, beta_max=1.5, q_alpha=1.0, order_val_max=None, flow_val_max=None, l2_cut=None,\n                 cust_mix=False, mix_pi=0.9,')
rep('        self.gap_w = gap_w ', '''        # --- quote engine options (make_kalp.py)
        self.nc = max(0, int(round((GRID[0] - grid_lo) / 4.0)))      # coarse bins below GRID[0], 4 bps apart
        self.glo = float(GRID[0]) - 4.0 * self.nc
        self.grid = np.concatenate([self.glo + 4.0 * np.arange(self.nc), GRID])
        self.rival_key = rival_key; self._ks = None
        self.edge_beta = bool(edge_beta); self.beta_max = float(beta_max)
        self.q_alpha = float(q_alpha)          # weight of the expected move in a quote's value
        self.order_val_max = order_val_max     # caps on what one filled order (currency) / one unit of notional (bps) is worth
        self.flow_val_max = flow_val_max
        self.l2_cut = l2_cut                   # refuse RFQs whose expected move against us exceeds this (bps)
        self.eb = [0.0] * 5                    # weights, sums of alpha, edge, alpha^2, alpha x edge (winning rivals)
        self.b_edge = 0.0
        self.gap_w = gap_w ''')
rep('(self.accept_hi - GRID) / (self.accept_hi - self.accept_lo)', '(self.accept_hi - self.grid) / (self.accept_hi - self.accept_lo)')
rep('self._R = np.zeros((16, 2, len(GRID)))', 'self._R = np.zeros((16, 2, len(self.grid)))')
rep('self._PW = np.zeros((16, len(GRID)))', 'self._PW = np.zeros((16, len(self.grid)))')
rep('R = np.zeros((2 * j, 2, len(GRID)))', 'R = np.zeros((2 * j, 2, len(self.grid)))')
rep('PW = np.zeros((2 * j, len(GRID)))', 'PW = np.zeros((2 * j, len(self.grid)))')
rep('np.where((GRID >= -5) & (GRID <= 12), 1.0, 0.0)', 'np.where((self.grid >= -5) & (self.grid <= 12), 1.0, 0.0)')
rep('    def _rival(self, c):\n', '''    def _bin(self, e):
        """Grid bin of an edge (bps): 1 bp bins from GRID[0] up, 4 bp bins below."""
        if e >= _G0:
            r = round(e)
            return self.nc + (r if r < _G1 else _G1) - _G0
        return max(0, round((e - self.glo) / 4.0)) if self.nc else 0

    def _bins(self, e):
        r = np.minimum(np.rint(e), _G1) - _G0 + self.nc
        lo = np.maximum(0.0, np.rint((e - self.glo) / 4.0)) if self.nc else np.zeros_like(e)
        return np.where(e >= _G0, r, lo).astype(np.intp)

    def _keys(self, cs, notional):
        """Clearing-curve key of each RFQ."""
        if self.rival_key != "class":
            return cs
        b = np.searchsorted(_NBUCKETS, notional).tolist()
        ro = self.roster
        out = []
        for c, j in zip(cs, b):
            x = ro.get(c, 0.5)
            out.append((1 if x > 0.53 else (-1 if x < 0.47 else 0), j))
        return out

    def _learn_slope(self, alpha, e):
        """Regress the winning rival edge on our alpha (exponential memory, ~2,000 results); b_edge = -slope in [0, max]."""
        if not -100.0 < alpha < 100.0 or not -150.0 < e < 60.0:
            return
        s = self.eb; f = 0.9995
        s[0] = f * s[0] + 1.0; s[1] = f * s[1] + alpha; s[2] = f * s[2] + e
        s[3] = f * s[3] + alpha * alpha; s[4] = f * s[4] + alpha * e
        if s[0] > 200:
            v = s[3] - s[1] * s[1] / s[0]
            c = s[4] - s[1] * s[2] / s[0]
            if v > 0:
                self.b_edge = min(self.beta_max, max(0.0, -c / v)) * s[0] / (s[0] + 400.0)

    def _rival(self, c):
''')
rep('_SQ2PI = math.sqrt(2 / math.pi)', '_SQ2PI = math.sqrt(2 / math.pi)\n_NBUCKETS = np.array([200.0, 400.0, 800.0, 1600.0, 4000.0, 10000.0])   # RFQ notional buckets of the clearing curves')
# results: bins in the (possibly alpha-shifted) frame
rep('            px = result.get("price")\n            status = result.get("status")', '            sh = self.b_edge * alpha if self.edge_beta else 0.0\n            px = result.get("price")\n            status = result.get("status")')
rep('''                    r = round(mine)
                    censored[(_G0 if r < _G0 else (_G1 if r > _G1 else r)) - _G0] += 1.0''',
    '                    censored[self._bin(mine + sh)] += 1.0')
rep('''                r = round(e)
                exact[(_G0 if r < _G0 else (_G1 if r > _G1 else r)) - _G0] += 1.0''',
    '''                exact[self._bin(e + sh)] += 1.0
                if self.edge_beta:
                    self._learn_slope(alpha, e)''')
rep('censored[int(self.accept_lo - GRID[0])] += 1.0', 'censored[self._bin(self.accept_lo + sh)] += 1.0')
# quote value: alpha weight, capped bonuses, adverse cut
rep('        bonus = self.lam * (self.flow_bonus_bps / self.tilt + self.tilt * self.order_bonus / notional * 1e4)' + chr(10),
    """        fb = self.lam * self.flow_bonus_bps / self.tilt
        ob = self.lam * self.tilt * self.order_bonus
        if self.flow_val_max is not None:
            fb = min(fb, self.flow_val_max)
        if self.order_val_max is not None:
            ob = min(ob, self.order_val_max)
        bonus = fb + ob / notional * 1e4
""")
rep('        value = alpha + inventory + bonus' + chr(10),
    """        value = self.q_alpha * alpha + inventory + bonus
        if self.l2_cut is not None:
            value = np.where(alpha < -self.l2_cut, -1e6, value)
""")
# quote: keys instead of customers, the wider grid, the shifted curve
rep('        score = GRID[None, :] + value[:, None]\n        score *= self._p_win_rows(cs, m, rq)\n',
    '''        kr = self._ks
        if kr is None or kr[0] is not rq:              # keys of this interval's RFQs, computed once per parse
            kr = self._ks = (rq, self._keys(cs, notional))
        ks = kr[1]
        grid = self.grid
        score = grid[None, :] + value[:, None]
        pw = self._p_win_rows(ks, m, rq)
        if self.edge_beta and self.b_edge > 0.0:
            sh = np.clip(self.b_edge * alpha, -40.0, 40.0)
            pw = np.take_along_axis(pw, self._bins(grid[None, :] + sh[:, None]), axis=1)
        score *= pw
''')
rep('        edge = GRID[best]\n', '        edge = grid[best]\n')
rep('self._qrec = (self.k, oids, cs, pi, sd, f, alpha, notional, aj, mine)', 'self._qrec = (self.k, oids, ks, pi, sd, f, alpha, notional, aj, mine)')
assert 'GRID[None' not in src
(HERE / "kalp_r9_v1.py").write_text("# Built by make_kalp.py from raj_r9_v3.py; edit that script, not this file.\n" + src, encoding="utf-8")
print("written kalp_r9_v1.py")
