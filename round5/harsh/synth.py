"""Synthetic R5 sessions with CAUSAL customer impact (live spec: 150 RFQs/interval, 100 intervals).

Prices: base random walks (train tick sd) + impact drift; formula products = one-level rule on the other exchange
prices + own AR(1) noise (train phi / innovation, as round5/sim/market.SynthPrices).
Customers: 12 ids, uniform products/sizes/sides. Smart ids push every base leg of the product the customer's way by
imp(size) x leg tick sd x sign(weight), linearly over `life` ticks from the interval start; dumb ids the other way.
`strength` scales the impact; `types` can be permuted (robustness: the bot must learn them online).
All parameters come from train rows 0-1800 (round5/harsh/flow_fit.py) or are stress knobs."""
import sys
import numpy as np
sys.path.insert(0, '.')
from round5.sim.kit import load_kit
from round5.sim import market as M

IDS = ['BL2Y', 'EK6B', 'JH4X', 'LR8E', 'MW1V', 'PG1H', 'QS3Z', 'TC8R', 'UD5M', 'VN9G', 'XF7A', 'YK3S']
TYPES = {'TC8R': 1, 'BL2Y': 1, 'PG1H': 1, 'YK3S': -1, 'VN9G': -1, 'MW1V': -1}
IMP = {2.0: 0.05, 4.0: 0.17, 10.0: 0.35}


def make(seed, n_int=100, per=150, strength=1.0, life=20, gap_mult=1.0, types=None, close_ticks=4, perm=False):
    K = load_kit('r5')
    p = M.load(M.HERE / 'synth_r5.json')
    rng = np.random.default_rng(seed)
    T = n_int * 10 + close_ticks + 1
    types = dict(types or TYPES)
    if perm:
        vals = [types.get(c, 0) for c in IDS]; rng.shuffle(vals); types = dict(zip(IDS, vals))
    B = K.base; nb = len(B)
    sdb = np.array(p['base_sd'])[B] if len(p['base_sd']) == K.n else np.array(p['base_sd'])
    S = np.sign(K.W)
    rfqs = {}
    drift = np.zeros((T, nb))
    for k in range(1, n_int + 1):
        cust = np.array(IDS)[rng.integers(0, len(IDS), per)]
        prod = rng.integers(0, K.n, per)
        qty = np.array([2.0, 4.0, 10.0])[rng.integers(0, 3, per)]
        side = np.where(rng.random(per) < 0.5, 1, -1)
        rfqs[k] = (cust, prod, side, qty)
        w = np.array([types.get(c, 0) * IMP[q] for c, q in zip(cust, qty)]) * side * strength
        v = (w[:, None] * S[prod]).sum(0) * sdb          # total move per base over the impact life
        t0 = (k - 1) * 10
        t1 = min(T, t0 + life)
        drift[t0 + 1:t1 + 1] += v / life                 # moves from row t0 -> t0+1 onward
    steps = rng.standard_normal((T - 1, nb)) * sdb + drift[1:]
    X = np.zeros((T, K.n))
    s0 = np.array(p['start'])
    X[0, B] = s0[B]
    X[1:, B] = s0[B] + np.cumsum(steps, axis=0)
    X[:, B] = np.maximum(X[:, B], 0.2 * s0[B])
    phi = np.array(p['phi']); innov = np.array(p['innov']) * gap_mult
    nf = len(K.formula)
    e = np.zeros((T, nf)); e[0] = rng.standard_normal(nf) * innov / np.sqrt(1 - phi ** 2)
    z = rng.standard_normal((T, nf)) * innov
    for t in range(1, T):
        e[t] = phi * e[t - 1] + z[t]
    E = np.zeros((T, K.n)); E[:, K.formula] = e
    mid = K.own_rand @ K.rand_mid
    for i in K.order:
        X[:, i] = X @ K.L[i] + K.c1[i] + mid[i] + E[:, i]
    return K, X, rfqs
