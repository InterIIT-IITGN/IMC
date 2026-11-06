"""Rival field calibrated on the R4 live logs (field_r4.json, built by calibrate_field.py).

Field.best(ref, prod, qty, side, k, rng) -> (best rival price, winning rival team, subsidy per unit) for every RFQ of an
interval. The best rival subsidy (bps of the exchange price, through the price in the customer's favour) is drawn from the
R4 empirical quantiles of its cell (product price bin x size x interval phase) and multiplied by `scale`; the winning team
is drawn from the R4 win shares of the price bin.

refarb(K, X, ...) is a vectorised bang-bang gap arb (the R4 top cluster's strategy): it gives each rival's exchange PnL as
arb_ratio[team] x refarb(session), so rivals' PnL moves with the session's gap opportunities like ours.
"""
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


class Field:
    def __init__(self, K, path=HERE / "field_r4.json", scale=1.0, n_int=100, phase_shift=0):
        d = json.loads(Path(path).read_text())
        self.K, self.scale, self.n_int = K, scale, n_int
        self.edges = np.array(d["price_edges"]); self.phases = np.array(d["phases"])
        self.Q = np.array(d["quantiles"])
        nb, ns, nph = len(self.edges) + 1, 3, len(self.phases) - 1
        self.table = np.zeros((nb, ns, nph, len(self.Q)))
        size_ix = {2: 0, 4: 1, 10: 2}
        for key, q in d["cells"].items():
            b, s, p = key.split("|")
            self.table[int(b), size_ix[int(s)], int(p)] = q
        self.teams = [str(t) for t in d["teams"]]
        self.share = {}
        for b in range(nb):
            sh = d["share"].get(str(b), {})
            t = [x for x in self.teams if x in sh]
            w = np.array([sh[x] for x in t]); self.share[b] = (t, w / w.sum())
        self.arb_ratio = {t: d["arb_ratio"][t] for t in self.teams}
        self.d = d

    def best(self, ref, prod, qty, side, k, rng):
        lp = np.log(ref)
        b = np.digitize(lp, self.edges)
        s = np.where(qty <= 2, 0, np.where(qty <= 4, 1, 2))
        kk = k * 100.0 / self.n_int
        ph = int(np.digitize([kk], self.phases[1:-1])[0])
        u = rng.random(len(ref)) * (len(self.Q) - 1)
        lo = np.floor(u).astype(int); fr = u - lo; hi = np.minimum(lo + 1, len(self.Q) - 1)
        tab = self.table[b, s, ph]
        bps = tab[np.arange(len(ref)), lo] * (1 - fr) + tab[np.arange(len(ref)), hi] * fr
        # subsidy per unit given to the customer (positive = better than the exchange price for the customer)
        z = bps * ref / 1e4 * self.scale     # calibrate_field stores bps > 0 for prices given away
        tick = self.K.tick[prod]
        raw = np.where(side > 0, ref - z, ref + z)
        price = np.where(side > 0, np.ceil(raw / tick - 1e-9) * tick, np.floor(raw / tick + 1e-9) * tick)
        price = np.maximum(price, tick)
        sub = np.where(side > 0, ref - price, price - ref)
        teams = np.empty(len(ref), dtype=object)
        for bb in np.unique(b):
            m = b == bb
            t, w = self.share[int(bb)]
            teams[m] = rng.choice(t, size=int(m.sum()), p=w)
        return price, teams, sub


def refarb(K, X, n_int, close_ticks=4, draws=None, a=1.0, b=0.0, sd=None, size=1.0):
    """PnL of a bang-bang arb on path X: hold -sign(gap) x limit when |gap| > a*fee + b*sd (keep otherwise);
    during-session limits until the closing rows, end limits in them; settle at the draws."""
    T = n_int * 10 + close_ticks
    X = X[:T]
    F = K.formula
    gap = (X - K.fair(X))[:, F]
    th = a * K.fee[F] + (b * sd[F] if sd is not None else 0.0)
    L = np.minimum(K.int_long[F], K.int_short[F]) * size
    Le = np.minimum(K.end_long[F], K.end_short[F])
    pos = np.zeros((T, len(F)))
    s = np.zeros(len(F))
    for t in range(T):
        s = np.where(gap[t] > th, -1.0, np.where(gap[t] < -th, 1.0, s))
        lim = L if t < n_int * 10 else Le
        pos[t] = np.round(s * np.minimum(lim, L))
    d = np.diff(np.vstack([np.zeros(len(F)), pos]), axis=0)
    px = X[:, F]
    cash = -(d * px).sum() - (np.abs(d) * K.fee[F]).sum()
    S = K.settle(X[-1], draws if draws is not None else K.rand_mid)
    return float(cash + pos[-1] @ S[F]), float(np.abs(d).sum())
