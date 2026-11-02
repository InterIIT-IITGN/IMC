"""Synthetic price scenarios for the V5 research, on top of round4/sim/r4sim.py (train-fitted only).

Every scenario keeps r4sim's base legs (driftless random walks with train-fitted vols and customer impulses), its
customers, rand draws and engine. What changes is how the 170 formula products' exchange prices are made:

  kalp_total   r4sim unchanged: total-formula value + an independent AR(1) gap per product (phi 0.93)
  local        realistic: own formula on the direct parents' EXCHANGE prices + an independent AR(1) local residual
               (per-product phi and innovation sd from round4/v5/local_params.json, train rows only)
  gap_small    local, residual innovations x 0.4          gap_large   local, x 2
  fast         local, phi 0.85 for every product           slow        local, phi 0.98
  walk         local, no reversion during the session (random-walk residual); settlement still by the formula
  reveal       local, and each rand() term's actual draw is in the exchange price (the "gap" against rand-at-mean
               never closes; settlement agrees with the exchange)
  vol2         local, base vol x 2
  strong_cust  local, strong smart/dumb impact (0.30 of the per-interval sd)
  vol_limits   local, customers' hidden limits scaled by the product's per-interval vol instead of 0.05-0.25
  no_impact    local, smart / dumb customers have NO price impact (the flow forecast is worthless)

Seeds give identical prices / RFQs / draws whichever bots play (paired comparisons).
"""
import json
from pathlib import Path

import numpy as np

from round4.sim import r4sim as S
from round4.v5.fit_local import local_matrix

HERE = Path(__file__).resolve().parent
_LP = {}


def local_params():
    if not _LP:
        p = json.loads((HERE / "local_params.json").read_text())
        _LP.update({"phi": np.array(p["phi"]), "inn": np.array(p["inn"])})
        A, c = local_matrix()
        _LP["M"] = np.linalg.inv(np.eye(200) - A)       # p = M @ (base part + c + e)
        _LP["c"] = c
    return _LP


class LocalSynthPrices(S.SynthPrices):
    """r4sim.SynthPrices with the local-residual exchange structure."""

    def __init__(self, seed, intervals=S.INTERVALS, vol_mult=1.0, gap_mult=1.0, rand_mode="draw",
                 phi=None, walk=False, reveal=False):
        super().__init__(seed, intervals, vol_mult, gap_mult, rand_mode)
        lp = local_params()
        rng = np.random.default_rng(seed * 1_000_003 + 977)
        ph = lp["phi"] if phi is None else np.full(170, float(phi))
        # keep the stationary sd of the train fit when phi is overridden: inn' = sd * sqrt(1 - phi'^2)
        sd = lp["inn"] / np.sqrt(1 - lp["phi"] ** 2)
        inn = sd * np.sqrt(1 - ph ** 2) if phi is not None else lp["inn"].copy()
        inn = inn * gap_mult
        if walk:
            ph = np.ones(170)
        eps = rng.normal(size=(self.n, 170)) * inn
        e = np.zeros((self.n, 170))
        for t in range(1, self.n):
            e[t] = ph * e[t - 1] + eps[t]
        self.local = e
        self.offset = np.zeros(200)
        if reveal:
            for pid, draws in self.rands.items():
                lo_hi = S.RULE_TEXT[pid][2]
                self.offset[S.IDX[pid]] = sum(draws) - sum((lo + hi) / 2 for lo, hi in lo_hi)

    def _row(self, i):
        lp = local_params()
        i = min(i, self.n - 1)
        while len(self.rows) <= i:
            t = len(self.rows)
            self._off = self._off + self.slope[t]
            b = np.maximum(self.base[t] + self._off, 0.05 * self.base[t])
            v = lp["c"] + self.offset
            v = v.copy()
            v[:30] = b
            v[30:] += self.local[t]
            full = lp["M"] @ v
            full = np.maximum(full, 0.01)
            self.rows.append(dict(zip(S.PIDS, np.round(full, 4).tolist())))
        return self.rows[i]


SCENARIOS = {
    "kalp_total": {},
    "local": {"local": {}},
    "gap_small": {"local": {"gap_mult": 0.4}},
    "gap_large": {"local": {"gap_mult": 2.0}},
    "fast": {"local": {"phi": 0.85}},
    "slow": {"local": {"phi": 0.98}},
    "walk": {"local": {"walk": True}},
    "reveal": {"local": {"reveal": True}},
    "vol2": {"local": {"vol_mult": 2.0}},
    "strong_cust": {"local": {}, "customers": "strong"},
    "vol_limits": {"local": {}, "limit_mode": "vol"},
    "no_impact": {"local": {}, "customers": "clean"},
}


def run_session(bots, seed, scenario="local", intervals=100, detail=False, time_limit=1.0):
    """r4sim.run_session with the scenario's price model swapped in (same customers / engine / scoring stats)."""
    sc = SCENARIOS[scenario]
    kw = {"customers": sc.get("customers", "default"), "limit_mode": sc.get("limit_mode", "abs")}
    if "local" not in sc:
        return S.run_session(bots, seed=seed, intervals=intervals, source="synth", detail=detail,
                             time_limit=time_limit, **kw)
    lkw = dict(sc["local"])
    original = S.SynthPrices

    def factory(seed_, intervals_, vol_mult, gap_mult, rand):
        return LocalSynthPrices(seed_, intervals_, lkw.get("vol_mult", vol_mult), lkw.get("gap_mult", gap_mult), rand,
                                phi=lkw.get("phi"), walk=lkw.get("walk", False), reveal=lkw.get("reveal", False))
    S.SynthPrices = factory
    try:
        return S.run_session(bots, seed=seed, intervals=intervals, source="synth", detail=detail,
                             time_limit=time_limit, **kw)
    finally:
        S.SynthPrices = original
