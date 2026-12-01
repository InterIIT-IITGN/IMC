from pathlib import Path

root = Path(__file__).resolve().parents[2]
src = root / 'round9/final_submission/3089_round9.py'
out = root / 'round9/hem/hem_r9_v1.py'
s = src.read_text(encoding='utf-8')
patches = [
    ('bridge=True, cust_lag=0, mix_clip=False, mix_min_prec=0.0, mix_mode="center", trace=False):',
     'bridge=True, cust_lag=0, mix_clip=False, mix_min_prec=0.0, mix_mode="center", trace=False,\n                 group_relief_bps=3.0, group_relief_start=0.75, group_relief_cost_cap=1.0,\n                 group_relief_alpha_floor=-5.0):'),
    ('        self.skew_bps = skew_bps               # value of using up / freeing a product\'s whole limit\n',
     '        self.skew_bps = skew_bps               # baseline product-inventory value\n'
     '        self.group_relief_bps = max(0.0, float(group_relief_bps))\n'
     '        self.group_relief_start = min(0.99, max(0.0, float(group_relief_start)))\n'
     '        self.group_relief_cost_cap = max(0.0, float(group_relief_cost_cap))\n'
     '        self.group_relief_alpha_floor = min(-1e-9, float(group_relief_alpha_floor))\n'),
    ('    def _quote(self, orders, market, portfolio):\n',
     '''    def _group_relief_value(self, pi, d, alpha, notional, pos, closing):
        """Extra quote value in bps, only for actual relief of a pressured group.

        This is a capped heuristic, not a hedge-cost estimate. Only current
        positions count; existing in-flight and worst-case checks are unchanged.
        The baseline already prices alpha, so it is used only as a veto here.
        """
        import numpy as np
        result = np.zeros(len(pi), dtype=float)
        if not self.ng or self.group_relief_bps <= 0 or self.group_relief_cost_cap <= 0:
            return result
        gp, _ = self._gsum(pos, pos)
        limits = self.g_slim if closing else self.g_ilim
        start = self.group_relief_start
        floor = self.group_relief_alpha_floor
        for j, (i, delta) in enumerate(zip(pi.tolist(), d.tolist())):
            if alpha[j] <= floor or notional[j] <= 0:
                continue
            best = 0.0
            for g, w in self.g_of[i]:
                lim = limits[g]
                if lim <= 0 or not np.isfinite(lim):
                    continue
                before = abs(gp[g]); change = w * delta
                if change == 0:
                    continue
                relief = max(0.0, before - abs(gp[g] + change)) / abs(change)
                pressure = min(1.0, max(0.0, (before / lim - start) / (1.0 - start)))
                best = max(best, pressure * relief)
            if best > 0:
                # The signal is already priced in alpha: this only fades the
                # reward as an inventory-reducing fill opposes that signal.
                confidence = min(1.0, max(0.0, (alpha[j] - floor) / -floor))
                result[j] = min(self.group_relief_bps * best * confidence,
                                self.group_relief_cost_cap * 1e4 / notional[j])
        return result

    def _quote(self, orders, market, portfolio):
'''),
    ('        value = alpha + inventory + bonus\n',
     '''        value = alpha + inventory + bonus
        if self.group_relief_bps > 0 and self.group_relief_cost_cap > 0:
            near_close = self.n_intervals is not None and self.n_intervals - kq < self.end_intervals
            value = value + self._group_relief_value(pi, d, alpha, notional, pos, near_close)
''')]
for old, new in patches:
    if s.count(old) != 1:
        raise RuntimeError(f'expected exactly one match: {old[:100]!r}, found {s.count(old)}')
    s = s.replace(old, new, 1)
s = '# Experimental group-relief variant of the unchanged R9 team submission. See round9/hem/README.md.\n' + s
out.write_text(s, encoding='utf-8')
print('Wrote', out)
