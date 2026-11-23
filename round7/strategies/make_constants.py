"""Write _constants_r7.txt: the Round 7 settlement rules, the independent legs' per-row log vol (bps) from the history,
and the risk groups, in the compact strings the bot body parses (parse_rules / parse_groups).

    python round7/strategies/make_constants.py
"""
import ast
import csv
import re
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
R7 = ROOT / "r7"


def literal(src, name):
    i = src.index(name + " = ") + len(name) + 3
    depth, j = 0, i
    while True:
        ch = src[j]
        if ch in "[{(":
            depth += 1
        elif ch in "]})":
            depth -= 1
            if depth == 0:
                return ast.literal_eval(src[i:j + 1])
        j += 1


def fmt(w):
    return f"{w:g}"


def main():
    with open(R7 / "r7_settlement_rules.csv", newline="") as f:
        rules = {r["product"]: r["settlement"] for r in csv.DictReader(f)}
    items = []
    for p, s in rules.items():
        if s == "LAST_PRICE":
            continue
        terms = []
        for t in s.split("+"):
            m = re.fullmatch(r"(?:([\d.]+)\*)?(K\d+)", t.strip())
            assert m, (p, s)
            terms.append(f"{fmt(float(m.group(1) or 1))}*{m.group(2)}")
        items.append(f"{p}={'+'.join(terms)}")
    rules_s = ";".join(items)

    import pandas as pd
    d = pd.read_csv(R7 / "r7_data.csv")
    indep = [p for p, s in rules.items() if s == "LAST_PRICE"]
    L = np.log(d[indep].to_numpy())
    vol = {p: round(float(np.diff(L[:, j]).std() * 1e4), 2) for j, p in enumerate(indep)}

    src = (R7 / "r7_exchange.py").read_text(encoding="utf-8")
    groups = literal(src, "PRODUCT_GROUPS")
    gitems = []
    for g in groups:
        ws = ",".join(f"{fmt(float(w))}*{q}" for q, w in g["weights"].items())
        nums = ",".join(fmt(float(g[k])) for k in ("interval_limit", "limit", "max_risk", "breach_penalty_per_unit",
                                                     "max_risk_penalty_per_unit"))
        gitems.append(f"{g['group_id']}={ws}|{nums}")
    groups_s = ";".join(gitems)
    out = f'RULES_R7 = "{rules_s}"\n\nVOL_BPS_R7 = {vol!r}\n\nGROUPS_R7 = "{groups_s}"\n'
    (HERE / "_constants_r7.txt").write_text(out, encoding="utf-8")
    print(f"wrote _constants_r7.txt: {len(items)} formulas, {len(vol)} vols (median {np.median(list(vol.values())):.1f} bps), "
          f"{len(groups)} groups, {len(out)} bytes")


if __name__ == "__main__":
    main()
