"""Per-(product, size) breakdown of a bot's customer fills in a 23-team session or against a scenario field.

    python round2/notes/f3_breakdown.py BOT[:{json}] [--pop r1like|--field medium] [--sessions 6]
Prints win share (fills / RFQs offered, offered ~ 1000/15 per cell per session), edge per unit vs formula fair,
total edge and notional by cell.
"""
import argparse, json, statistics as st, sys
from collections import defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round2.sim.r2sim import run_session, formula_fair  # noqa: E402
from round2.sim.points import population, parse_bot  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("bot"); ap.add_argument("--pop", default="")
ap.add_argument("--field", default="medium"); ap.add_argument("--sessions", type=int, default=6)
a = ap.parse_args()
label, path, params = parse_bot(a.bot)
cell = defaultdict(lambda: [0, 0.0, 0.0, 0.0])        # fills, units, notional, edge$
tot_pnl = []
for s in range(1, a.sessions + 1):
    if a.pop:
        r = run_session([(label, path, params)] + population(a.pop), seed=s, field="none", record=True)
    else:
        r = run_session([(label, path, params)], seed=s, field=a.field, record=True)
    pv = dict(zip(r["trace"]["pv"], r["trace"]["prices"]))
    me = "dealer_1"
    for t in r["trades"]:
        if t["dealer_id"] != me or t["counterparty"] != "customer":
            continue
        k, q = t["product_id"], int(t["quantity"])
        fair = formula_fair(pv[t["price_version"]])[k]
        sgn = 1 if t["side"] == "BUY" else -1
        c = cell[(k, q)]
        c[0] += 1; c[1] += q; c[2] += q * t["price"]; c[3] += -sgn * q * (t["price"] - fair)
    tot_pnl.append(r["dealers"][label]["pnl"])
n = a.sessions
print(f"{label}: mean pnl {st.mean(tot_pnl):.1f} over {n} sessions")
print(f"{'cell':<8}{'win%':>7}{'fills/s':>9}{'units/s':>9}{'notional/s':>12}{'edge$/s':>9}{'edge/unit':>10}")
tf = tu = tn = te = 0
for k in "ABCDE":
    for q in (2, 4, 10):
        c = cell[(k, q)]
        offered = 1000 / 15 * n
        print(f"{k}{q:<7}{100*c[0]/offered:7.1f}{c[0]/n:9.1f}{c[1]/n:9.1f}{c[2]/n:12.0f}{c[3]/n:9.2f}{(c[3]/c[1] if c[1] else 0):10.3f}")
        tf += c[0]; tu += c[1]; tn += c[2]; te += c[3]
print(f"{'TOTAL':<8}{100*tf/(1000*n):7.1f}{tf/n:9.1f}{tu/n:9.1f}{tn/n:12.0f}{te/n:9.2f}{te/max(1,tu):10.3f}")
