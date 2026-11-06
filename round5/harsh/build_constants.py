"""Embedded constants for the Harsh R5 bots, from TRAIN rows 0-1800 only (round4/DATA_POLICY.md split).
Writes round5/harsh/constants.py: RULES (settlement text), SIGB (base tick sd), GAPSD (resolved-gap sd per product)."""
import sys, numpy as np
sys.path.insert(0, '.')
from round5.sim.kit import load_kit, load_history
K = load_kit('r5'); X, q = load_history('r5')
TR = 1800
sdt = np.diff(X[:TR], axis=0).std(0)
gap = (X[:TR] - K.fair(X[:TR]))
gsd = gap.std(0)
rules = '\n'.join(f'{p}|{K.rules_text[p]}' for p in K.ids)
with open('round5/harsh/constants.py', 'w') as f:
    f.write('RULES = """\n' + rules + '\n"""\n')
    f.write('SIGB = %r\n' % {K.ids[i]: round(float(sdt[i]), 5) for i in K.base})
    f.write('GAPSD = %r\n' % {K.ids[i]: round(float(gsd[i]), 5) for i in K.formula})
print('ok', len(K.ids))
