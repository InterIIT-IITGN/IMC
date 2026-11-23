"""arena8 --bench with the impact agent's live-like open (round8/agents/impact/bench_x.py, "live_open"), plus live's
`price_before` in OUR book's executions.

Live, every execution in an ack carries the published price just before it (`rfq/engine.py` trade()); the simulator's
executions carry only the average fill. With "live_open": true and "price_before": true in --opts, the `ours` dealer's
wrapper keeps the prices its on_market() call really had (the boundary plus the book trades of earlier seats, which the
engine executed before our call) and adds them as `price_before` to the executions of the next ack (the book's). Our
own orders in the batch move other products only through the small cross-impact, so this is live's `price_before` up
to that. Bots that do not read `price_before` (or need `price_after` with it, as the baseline's own-impact tracking)
are unaffected. Everything else is bench_x's job (copied, not imported, so that file stays untouched).

    python round8/agents/book/bench_xp.py --bench @round8/agents/book/vars3.json ... --opts '{..., "live_open": true, "price_before": true}'
"""
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from round8 import arena8 as A  # noqa: E402


class BoundaryOpen:
    """bench_x.BoundaryOpen (on_market() sees the interval's boundary market), optionally passing the real prices of the
    on_market() call to the next ack's executions as price_before."""

    def __init__(self, d, boundary, price_before=False):
        self._d = d
        self._b = boundary
        self._pb = price_before
        self._now = None
        for m in ("quote", "hedge", "on_customer_result", "on_ack"):
            f = getattr(d, m, None)
            if f is not None:
                setattr(self, m, f)
        if getattr(d, "on_market", None) is not None:
            self.on_market = self._on_market
        if price_before and getattr(d, "on_ack", None) is not None:
            self.on_ack = self._on_ack

    @property
    def cpu(self):
        return self._d.cpu

    def _on_market(self, market, portfolio, exchange=None):
        if self._pb:
            self._now = market["prices"]
        k = market.get("interval_id")
        b = self._b.get(k)
        if b is None:
            self._b.clear()
            self._b[k] = (dict(market["prices"]), market.get("price_version"))
        else:
            market = {**market, "prices": dict(b[0]), "price_version": b[1]}
        return self._d.on_market(market, portfolio, exchange)

    def _on_ack(self, ack):
        now, self._now = self._now, None
        if now is not None and ack and ack.get("executions"):
            ack = {**ack, "executions": [ex if ex.get("price_before") else {**ex, "price_before": now.get(ex.get("product_id"))}
                                         for ex in ack["executions"]]}
        return self._d.on_ack(ack)


def job(args):
    """bench_x.job (same sessions, seats and engine call) with the wrapper above."""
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
        boundary = {}
        dealers = [(lab, BoundaryOpen(d, boundary, price_before=bool(opts.get("price_before")) and lab == "ours"))
                   for lab, d in dealers]
    types_ = A.R.customer_types(roster)
    field = A.R.Field(opts.get("field", "none"), types_, seed, opts.get("field_scale", 1.0))

    def hook(book, S_, row, k, rng):
        clock.set(row)
    t0 = time.time()
    res = A.R.run_session(K, S, dealers, field=field, seed=seed, quote_every="last",
                          cap=tuple(opts.get("cap", (0.003, 0.012))), cap_mult=opts.get("cap_mult", 1.0),
                          hl_sigma=opts.get("hl_sigma", 0.4), damping=opts.get("damping", 0.01), horizon=A.HORIZON,
                          version_on_trade=opts.get("version_on_trade", True), order_mode=order_mode,
                          latency=opts.get("latency", 0.0), stale=opts.get("stale", 0.0),
                          time_calls=opts.get("time_calls", False), rival_impact=hook)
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
