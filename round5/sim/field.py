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


class BotField:
    """Field of per-team quoting models fitted on R4 (fit_rivals.py -> rivals_r4.json). Every rival team quotes every RFQ:
    through the exchange price with prob pi_j(x), giving away z_j = exp(mu_j(x) + sigma_j e) per unit; the best rival is the
    largest z. Same interface as Field (best(), teams, arb_ratio). `scale` multiplies every z; `pi_scale` the odds of quoting
    through; `exclude` drops teams (3089 = us). Features extrapolate in log price for R5's giant products, clipped at `lp_clip`."""
    def __init__(self, K, path=HERE / "rivals_r4.json", arb_path=HERE / "field_r4.json", scale=1.0, n_int=100,
                 exclude=("3089",), pi_scale=1.0, lp_range=(-1.6, 3.46)):
        d = json.loads(Path(path).read_text())
        keep = [i for i, t in enumerate(d["teams"]) if t not in exclude]
        self.teams = [d["teams"][i] for i in keep]
        self.th = np.array(d["theta"])[keep]; self.et = np.array(d["eta"])[keep]; self.sig = np.exp(np.array(d["log_sigma"])[keep])
        self.K, self.scale, self.n_int, self.pi_scale, self.lp_range = K, scale, n_int, pi_scale, lp_range
        a = json.loads(Path(arb_path).read_text())
        self.arb_ratio = {t: a["arb_ratio"].get(t, 0.5) for t in self.teams}

    def quotes(self, ref, qty, k, rng):
        lp_raw = np.log(ref) - 6.5
        lp = np.clip(lp_raw, *self.lp_range)          # R4 price range (21 to 21k); outside it: constant bps
        ls = np.log(qty / 4.0); ph = np.full_like(lp, k / float(self.n_int))
        X = np.stack([np.ones_like(lp), lp, lp * lp, ls, ph, ph * ph], 1)
        mu = X @ self.th.T
        logit = X @ self.et.T + np.log(self.pi_scale)
        pi = 1 / (1 + np.exp(-logit))
        z = np.exp(mu + self.sig * rng.standard_normal(mu.shape) + (lp_raw - lp)[:, None]) * self.scale
        z = np.where(rng.random(mu.shape) < pi, z, -np.inf)
        return z

    def best(self, ref, prod, qty, side, k, rng):
        z = self.quotes(ref, qty, k, rng)
        j = np.argmax(z, 1)
        zb = z[np.arange(len(ref)), j]
        ok = np.isfinite(zb)
        zb = np.where(ok, zb, 0.0)
        tick = self.K.tick[prod]
        raw = np.where(side > 0, ref - zb, ref + zb)
        price = np.where(side > 0, np.ceil(raw / tick - 1e-9) * tick, np.floor(raw / tick + 1e-9) * tick)
        price = np.maximum(price, tick)
        # nobody quoted through: the best rival sits at the exchange price + one tick behind
        price = np.where(ok, price, np.where(side > 0, ref + tick, np.maximum(tick, ref - tick)))
        sub = np.where(side > 0, ref - price, price - ref)
        teams = np.array(self.teams, dtype=object)[j]
        return price, teams, sub
