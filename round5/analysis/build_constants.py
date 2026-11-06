"""Offline constants for the R5 bot (train rows 0-1800 / intervals 1-180 only). Prints a python dict literal."""
import sys, json, re, csv
import numpy as np, pandas as pd
sys.path.insert(0, "round4/analysis")
import rules as R
rules = R.parse_rules("r5/r5_settlement_rules.csv")
P = [f"P{i:03d}" for i in range(1, 301)]; idx = {p: i for i, p in enumerate(P)}
base = [p for p in P if p not in rules]
cache = {}
def go(p):
    if p in cache: return cache[p]
    if p not in rules: cache[p] = ({p: 1.0}, 0.0); return cache[p]
    t, c, v = rules[p]; legs = {}
    for q, w in t.items():
        lq, cq = go(q)
        for k, x in lq.items(): legs[k] = legs.get(k, 0) + w * x
        c += w * cq
    cache[p] = (legs, c); return cache[p]
for p in rules: go(p)
d = pd.read_csv("r5/r5_data.csv"); X = d[P].values[:1801]
gsd = []
for p in P:
    if p in rules:
        legs, c = cache[p]; f = c + sum(w * X[:, idx[k]] for k, w in legs.items())
        gsd.append(round(float((X[:, idx[p]] - f).std()), 4))
    else: gsd.append(0.0)
# customer markout weights, train intervals only
q = pd.read_csv("r5/r5_rfqs.csv"); q = q[q.interval_id <= 180]
fair = {}
for p in P:
    if p in rules: legs, c = cache[p]; fair[p] = c + sum(w * X[:, idx[k]] for k, w in legs.items())
    else: fair[p] = X[:, idx[p]]
sd = {p: np.diff(fair[p]).std() for p in P}
rows = []
for o in q.itertuples():
    t = (o.interval_id - 1) * 10; h = 30
    if t + h >= len(X): continue
    rows.append((o.customer_id, (1 if o.side == "BUY" else -1) * (fair[o.product_id][t + h] - fair[o.product_id][t]) / (sd[o.product_id] * np.sqrt(h))))
m = pd.DataFrame(rows, columns=["c", "m"]); g = m.groupby("c").m.agg(["mean", "count", "std"])
g["t"] = g["mean"] / (g["std"] / np.sqrt(g["count"]))
print(g.round(3).sort_values("t"), file=sys.stderr)
psd = [round(float(np.diff(X[:, idx[p]]).std()), 5) for p in P]
out = {"gsd": gsd, "psd": psd, "cust_t": {k: round(float(v), 2) for k, v in g.t.items()}}
rules_text = ";".join(f"{r['product']}={r['settlement']}" for r in csv.DictReader(open("r5/r5_settlement_rules.csv")) if r['settlement'] != "LAST_PRICE")
out["rules"] = rules_text
json.dump(out, open("round5/analysis/constants.json", "w"))
print(len(rules_text), "chars of rules")
