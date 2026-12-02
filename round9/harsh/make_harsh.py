"""harsh_body.py + R9 constants -> harsh_r9_v1.py. TRAINING HALF ONLY for anything estimated from data.

    python round9/harsh/make_harsh.py

RULES    settlement formulas (r9_settlement_rules.csv: the kit's rules, not data)
LEG_VOL  one-interval move sd (bps) of each independent product, intervals 1-150 (round9/constants_r9.json vol_int_bps_train)
ROSTER   accuracy at the 5-interval fair move, RFQs of intervals 1-145 (constants_r9.json roster_train_h5). Customers within
         0.02 of 0.5 are exactly 0.5 (in the train half the six neutral ones spread 0.485-0.518: noise); the six informed
         ones are shrunk half-way to their common deviation (the bot keeps learning each customer online).
Intervals 151-300 of the kit (the held-out half) are not read.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from round8.backtest.gen_session import read_rules  # noqa: E402

c = json.loads((ROOT / "round9" / "constants_r9.json").read_text())
assert c["split"] == 150 and c["horizon"] == 5
rules = read_rules(ROOT / "r9" / "r9_settlement_rules.csv")
vol = {p: float(v) for p, v in c["vol_int_bps_train"].items()}
raw = c["roster_train_h5"]
inf = {k: x - 0.5 for k, x in raw.items() if abs(x - 0.5) >= 0.02}
common = sum(abs(d) for d in inf.values()) / len(inf)
roster = {k: round(0.5 + (1.0 if d > 0 else -1.0) * 0.5 * (abs(d) + common), 4) for k, d in inf.items()}
roster.update({k: 0.5 for k in raw if k not in inf})
body = (HERE / "harsh_body.py").read_text(encoding="utf-8")
i, j = body.index("RULES = {}"), body.index("# >>> CONSTANTS")
const = f"RULES = {rules!r}\nLEG_VOL = {vol!r}\nROSTER = {dict(sorted(roster.items()))!r}\n"
(HERE / "harsh_r9_v1.py").write_text(body[:i] + const + body[j:], encoding="utf-8", newline="\n")
print("harsh_r9_v1.py: roster", dict(sorted(roster.items(), key=lambda kv: kv[1])), "| legs with vol", len(vol), "| formulas", len(rules))
