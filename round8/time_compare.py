"""Per-callback CPU time of several bots on IDENTICAL inputs: one arena8 session in which every listed bot sits in the
field at once (same prices, RFQs, call order); each bot's callbacks are timed by method.

    python -m round8.time_compare --bots fast=round8/final_submission/candidates/3089_round8_v2_fastbuild.py harsh=round8/final_submission/3089_round8.py
"""
import argparse, sys, time
from collections import defaultdict
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from round6.sim import run as R  # noqa: E402
from round8 import arena8 as A  # noqa: E402


class Clocked:
    def __init__(self, d):
        self._d = d; self.t = defaultdict(list)
        for m in ("quote", "hedge", "on_market", "on_customer_result", "on_ack"):
            f = getattr(d, m, None)
            if f is not None:
                setattr(self, m, self._wrap(m, f))

    def _wrap(self, m, f):
        def g(*a, **k):
            t0 = time.perf_counter()
            try:
                return f(*a, **k)
            finally:
                self.t[m].append(time.perf_counter() - t0)
        return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bots", nargs="+", required=True); ap.add_argument("--intervals", type=int, default=120)
    ap.add_argument("--seed", type=int, default=77); ap.add_argument("--rfq_mode", default="max")
    a = ap.parse_args()
    extra = [tuple(b.split("=", 1)) for b in a.bots]
    spec = A.build_spec("r6like", [(lab, path, {}) for lab, path in extra])
    K, S, roster = A.make_session("r8train", a.intervals, a.seed, {"rfq_mode": a.rfq_mode})
    clock = A.FakeClock(); dealers = []; wrapped = {}
    for lab, path, prm in spec:
        d = R.load_dealer(path, prm)
        mod = sys.modules.get(type(d).__module__)
        if mod is not None and getattr(mod, "time", None) is time:
            mod.time = clock
        if lab in dict(extra):
            d = Clocked(d); wrapped[lab] = d
        dealers.append((lab, d))
    R.run_session(K, S, dealers, field=R.Field("none", R.customer_types(roster), a.seed, 1.0), seed=a.seed,
                  quote_every="last", cap=(0.003, 0.012), hl_sigma=0.4, damping=0.01, horizon=A.HORIZON,
                  version_on_trade=True, order_mode="random", rival_impact=lambda book, S_, row, k, rng: clock.set(row))
    print(f"{a.intervals} intervals, rfq_mode {a.rfq_mode}; ms per call: mean / p99 / max (calls)")
    for lab, d in wrapped.items():
        parts = []
        for m in ("on_market", "quote", "hedge", "on_customer_result", "on_ack"):
            x = np.array(d.t.get(m, [0.0])) * 1e3
            parts.append(f"{m} {x.mean():.2f}/{np.percentile(x, 99):.2f}/{x.max():.1f} ({len(x)})")
        tot = sum(sum(v) for v in d.t.values())
        print(f"  {lab:6s} total {tot:.1f} s | " + " | ".join(parts))


if __name__ == "__main__":
    main()
