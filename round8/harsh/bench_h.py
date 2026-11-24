"""arena8 bench with the live-like open (round8/agents/impact/bench_x.py) plus live-R8 settings the kit does not have.

    python -m round8.harsh.bench_h --bench @round8/harsh/vars_X.json --field r6like --gen r8train --sessions 12 \
        --intervals 400 --seed 70000 --workers 12 --quiet \
        --opts '{"order_mode": "session", "seat_map": {...}, "live_open": true, "hl_mult": 0.5}' --out round8/harsh/results/X.json

Extra opts (everything else as arena8 / bench_x):
    hl_mult   multiplies every product's impact_half_life, both the value published in market["products"] and the one the
              engine decays impact with (organisers, R8 live: "order impact half-life decreased to half" -> 0.5)
    liq_mult  multiplies every product's liquidity (published and walked), a robustness knob
Without them the run is bench_x bit for bit.
"""
import copy
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from round8 import arena8 as A  # noqa: E402
from round8.agents.impact import bench_x as BX  # noqa: E402  (patches A.job with the live-open job)

_ORIG_MAKE = A.make_session
_KCACHE = {}


def _scaled_kit(K, hl_mult, liq_mult):
    key = (id(K), K.name, hl_mult, liq_mult)
    if key in _KCACHE:
        return _KCACHE[key]
    K2 = copy.copy(K)
    K2.hl = np.asarray(K.hl, dtype=float) * hl_mult
    K2.liq = np.asarray(K.liq, dtype=float) * liq_mult
    specs = {}
    for p, s in K.specs.items():
        s2 = dict(s)
        if "impact_half_life" in s2:
            s2["impact_half_life"] = round(float(s2["impact_half_life"]) * hl_mult, 4)
        if "liquidity" in s2:
            s2["liquidity"] = round(float(s2["liquidity"]) * liq_mult, 4)
        specs[p] = s2
    K2.specs = specs
    _KCACHE[key] = K2
    return K2


def make_session_h(gen, n_int, seed, opts):
    K, S, roster = _ORIG_MAKE(gen, n_int, seed, opts)
    hm = float(opts.get("hl_mult", 1.0)); lm = float(opts.get("liq_mult", 1.0))
    if hm != 1.0 or lm != 1.0:
        K = _scaled_kit(K, hm, lm)
    return K, S, roster


A.make_session = make_session_h


def job_h(args):
    A.make_session = make_session_h
    return BX.job(args)


A.job = job_h

if __name__ == "__main__":
    A.main()
