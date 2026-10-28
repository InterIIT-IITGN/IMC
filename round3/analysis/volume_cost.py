"""What does customer volume cost? PnL, edge given away, orders and notional won per session for quoting structures.

Edge structure: per-unit edge = edge x product vol scale + edge_order / size (edge_order < 0 = a fixed "win bonus" per order,
the Round 1 volume teams' pattern: cheap orders on small RFQs). Solo sessions vs a FieldDealer crowd (synth, impact customers).

    python round3/analysis/volume_cost.py [--sessions 150] [--field mixed,tight]
"""
import argparse
from pathlib import Path
import statistics as st
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round3.sim import run as R  # noqa: E402

BOT = "round3/strategies/kalp_r3_v1.py"
VARIANTS = ['{"edge":0.01}', '{"edge":-0.03}', '{"edge":-0.05}', '{"edge":-0.08}', '{"edge":-0.12}',
            '{"edge":-0.02,"edge_order":-0.1}', '{"edge":-0.02,"edge_order":-0.25}', '{"edge":0.0,"edge_order":-0.4}']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", type=int, default=150)
    ap.add_argument("--field", default="mixed,tight")
    ap.add_argument("--customers", default="impact")
    a = ap.parse_args()
    bots = [R.parse_bot(f"{ROOT / BOT}:{v}") for v in VARIANTS]
    for f in a.field.split(","):
        rows = R.run_many(bots, a.sessions, 5000, a.customers, f, "synth", 0)
        print(f"\n[field {f} | customers {a.customers} | {a.sessions} sessions]")
        print(f"{'variant':<36}{'pnl':>7}{'edge':>8}{'orders':>8}{'notional':>10}"
              f"{'cost/order':>11}{'cost/1k notional':>17}")
        for lab, _, _ in bots:
            d = [r[lab] for r in rows]
            m = lambda k: st.mean(x[k] for x in d)
            e = m("edge_fair")
            print(f"{lab[11:47]:<36}{m('pnl'):>7.0f}{e:>8.1f}{m('cust_trades'):>8.0f}{m('cust_notional'):>10.0f}"
                  f"{-e / m('cust_trades'):>11.3f}{-e / m('cust_notional') * 1000:>17.3f}")


if __name__ == "__main__":
    main()
