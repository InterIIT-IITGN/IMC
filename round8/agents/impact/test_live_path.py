"""Unit test of impact_bot's rival tracker on the LIVE path (markets with closes_at), which the simulator never runs.

    python -m round8.agents.impact.test_live_path

A fake clock drives time.time() in the bot module. Sequence: boundary market (om) -> our book in flight -> a rival
batch while ours is in flight (skipped) -> our ack -> a view in the first tick slot (attributed: rivals' + our
impact separated) -> a tick (every price moves: clock, decay) -> a small rival hedge mid-interval (pattern test) -> a
tick merged with a rival trade (not attributed) -> late view in slot 0 of a new interval after a skipped tick.
"""
import importlib.util
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from r8 import r8_exchange as X  # noqa: E402

spec = importlib.util.spec_from_file_location("impact_bot_test", str(ROOT / "round8/agents/impact/impact_bot.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class Clock:
    t = 1.0e9

    @classmethod
    def time(cls):
        return cls.t

    @staticmethod
    def perf_counter():
        import time as _t
        return _t.perf_counter()


mod.time = Clock
ids = list(X.PRODUCT_SPECS)
products = {p: {**X.PRODUCT_SPECS[p], "product_id": p} for p in ids}
rng = np.random.default_rng(1)
P = 100.0 * np.exp(rng.normal(0, 0.3, len(ids)))
P = np.round(P, 2)


def mk(prices, k, ver, closes_at, closing=False):
    return {"type": "market", "interval_id": k, "price_version": ver, "prices": dict(zip(ids, prices.tolist())),
            "closing": closing, "active_orders": [], "products": products, "events": [], "groups": X.PRODUCT_GROUPS,
            "round": {"NUM_INTERVALS": 400, "MAX_BREACHES": 10}, "interval_seconds": 5.0, "closes_at": closes_at}


d = mod.Dealer(rival_track=True)
t0 = 1.0e9
Clock.t = t0
d.on_market(mk(P, 1, 1, t0 + 5.0), {"positions": {}, "cash": 0.0})          # setup (no observation yet)
assert d.ready
li = d.leg_idx


def tick(P, sd=0.003):
    return np.round(P * np.exp(rng.normal(0, sd, len(P))), 2)


# interval 2: boundary market
P1 = tick(P)
Clock.t = t0 + 5.01
d.on_market(mk(P1, 2, 11, t0 + 10.0), {"positions": {}, "cash": 0.0})
n0 = list(d.rv_n)
d._rv_inflight = 1                                                           # pretend our book went out
# a rival batch lands while ours is in flight: skipped
P2 = P1.copy(); P2[[0, 1, 60]] = np.round(P2[[0, 1, 60]] * math.exp(0.002), 2)
Clock.t = t0 + 5.05
d._observe(mk(P2, 2, 12, t0 + 10.0))
assert d.rv_n[2] == n0[2] + 1, d.rv_n
# our ack: we bought product 5, price 1 bp... use the published before/after
before, after = P2[5], np.round(P2[5] * math.exp(0.0015), 2)
P3 = P2.copy(); P3[5] = after
d.on_ack({"type": "ack", "status": "accepted", "executions": [
    {"product_id": ids[5], "quantity": 10, "side": "BUY", "price_before": float(before), "price_after": float(after)}]})
assert d._rv_inflight == 0
# first-slot view after the ack: rival on 0, 1, 60 attributed; ours on 5 not
Clock.t = t0 + 5.12
Rv0 = d.Rv.copy()
d._observe(mk(P3, 2, 13, t0 + 10.0))
dR = d.Rv - Rv0
assert d.rv_n[0] == n0[0] + 1, d.rv_n
assert abs(dR[0] - math.log(P2[0] / P1[0])) < 1e-12 and abs(dR[60] - math.log(P2[60] / P1[60])) < 1e-12
assert abs(dR[5]) < 1e-12, dR[5]
assert np.count_nonzero(np.abs(dR) > 1e-12) == 3, np.nonzero(dR)
# a tick: every price moves -> clock move, Rv decays by 0.5 s worth (wall clock since the last decay)
P4 = tick(P3)
Clock.t = t0 + 5.52
Rv1 = d.Rv.copy()
d._observe(mk(P4, 2, 14, t0 + 10.0))
assert d.rv_n[1] == n0[1] + 1, d.rv_n
ratio = d.Rv[0] / Rv1[0]
assert abs(ratio - 0.5 ** ((5.52 - 5.01) / d.hl[0])) < 1e-9, (ratio,)
# a small rival hedge mid-interval (slot 1): pattern test (>= T independents unchanged) -> impact-only
P5 = P4.copy(); P5[[3, 70]] = np.round(P5[[3, 70]] * math.exp(-0.001), 2)
Clock.t = t0 + 5.7
Rv2 = d.Rv.copy()
d._observe(mk(P5, 2, 15, t0 + 10.0))
assert d.rv_n[0] == n0[0] + 2, d.rv_n
assert np.count_nonzero(np.abs(d.Rv - Rv2) > 1e-12) == 2
# a tick merged with a rival trade (we were behind): clock move, nothing attributed beyond the decay
P6 = tick(P5); P6[8] = np.round(P6[8] * 1.003, 2)
Clock.t = t0 + 6.3
Rv3 = d.Rv.copy()
d._observe(mk(P6, 2, 17, t0 + 10.0))
assert d.rv_n[1] == n0[1] + 2
assert np.allclose(d.Rv, Rv3 * 0.5 ** ((6.3 - 5.52) / d.hl))
# a big batch that moves EVERY independent in slot 1 (not first slot): pattern test fails -> treated as a clock move
P7 = P6.copy(); P7[li] = np.round(P7[li] * math.exp(0.001), 2)
Clock.t = t0 + 6.35
d._observe(mk(P7, 2, 18, t0 + 10.0))
assert d.rv_n[1] == n0[1] + 3
# new interval; a late on_market (0.52 s after the boundary: the market event's prices are the boundary's) and a
# view after the first tick merged with rival batches: slot 1 -> clock, not attributed
P8 = tick(P7)
Clock.t = t0 + 10.52
d.on_market(mk(P8, 3, 19, t0 + 15.0), {"positions": {}, "cash": 0.0})
d._rv_inflight = 0
P9 = tick(P8); P9[[0, 1]] = np.round(P9[[0, 1]] * 1.002, 2)
Clock.t = t0 + 10.56
Rv4 = d.Rv.copy()
d._observe(mk(P9, 3, 25, t0 + 15.0))
assert d.rv_n[1] == n0[1] + 5, d.rv_n                 # on_market + this view: both clock moves
# within slot 0 a merged batch that moved every independent IS attributed (first-slot chain)
P10 = tick(P9)
Clock.t = t0 + 15.02
d.on_market(mk(P10, 4, 26, t0 + 20.0), {"positions": {}, "cash": 0.0})
d._rv_inflight = 0
P11 = P10.copy(); P11[li] = np.round(P11[li] * math.exp(0.002), 2)
Clock.t = t0 + 15.3
k0 = d.rv_n[0]
d._observe(mk(P11, 4, 30, t0 + 20.0))
assert d.rv_n[0] == k0 + 1, d.rv_n
# margin: a view 0.47 s into the interval (within rival_margin of the tick) is not trusted as slot 0
P12 = P11.copy(); P12[[2]] = np.round(P12[[2]] * 1.001, 2); P12[li[5:]] = np.round(P12[li[5:]] * 1.0005, 2)
Clock.t = t0 + 15.47
d._observe(mk(P12, 4, 31, t0 + 20.0))
assert d.rv_n[0] == k0 + 1, d.rv_n
assert d.failed == 0, d.last_error
print("live path ok", d.rv_n)

# ---- clock skew: our clock 0.3 s BEHIND the exchange's. A fresh dealer: the first market (exchange time E, received at
# our time E - 0.3 + 0.002) gives offset -0.298, so later slot tests add 0.298 s back.
d2 = mod.Dealer(rival_track=True)
E = 2.0e9
Clock.t = E - 0.298
d2.on_market(mk(P, 1, 1, E + 5.0), {"positions": {}, "cash": 0.0})       # setup
Clock.t = E + 5.0 - 0.298
d2.on_market(mk(P1, 2, 11, E + 10.0), {"positions": {}, "cash": 0.0})    # boundary of interval 2 (calibrates)
d2._rv_inflight = 0
assert abs(d2._rv_off + 0.298) < 1e-5, d2._rv_off
# exchange time E + 5.55 (after tick 1; prices moved by the tick AND a big batch): our clock says 5.25 s -> slot 0
# uncorrected; corrected 5.548 -> slot 1 -> clock move
Pt = tick(P1); Pt[li] = np.round(Pt[li] * 1.001, 2)
Clock.t = E + 5.55 - 0.3
c0 = list(d2.rv_n)
d2._observe(mk(Pt, 2, 15, E + 10.0))
assert d2.rv_n[1] == c0[1] + 1 and d2.rv_n[0] == c0[0], d2.rv_n
# ---- provisional deadline before the start (closes_at 60 s ahead): the slot rule is off for that interval
d3 = mod.Dealer(rival_track=True)
Clock.t = 3.0e9
d3.on_market(mk(P, 1, 1, 3.0e9 + 65.0), {"positions": {}, "cash": 0.0})
Clock.t = 3.0e9 + 0.01
d3.on_market(mk(P, 1, 1, 3.0e9 + 65.0), {"positions": {}, "cash": 0.0})
d3._rv_inflight = 0
assert d3._rv_slot_ok is False
Pb = P.copy(); Pb[li] = np.round(Pb[li] * 1.002, 2)                        # every independent moved: no pattern proof
Clock.t = 3.0e9 + 0.1
c0 = list(d3.rv_n)
d3._observe(mk(Pb, 1, 5, 3.0e9 + 65.0))
assert d3.rv_n[1] == c0[1] + 1, d3.rv_n
assert d2.failed == 0 and d3.failed == 0
print("clock skew / provisional deadline ok")
