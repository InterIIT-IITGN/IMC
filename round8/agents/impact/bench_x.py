"""arena8 --bench with the simulator's truth published to bots that ask for it (round8/agents/impact/oracle_bot.py).

    python -m round8.agents.impact.bench_x --bench @round8/agents/impact/vars_oracle.json ... --workers 1

Same sessions and arguments as round8.arena8 (whose main() runs unchanged); only the row hook also stores the session
and the current row in the module `impact_oracle_state` (sys.modules). Bots that do not look are unaffected, so a
variant's result is identical to an arena8 run. Needs --workers 1 (the state lives in this process).
"""
import sys
import time
import types
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from round8 import arena8 as A  # noqa: E402

STATE = types.ModuleType("impact_oracle_state")
STATE.S = None
STATE.row = 0
sys.modules["impact_oracle_state"] = STATE


class BoundaryOpen:
    """Wraps a dealer (an arena8 Timed): on_market() sees the interval's boundary market (live semantics)."""

    def __init__(self, d, boundary):
        self._d = d
        self._b = boundary
        for m in ("quote", "hedge", "on_customer_result", "on_ack"):
            f = getattr(d, m, None)
            if f is not None:
                setattr(self, m, f)
        if getattr(d, "on_market", None) is not None:
            self.on_market = self._on_market

    @property
    def cpu(self):
        return self._d.cpu

    def _on_market(self, market, portfolio, exchange=None):
        k = market.get("interval_id")
        b = self._b.get(k)
        if b is None:
            self._b.clear()
            self._b[k] = (dict(market["prices"]), market.get("price_version"))
        else:
            market = {**market, "prices": dict(b[0]), "price_version": b[1]}
        return self._d.on_market(market, portfolio, exchange)


def job(args):
    """arena8.job with the truth published through the row hook."""
    roster_spec, gen, n_int, seed, opts = args
    K, S, roster = A.make_session(gen, n_int, seed, opts)
    clock = A.FakeClock()
    dealers = []
    for lab, path, prm in roster_spec:
        d = A.R.load_dealer(path, prm)
        mod = sys.modules.get(type(d).__module__)
        if mod is not None and getattr(mod, "time", None) is time:
            mod.time = clock
        dealers.append((lab, A.Timed(d)))
    order_mode = opts.get("order_mode", "random")
    if order_mode == "session":
        perm = np.random.default_rng(seed + 7770).permutation(len(dealers))
        dealers = [dealers[i] for i in perm]
        order_mode = "fixed"
        smap = opts.get("seat_map") or {}
        if str(seed) in smap:
            j = [lab for lab, _ in dealers].index("ours")
            dealers.insert(int(smap[str(seed)]) - 1, dealers.pop(j))
    if opts.get("seat_of") is not None:
        j = [lab for lab, _ in dealers].index(opts["seat_of"])
        seat = int(opts.get("seat", 1))
        dealers.insert(seat - 1 if seat > 0 else len(dealers), dealers.pop(j))
    if opts.get("live_open"):
        # LIVE-LIKE OPEN: live, every dealer's on_market() sees the market event, i.e. the boundary prices; the book
        # batches reach the exchange afterwards and execute in arrival order at the prices earlier batches left (the
        # limit price is checked against that walk). The engine runs each on_market() right after the previous dealer's
        # trades executed, so here every on_market() is shown the prices (and version) the first one saw.
        boundary = {}
        dealers = [(lab, BoundaryOpen(d, boundary)) for lab, d in dealers]
    types_ = A.R.customer_types(roster)
    field = A.R.Field(opts.get("field", "none"), types_, seed, opts.get("field_scale", 1.0))
    STATE.S = S

    def hook(book, S_, row, k, rng):
        clock.set(row)
        STATE.row = row
    t0 = time.time()
    res = A.R.run_session(K, S, dealers, field=field, seed=seed, quote_every="last",
                          cap=tuple(opts.get("cap", (0.003, 0.012))), cap_mult=opts.get("cap_mult", 1.0),
                          hl_sigma=opts.get("hl_sigma", 0.4), damping=opts.get("damping", 0.01), horizon=A.HORIZON,
                          version_on_trade=opts.get("version_on_trade", True), order_mode=order_mode,
                          latency=opts.get("latency", 0.0), stale=opts.get("stale", 0.0),
                          time_calls=opts.get("time_calls", False), rival_impact=hook)
    STATE.S = None
    for lab, d in dealers:
        res[lab]["cpu"] = d.cpu
    out = {lab: {k: (float(v[k]) if not isinstance(v[k], (list, dict)) else v[k]) for k in A.KEYS} for lab, v in res.items()}
    for lab, v in res.items():
        out[lab]["err_sample"] = v["errors"][:2]
        by = {"smart": [0, 0.0, 0.0, 0.0], "dumb": [0, 0.0, 0.0, 0.0], "neutral": [0, 0.0, 0.0, 0.0]}
        for c, x in v["by_cust"].items():
            t = types_.get(c, "neutral")
            by[t][0] += x[0]; by[t][1] += x[2]; by[t][2] += x[3]; by[t][3] += x[4]
        out[lab]["by_type"] = by
    return seed, out, time.time() - t0


A.job = job

if __name__ == "__main__":
    if "--workers" not in sys.argv:
        sys.argv += ["--workers", "1"]
    A.main()
