"""Write the R9 live-like field: candidates + rivals that bid for flow as deep as the live R7 winners + weak bots.

    python round9/fields/make_live_field.py OUT.json NAME=FILE[:JSON] ...

Every earlier field filled the top with siblings that never quote below -40 bps, while live R7 cleared at a median -57 bps on
size 2. A deep quote would win every small RFQ in those fields. Rivals here (params of kalp_r9_v1):
  deepO / deepB / deepV   flow buyers: order-heavy (like 2477 / 5624), balanced (9786), volume-heavy (2792)
  gapper                  trades all interval long (like 5709 / 2152 in R8)
  pnl1 / pnl2             profit first, little flow (like 5709 / 3962)
  crowd0-5                the mixed6 crowd (kalp_r9_core)
The rest are kit impact_dealers. Check the clearing edges with round9/analysis/edge_report.py against live R7.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round8.fields.make_bt_field import CROWDS  # noqa: E402

K = "round9/strategies/kalp_r9_v1.py"
DEEP = {"grid_lo": -400.0, "rival_key": "class", "edge_beta": True, "order_val_max": 10.0, "flow_val_max": 40.0, "skew_bps": 8.0,
        "q_alpha": 1.5, "l2_cut": 30.0}
RIVALS = [
    ("deepO", {**DEEP, "order_bonus": 12.0, "order_val_max": 15.0, "flow_bonus_bps": 3.0, "loss_frac": 0.4, "book_gamma": 3.0}),
    ("deepB", {**DEEP, "book_gamma": 2.5}),
    ("deepV", {**DEEP, "order_bonus": 3.0, "flow_bonus_bps": 10.0, "flow_val_max": 60.0, "loss_frac": 0.5, "book_gamma": 3.0}),
    ("pnl1", {"loss_frac": 0.1, "flow_adapt": False, "book_gamma": 2.5}),
    ("pnl2", {"loss_frac": 0.1, "flow_adapt": False, "book_gamma": 1.5}),
    ("gapper", {**DEEP, "gap_k": 0.3, "gap_margin_bps": 4.0, "gap_every": 0.4, "gap_skew": True, "gap_max_lots": 6, "book_margin_bps": 4.0,
                "book_gamma": 2.5}),
]


def main():
    out, specs = sys.argv[1], sys.argv[2:]
    field = []
    for s in specs:
        name, rest = s.split("=", 1)
        path, _, prm = rest.partition(":")
        field.append({"name": name, "file": path, "params": json.loads(prm) if prm else {}})
    field += [{"name": n, "file": K, "params": p} for n, p in RIVALS]
    field += [{"name": f"crowd{j}", "file": "round9/strategies/kalp_r9_core.py", "params": p}
              for j, p in enumerate(CROWDS["mixed6"])]
    k = 0
    while len(field) < 23:
        k += 1
        field.append({"name": f"impact{k:02d}", "file": "examples/impact_dealer.py", "params": {}})
    assert len(field) == 23, len(field)
    Path(out).write_text(json.dumps(field, indent=1))
    print(f"{out}: {len(specs)} candidates + {len(RIVALS)} rivals + 6 crowd + {k} impact_dealer")


if __name__ == "__main__":
    main()
