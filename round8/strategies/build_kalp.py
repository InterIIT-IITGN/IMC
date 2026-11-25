"""Build the Kalp-lineage Round 8 bots (the R6 final's body, with round7's E48 speed work) as single files.

    python round8/strategies/build_kalp.py

The body is round7/strategies/_body_core.py with the R8 names (RULES_R8, VOL_BPS_R8, GROUPS_R8, SPECS_R8, ROSTER_R8) and
the R8 customer horizon (6 intervals). Constants come from the r8 kit and history. Each bot = this body with its settings
as constructor defaults (submissions must carry their numbers as defaults).
"""
import ast
import csv
import re
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
R8 = ROOT / "r8"
R7S = ROOT / "round7" / "strategies"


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


def constants():
    """RULES / VOL_BPS / GROUPS in the compact strings the body parses, and SPECS columnar (as round7's tools)."""
    with open(R8 / "r8_settlement_rules.csv", newline="") as f:
        rules = {r["product"]: r["settlement"] for r in csv.DictReader(f)}
    items = []
    for p, s in rules.items():
        if s == "LAST_PRICE":
            continue
        terms = []
        for t in s.split("+"):
            m = re.fullmatch(r"(?:([\d.]+)\*)?(M\d+)", t.strip())
            assert m, (p, s)
            terms.append(f"{fmt(float(m.group(1) or 1))}*{m.group(2)}")
        items.append(f"{p}={'+'.join(terms)}")
    with open(R8 / "r8_data.csv", newline="") as f:
        rd = csv.reader(f)
        head = next(rd)
        P = np.array([[float(x) for x in r[3:]] for r in rd])
    col = {p: i for i, p in enumerate(head[3:])}
    indep = [p for p, s in rules.items() if s == "LAST_PRICE"]
    L = np.log(P[:, [col[p] for p in indep]])
    vol = {p: round(float(np.diff(L[:, j]).std() * 1e4), 2) for j, p in enumerate(indep)}
    src = (R8 / "r8_exchange.py").read_text(encoding="utf-8")
    gitems = []
    for g in literal(src, "PRODUCT_GROUPS"):
        ws = ",".join(f"{fmt(float(w))}*{q}" for q, w in g["weights"].items())
        nums = ",".join(fmt(float(g[k])) for k in ("interval_limit", "limit", "max_risk", "breach_penalty_per_unit",
                                                     "max_risk_penalty_per_unit"))
        gitems.append(f"{g['group_id']}={ws}|{nums}")
    specs = literal(src, "PRODUCT_SPECS")
    ids = sorted(specs)
    fields = ["tick_size", "lot_size", "max_long", "max_short", "interval_max_long", "interval_max_short",
              "fee_per_unit", "fee_rate", "liquidity", "impact_half_life", "max_risk"]
    cols = {"ids": ids, **{f: [specs[q].get(f) for q in ids] for f in fields}}
    return (f'RULES_R8 = "{";".join(items)}"\n\nVOL_BPS_R8 = {vol!r}\n\nGROUPS_R8 = "{";".join(gitems)}"\n\n'
            f"SPECS_R8 = {cols!r}\n")


# R8 customer accuracies: agreement of the side with the 6-interval fair move (60 rows) in r8_rfqs.csv (round8/EDA.md)
ROSTER = ('ROSTER_R8 = {"EL5P": 0.568, "WL2X": 0.567, "HL4I": 0.556, "XA9V": 0.510, "KY0S": 0.509, "VC9Y": 0.507,\n'
          '             "MF4H": 0.498, "QN1N": 0.496, "MM8M": 0.490, "WC5L": 0.454, "FI8G": 0.441, "MH8G": 0.441}\n')

# settings, as in round7/strategies/build.py
FB = {"book_formula": True, "book_vs_screen": False, "cap_frac": 0.97, "book_frac": 1.0, "hedge_frac": 0.99, "book_gamma": 1.5}
HF = {"fair_mode": "hybrid", "fade": True, "fade_k": 0.5}
BAL = {**FB, "order_bonus": 6.0, "vol_bonus_bps": 6.0, "bonus_budget": 50.0}
FINAL6 = {**BAL, **HF, "share_target": 0.15, "loss_frac": 0.08, "bonus_budget": 5.0, "budget_band": 100.0,
          "profile_prior": 30.0, "bk_from": 40, "bk_w": 1.0, "bk_floor": 0.4}
FINAL7 = {**FINAL6, "loss_frac": 0.35, "boost_max": 20.0}

BOTS = {
    "kalp_r8_core.py": ("R8 core dealer with the body's own defaults (the backtester crowd: round8/fields/make_bt_field.py CROWDS).", {}),
    "kalp_r8_r6set.py": ("R8 port of the R6 final (live R6: 3rd, PnL 106k/session): alpha-priced quotes, hybrid fair, fade, "
                         "row-0 alpha book, flow-share controller (loss_frac 0.08), signal gate, book controller. R8 rules, "
                         "roster, horizon 6.", FINAL6),
    "kalp_r8_r7set.py": ("R8 port of the R7 Kalp final settings (flow budget loss_frac 0.35, boost cap 20). R8 rules, roster, "
                         "horizon 6.", FINAL7),
}

HEADER = '''import math
import os
import time

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_v] = "1"           # numpy's BLAS on one thread (set before numpy is imported): round7 E48

import numpy as np
'''


def body_r8():
    src = (R7S / "_body_core.py").read_text(encoding="utf-8")
    body = src.replace("_R7", "_R8")
    body, n = re.subn(r"(\n\s+horizon=)4(,)", r"\g<1>6\2", body, count=1)
    assert n == 1, "horizon default not found in the constructor"
    return body.replace("r7/note.md", "r8/note.md").replace("Round 7", "Round 8").replace("R7 ", "R8 ")


def set_defaults(body, overrides):
    i = body.index("    def __init__(self,")
    j = body.index("):", i)
    sig = body[i:j]
    for key, val in overrides.items():
        pat = rf"(\b{key}=)([^,\n]+)"
        if not re.search(pat, sig):
            raise KeyError(f"{key} is not a constructor parameter")
        sig = re.sub(pat, lambda m: m.group(1) + repr(val), sig, count=1)
    return body[:i] + sig + body[j:]


def main():
    const = constants()
    for out, (doc, overrides) in BOTS.items():
        body = set_defaults(body_r8(), overrides)
        text = (f'"""{doc}\n\nBuilt by round8/strategies/build_kalp.py from round7/strategies/_body_core.py with defaults '
                f'{overrides}; edit the body or the build script, not this file."""\n' + HEADER + "\n" + const + "\n" + ROSTER + body)
        (HERE / out).write_text(text, encoding="utf-8", newline="\n")
        print("built", out, len(text), "bytes")


if __name__ == "__main__":
    main()
