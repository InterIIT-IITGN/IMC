"""Fair-estimate error of the core bot in a crowded shared session (needs the sim's _fair_true diagnostic field)."""
import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from round6.sim import run as R
from round6.sim.engine6 import run_session, Field, customer_types

class Probe:
    """Wraps a dealer; after each call compares its fair estimate with the true fair."""
    def __init__(self, d): self.d = d; self.err = []; self.err_ind = []
    def _rec(self, market):
        ft = market.get("_fair_true")
        if ft and self.d.ready and self.d.fair is not None:
            t = np.array([ft[p] for p in self.d.prods]); e = np.log(self.d.fair / t) * 1e4
            self.err.append(e)
    def quote(self, o, m, p): r = self.d.quote(o, m, p); self._rec(m); return r
    def hedge(self, m, p): r = self.d.hedge(m, p); self._rec(m); return r
    def on_customer_result(self, r): return self.d.on_customer_result(r)

K, H = R.kit()
seed = 77
S = R.make_session({"source": "synth", "intervals": 120}, seed)
B = "round6/strategies/kalp_r6_core.py"
crowd = [(f"b{j}", R.load_dealer(B, {"book_formula": "--legs" not in sys.argv, "book_vs_screen": False, "book_lambda": None})) for j in range(3)]
print("crowd trades legs only" if "--legs" in sys.argv else "crowd trades every product")
probes = {name: Probe(R.load_dealer(B, prm)) for name, prm in
          [("tracked_age", {"book": False}), ("untracked", {"book": False, "impact_track": False}),
           ("hybrid", {"book": False, "fair_mode": "hybrid"}), ("hybrid_untr", {"book": False, "fair_mode": "hybrid", "impact_track": False}),
           ("hyb_leg0.1", {"book": False, "fair_mode": "hybrid", "hyb_leg_w": 0.1}),
           ("hyb_leg0", {"book": False, "fair_mode": "hybrid", "hyb_leg_w": 0.0}),
           ("hyb_leg0_untr", {"book": False, "fair_mode": "hybrid", "hyb_leg_w": 0.0, "impact_track": False})]}
vot = "--vot" in sys.argv          # price_version also moves on every trade
print("version_on_trade", vot)
res = run_session(K, S, crowd + list(probes.items()), field=Field("informed", customer_types(R.ROSTER_R6), seed),
                  seed=seed, cheat=True, version_on_trade=vot)
for name, pr in probes.items():
    E = np.array(pr.err)
    ind = pr.d.is_ind
    print(f"{name:10s} pnl {res[name]['pnl']:8.0f}  |err| bps: indep {np.abs(E[:, ind]).mean():6.2f} formula {np.abs(E[:, ~ind]).mean():6.2f}"
          f"  mean err indep {E[:, ind].mean():6.2f} formula {E[:, ~ind].mean():6.2f}  p95 |err| {np.percentile(np.abs(E), 95):6.1f}"
          f"  max {np.abs(E).max():7.1f}")
