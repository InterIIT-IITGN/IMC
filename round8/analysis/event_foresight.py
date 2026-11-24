"""Do R8 customers foresee announced event jumps? (as round6/LIVE_FACTS.md did for R6)

    python round8/analysis/event_foresight.py

For RFQs on a product (or on formula products using it) whose 6-interval scoring window contains the event landing,
compare agreement of the customer's side with the move WITH the jump (as in the data) and WITHOUT it (jump removed).
Informed customers (|accuracy - 0.5| > 0.03 on the train half) are signed toward 'smart' (dumb sides flipped).
"""
import re
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
H = 6
d = pd.read_csv(ROOT / "r8/r8_data.csv"); r = pd.read_csv(ROOT / "r8/r8_rfqs.csv"); ev = pd.read_csv(ROOT / "r8/r8_events.csv")
rules = pd.read_csv(ROOT / "r8/r8_settlement_rules.csv")
prods = [c for c in d.columns if re.fullmatch(r"M\d{3}", c)]
col = {p: i for i, p in enumerate(prods)}
form = {}
for _, row in rules.iterrows():
    if row.settlement != "LAST_PRICE":
        t = {}
        for term in row.settlement.split("+"):
            m = re.fullmatch(r"(?:([\d.]+)\*)?(M\d+)", term.strip()); t[m.group(2)] = t.get(m.group(2), 0) + float(m.group(1) or 1)
        form[row["product"]] = t
memo = {}
def expand(p):
    if p not in memo:
        memo[p] = {p: 1.0} if p not in form else {}
        if p in form:
            for q, w in form[p].items():
                for z, v in expand(q).items():
                    memo[p][z] = memo[p].get(z, 0) + w * v
    return memo[p]
P = d[prods].to_numpy(); opens = P[::10][:300]
acc = {"EL5P": 1, "WL2X": 1, "HL4I": 1, "MH8G": -1, "FI8G": -1, "WC5L": -1}
rows = []
for e in ev.itertuples():
    land = int(e.interval); x = np.log1p(e.pct / 100)
    for q in r[(r.interval_id <= land) & (r.interval_id > land - H)].itertuples():
        w = expand(q.product_id).get(e.product_id)
        if not w:
            continue
        t = q.interval_id - 1
        if t + H >= 300:
            continue
        p0 = opens[t, col[q.product_id]]; p1 = opens[t + H, col[q.product_id]]
        leg = opens[land - 1, col[e.product_id]]       # leg price at landing (approx) for the jump's effect on q
        jump_abs = w * leg * (np.exp(x) - 1)           # price change of q due to the jump
        mv_with = p1 - p0; mv_without = mv_with - jump_abs
        s = 1 if q.side == "BUY" else -1
        rows.append(dict(ev=e.product_id, cust=q.customer_id, inf=acc.get(q.customer_id, 0), s=s,
                         a_with=s * np.sign(mv_with), a_without=s * np.sign(mv_without), flips=np.sign(mv_with) != np.sign(mv_without),
                         jump_dir=s * np.sign(jump_abs)))
D = pd.DataFrame(rows)
print("RFQs whose 6-interval window contains a landing, on products exposed to the event leg:", len(D))
I = D[D.inf != 0].copy()
I["sw"] = I.inf * I.s
print("informed RFQs:", len(I), "| windows where the jump flips the move's sign:", int(I.flips.sum()))
F = I[I.flips]
if len(F):
    agree_with = (F.inf * F.a_with > 0).mean(); agree_without = (F.inf * F.a_without > 0).mean()
    print(f"  flipped subset: smart-signed agreement with jump-included move {agree_with:.3f}, jump-removed {agree_without:.3f} (n={len(F)})")
z = (I.inf * I.jump_dir).sum() / np.sqrt(len(I))
print(f"informed sides signed toward smart, against the jump's direction: mean {(I.inf * I.jump_dir).mean():+.3f}, z {z:+.2f} "
      "(z >> 0 would mean customers foresee jumps)")
