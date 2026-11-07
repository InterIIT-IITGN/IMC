"""Checks of the R6 fast engine against the rules in r6/note.md.   python -m round6.sim.test_sim6"""
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round6.sim import sdk6  # noqa: E402
sdk6.install()
from round6.sim.kit6 import load_kit, load_history  # noqa: E402
from round6.sim.market6 import synth_session, ROSTER_R6  # noqa: E402
from round6.sim.engine6 import run_session, Field, ImpactBook  # noqa: E402

K = load_kit(); H = load_history(K)


class Idle:
    def quote(self, orders, market, portfolio):
        return {}

    def hedge(self, market, portfolio):
        return []


class Script:
    """Trades a fixed list at given (interval, row-in-interval) and quotes a fixed bps on every RFQ."""
    def __init__(self, plan, quote_bps=None):
        self.plan = plan; self.quote_bps = quote_bps; self.calls = {}; self.seen_prices = []

    def quote(self, orders, market, portfolio):
        if self.quote_bps is None:
            return {}
        out = {}
        for o in orders:
            f = market["prices"][o["product_id"]]
            out[o["order_id"]] = f * (1 + self.quote_bps / 1e4) if o["side"] == "BUY" else f * (1 - self.quote_bps / 1e4)
        return out

    def hedge(self, market, portfolio):
        k = market["interval_id"]
        r = self.calls.get(k, 0); self.calls[k] = r + 1
        self.seen_prices.append(market["prices"]["A001"])
        return self.plan.get((k, r), [])


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    return cond


ok = True
S = synth_session(K, 20, 1, n_events=0)
r = run_session(K, S, [("idle", Idle())], field=Field("informed", seed=1), seed=1)["idle"]
ok &= check("idle bot scores exactly 0", r["pnl"] == 0 and r["n_fill"] == 0, f"pnl {r['pnl']}")

# walk the book: buy 10 lots of A001 at interval 1 row 0; average equals sdk impact_fill_price on the fair
S = synth_session(K, 20, 2, n_events=0)
bot = Script({(1, 0): [("A001", "BUY", 10)]})
res = run_session(K, S, [("b", bot)], seed=2, hl_sigma=0.0, damping=0.0)["b"]
i = K.idx["A001"]; f0 = S.fair[0, i]
avg = sdk6.impact_fill_price(f0, "BUY", 10, K.liq[i])
ok &= check("impact cost of a 10-lot buy matches the sdk formula", abs(res["impact_cost"] - (avg - f0) * 10) < 1e-6,
            f"{res['impact_cost']:.6f} vs {(avg - f0) * 10:.6f}")
# with hl_sigma 0, the published price after one half-life (hl s = hl/0.5 rows) shows half the impact
hl_rows = K.hl[i] / 0.5
ok &= check("fee is fee_rate x notional", abs(res["fees"] - K.fee_rate[i] * avg * 10) < 1e-9)

# penalty: hold 120 of A001 (interval limit 100) for the session's checkpoints
S = synth_session(K, 5, 3, n_events=0)
bot = Script({(1, 0): [("A001", "BUY", 120)]})
res = run_session(K, S, [("b", bot)], seed=3)["b"]
exp_int = 5 * 20 * K.pen[i]            # 20 over the interval limit at each of 5 checkpoints
exp_end = 70 * K.pen[i]                # 70 over the session limit (50) at settlement
ok &= check("interval and session checkpoint penalties", abs(res["pen_int"] - exp_int) < 1e-9 and abs(res["pen_end"] - exp_end) < 1e-9,
            f"int {res['pen_int']:.2f} vs {exp_int:.2f}, end {res['pen_end']:.2f} vs {exp_end:.2f}")
ok &= check("no max-risk breach at 120 (< 150)", res["breaches"] == 0)

# max risk: 160 units is one breach with 10 units beyond; 11 breaches halt
bot = Script({(1, 0): [("A001", "BUY", 160)]})
res = run_session(K, S, [("b", bot)], seed=3)["b"]
ok &= check("one breach and penalty beyond max_risk", res["breaches"] == 1 and abs(res["pen_mr"] - 10 * K.mr_pen[i]) < 1e-9,
            f"breaches {res['breaches']} pen {res['pen_mr']}")
plan = {(1, 0): [("A001", "BUY", 151)] + [("A001", "BUY", 1)] * 12}
res = run_session(K, S, [("b", Script(plan))], seed=3)["b"]
ok &= check("more than 10 breaches halts the bot", res["halted"] and res["breaches"] == 11, f"breaches {res['breaches']}")

# group max risk: AG28 has 18 x A233, so a 10-lot buy of A233 is 180 > 150
bot = Script({(1, 0): [("A233", "BUY", 10)]})
res = run_session(K, S, [("b", bot)], seed=3)["b"]
ok &= check("group max-risk breach (AG28, AG31: 18 x A233)", res["breaches"] >= 2, f"breaches {res['breaches']}")

# customers: synthetic sides reproduce the history's accuracy pattern at the 5-interval horizon
S = synth_session(K, 400, 5, n_events=0)
P = S.fair
agree = {}
for kk, orders in S.orders.items():
    r0 = 10 * (kk - 1)
    for o in orders:
        j = K.idx[o["product_id"]]
        d = P[r0 + 50, j] - P[r0, j]
        a = agree.setdefault(o["customer_id"], [0, 0]); a[0] += (d > 0) == (o["side"] == "BUY"); a[1] += 1
err = max(abs(a[0] / a[1] - ROSTER_R6[c]) for c, a in agree.items())
ok &= check("synthetic customer accuracy matches the roster", err < 0.03, f"max |err| {err:.3f}")
counts = [len(v) for v in S.orders.values()]
ok &= check("RFQ count per interval uniform 0..300", min(counts) >= 0 and max(counts) <= 300 and 120 < np.mean(counts) < 180,
            f"mean {np.mean(counts):.0f}")
# synthetic vol matches the history
lr = np.diff(np.log(S.fair[:4000, K.indep]), axis=0).std(0)
lh = np.diff(np.log(H.P[:, K.indep]), axis=0).std(0)
ok &= check("synthetic independent vol matches the history", np.abs(lr / lh - 1).max() < 0.08, f"max rel err {np.abs(lr / lh - 1).max():.3f}")
print("ALL PASS" if ok else "SOME FAILED")
