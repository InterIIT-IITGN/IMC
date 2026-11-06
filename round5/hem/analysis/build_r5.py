"""Compile the R5 MODEL block of a bot from the public rules and TRAIN rows only (0..1800 of r5/r5_data.csv).

    python round5/hem/analysis/build_r5.py round5/hem/strategies/hem_v1.py

Writes, between '# BEGIN MODEL' and '# END MODEL': ids, nbase, weights (resolved to the 50 bases), constants (rand at its mean),
noise (exposure of each product to each primitive rand() draw, in sd units), sigma (base tick log-sd), phi and gap_var
(per-product AR(1) of the exchange-minus-formula gap, shrunk to the median), types (+1 smart, -1 dumb; customer_types.py).
"""
import csv
import itertools
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from round5.hem.sim import r5sim as S  # noqa: E402
from round5.hem.sim.customer_types import CUSTOMER_TYPES  # noqa: E402


def model():
    with open(S.DATA, newline="") as fh:
        rows = list(itertools.islice(csv.DictReader(fh), 1801))
    nb, n = S.NBASE, S.NPROD
    x = np.array([[float(r[k]) for k in S.PIDS] for r in rows])
    sig = np.diff(np.log(x[:, :nb]), axis=0).std(0)
    nshock = sum(len(r) for _, _, r in S.RULE_TEXT.values())
    noise = np.zeros((n, nshock))
    k = 0
    for p, (parents, _, draws) in S.RULE_TEXT.items():
        i = S.IDX[p]
        for parent, w in parents.items():
            noise[i] += w * noise[S.IDX[parent]]
        for lo, hi in draws:
            noise[i, k] = (hi - lo) / np.sqrt(12)
            k += 1
    gj = (x - x[:, :nb] @ S.W.T - S.CVEC)[:, nb:]
    phi = np.sum(gj[1:] * gj[:-1], axis=0) / np.sum(gj[:-1] ** 2, axis=0)
    phi = np.clip(.5 * phi + .5 * np.median(phi), .7, .98)
    inn = (gj[1:] - gj[:-1] * phi).std(0)
    r6 = lambda v: float(round(v, 8))
    return dict(ids=S.PIDS, nbase=nb,
                weights=[[(int(j), r6(w)) for j, w in enumerate(v) if w] for v in S.W],
                constants=[r6(v) for v in S.CVEC],
                noise=[[(int(j), r6(w)) for j, w in enumerate(v) if w] for v in noise],
                sigma=[r6(v) for v in sig], phi=[0.] * nb + [r6(v) for v in phi],
                gap_var=[.0001] * nb + [r6(v) for v in inn ** 2 / (1 - phi ** 2)],
                types={c: (1 if t == 'smart' else -1) for c, t in sorted(CUSTOMER_TYPES.items()) if t != 'normal'},
                fit_rows=[0, 1800])


if __name__ == '__main__':
    bot = Path(sys.argv[1])
    text = bot.read_text(encoding='utf-8')
    before, tail = text.split('# BEGIN MODEL\n')
    _, after = tail.split('# END MODEL\n')
    m = model()
    bot.write_text(before + '# BEGIN MODEL\nMODEL = ' + repr(m) + '\n# END MODEL\n' + after, encoding='utf-8')
    print(f"{bot}: {len(m['ids'])} products, {m['nbase']} bases, {len(m['noise'][-1]) and max(j for v in m['noise'] for j, _ in v) + 1} rand shocks, "
          f"phi median {np.median(m['phi'][m['nbase']:]):.3f}, types {m['types']}")
