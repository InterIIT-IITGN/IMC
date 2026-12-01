"""own_body.py + R9 constants -> kalp_own_r9.py (the body holds all the logic; this only embeds numbers from the R9 kit).

RULES    settlement formulas
LEG_VOL  one-interval volatility (bps) of each independent product, whole history (0.5 s rows x sqrt(10))
ROSTER   customer accuracy at the 5-interval fair move, whole history. The six informed ones are shrunk half-way to their
         common deviation; customers within 0.02 of 0.5 are exactly 0.5 (live R8: the half-history roster treated noise as
         information, which cost a quarter of the forecast).
"""
import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from round8.backtest.gen_session import read_history, read_rules  # noqa: E402

H = 5
rules = read_rules(ROOT / "r9/r9_settlement_rules.csv")
ids, P = read_history(ROOT / "r9/r9_data.csv")
col = {p: i for i, p in enumerate(ids)}
LP = np.log(P)
vol = {p: round(float(np.diff(LP[:, col[p]]).std() * np.sqrt(10) * 1e4), 1) for p in ids if p not in rules}
hit = {}
for r in csv.DictReader(open(ROOT / "r9/r9_rfqs.csv")):
    a = 10 * (int(r["interval_id"]) - 1)
    if a + 10 * H < len(LP):
        mv = LP[a + 10 * H, col[r["product_id"]]] - LP[a, col[r["product_id"]]]
        if mv:
            hit.setdefault(r["customer_id"], []).append((mv > 0) == (r["side"] == "BUY"))
raw = {c: float(np.mean(v)) for c, v in hit.items()}
inf = {c: x - 0.5 for c, x in raw.items() if abs(x - 0.5) >= 0.02}
common = float(np.mean([abs(d) for d in inf.values()]))
roster = {c: round(0.5 + float(np.sign(d)) * 0.5 * (abs(d) + common), 4) for c, d in inf.items()}
roster.update({c: 0.5 for c in raw if c not in inf})
body = (HERE / "own_body.py").read_text(encoding="utf-8")
i, j = body.index("RULES = {}"), body.index("# >>> CONSTANTS")
const = f"RULES = {rules!r}\nLEG_VOL = {vol!r}\nROSTER = {dict(sorted(roster.items()))!r}\n"
(HERE / "kalp_own_r9.py").write_text(body[:i] + const + body[j:], encoding="utf-8", newline="\n")
print("kalp_own_r9.py", {c: round(x, 3) for c, x in sorted(raw.items(), key=lambda kv: kv[1])}, "->", roster)
