"""Port the team's R8 bots to Round 9. TRAINING HALF ONLY for anything estimated from data.

    python round9/port_r9.py              # writes round9/strategies/*_r9.py and round9/constants_r9.json

The R9 history (300 intervals) is split at interval 150, as in R7 / R8. Embedded data estimates come from intervals 1-150;
intervals 151-300 stay for testing only. Same method as round8/port_r8.py (branch raj_r8):
    RULES    settlement formulas (r9_settlement_rules.csv: kit rules, not data)
    VOL_BPS  one-interval move sd (bps) of each independent product: opening prices of intervals 1-150
    ROSTER   each customer's accuracy on the 5-INTERVAL fair move (R9 horizon, round9/analysis/horizon.py: peak at exactly
             50 rows in both halves), RFQs of intervals 1-145 so the scored move ends inside the training half
and the constructor default horizon=6 -> 5. Every other line of the source is unchanged.
"""
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
KIT = ROOT / "r9"
SPLIT = 150
HORIZON = 6 - 1
PREFIX = "T"

BOTS = {   # R8 source -> R9 name
    "raj_r9_v3": "round8/strategies/raj_r8_v3.py",           # the R8 submission (team 3089)
    "raj_r9_v3_live": "round8/strategies/raj_r8_v3_live.py", # same, with Kalp's default-off L-options (L2c cut etc.)
    "harsh_r9_v2": "round8/strategies/harsh_r8_v2.py",       # raj_v3 + flow budget option + rate guard + q options
    "best_r9": "round8/strategies/best_r8.py",               # harsh_v1 + q_alpha 2 (intra-interval gap trades)
    "harsh_r9_v1": "round8/strategies/harsh_r8_v1.py",
}


def constants():
    with open(KIT / "r9_settlement_rules.csv", newline="") as f:
        raw = {r["product"]: r["settlement"].strip() for r in csv.DictReader(f)}
    rules = {}
    for p, s in raw.items():
        if s == "LAST_PRICE":
            continue
        terms = {}
        for t in s.split("+"):
            m = re.fullmatch(r"(?:([\d.]+)\*)?([A-Z]\d+)", t.strip())
            assert m, (p, s)
            terms[m.group(2)] = terms.get(m.group(2), 0.0) + float(m.group(1) or 1)
        rules[p] = terms
    with open(KIT / "r9_data.csv", newline="") as f:
        rd = csv.reader(f)
        head = next(rd)
        rows = [r for r in rd]
    interval = np.array([int(r[1]) for r in rows])
    P = np.array([[float(x) for x in r[3:]] for r in rows])
    col = {p: i for i, p in enumerate(head[3:])}
    indep = [p for p in col if p not in rules]
    first = {k: int(np.argmax(interval == k)) for k in range(1, SPLIT + 1)}
    opens = P[[first[k] for k in range(1, SPLIT + 1)]]
    L = np.log(opens)
    vol_int = {p: round(float(np.diff(L[:, col[p]]).std() * 1e4), 1) for p in indep}
    hit = defaultdict(list)
    with open(KIT / "r9_rfqs.csv", newline="") as f:
        for r in csv.DictReader(f):
            t = int(r["interval_id"]) - 1
            if t + HORIZON < SPLIT:
                s = 1 if r["side"] == "BUY" else -1
                mv = L[t + HORIZON, col[r["product_id"]]] - L[t, col[r["product_id"]]]
                if mv != 0:
                    hit[r["customer_id"]].append(s * mv > 0)
    roster = {c: round(float(np.mean(v)), 3) for c, v in sorted(hit.items(), key=lambda cv: -np.mean(cv[1]))}
    counts = {c: len(v) for c, v in hit.items()}
    return dict(rules=rules, vol_int=vol_int, roster=roster, counts=counts)


def port(src, C):
    out, seen = [], set()
    for line in src.split("\n"):
        if line.startswith("RULES = "):
            line = f"RULES = {C['rules']!r}"; seen.add("RULES")
        elif line.startswith("VOL_BPS = "):
            line = f"VOL_BPS = {C['vol_int']!r}"; seen.add("VOL_BPS")
        elif line.startswith("ROSTER = "):
            line = f"ROSTER = {C['roster']!r}"; seen.add("ROSTER")
        out.append(line)
    assert seen == {"RULES", "VOL_BPS", "ROSTER"}, seen
    text = "\n".join(out)
    n = text.count("def __init__(self, horizon=6,")
    assert n == 1, n
    text = text.replace("def __init__(self, horizon=6,", f"def __init__(self, horizon={HORIZON},")
    assert not re.search(r"['\"]M\d{3}['\"]", text), "an R8 product id is left"
    return text


def main():
    C = constants()
    out = HERE / "strategies"
    out.mkdir(exist_ok=True)
    for name, path in BOTS.items():
        text = port((ROOT / path).read_text(encoding="utf-8"), C)
        hdr = (f"# R9 port of {path} by round9/port_r9.py: R9 rules, train-half (intervals 1-150) vol and roster, "
               f"horizon {HORIZON}.\n")
        (out / f"{name}.py").write_text(hdr + text, encoding="utf-8", newline="\n")
        print("ported", name)
    (HERE / "constants_r9.json").write_text(json.dumps({"roster_train_h5": C["roster"], "roster_counts": C["counts"],
                                                         "vol_int_bps_train": C["vol_int"], "split": SPLIT,
                                                         "horizon": HORIZON}, indent=1))
    print("roster (train half, 5-interval move):", C["roster"])
    print("median interval vol (bps):", np.median(list(C["vol_int"].values())))
    port_crowd()



def port_crowd():
    """kalp_r8_core (the backtester's crowd) -> R9: its RULES/VOL/GROUPS/SPECS/ROSTER lines (names kept) and horizon 5.
    Per-row vol and the roster from the train half, as build_kalp.py does for R8."""
    import ast
    src = (ROOT / "round8/strategies/kalp_r8_core.py").read_text(encoding="utf-8")
    sys.path.insert(0, str(ROOT / "round8" / "strategies"))
    import build_kalp as bk
    ex = (KIT / "r9_exchange.py").read_text(encoding="utf-8")
    with open(KIT / "r9_settlement_rules.csv", newline="") as f:
        rules = {r["product"]: r["settlement"] for r in csv.DictReader(f)}
    items = []
    for p, s in rules.items():
        if s == "LAST_PRICE":
            continue
        terms = []
        for t in s.split("+"):
            m = re.fullmatch(r"(?:([\d.]+)\*)?(T\d+)", t.strip())
            assert m, (p, s)
            terms.append(f"{bk.fmt(float(m.group(1) or 1))}*{m.group(2)}")
        items.append(f"{p}={'+'.join(terms)}")
    with open(KIT / "r9_data.csv", newline="") as f:
        rd = csv.reader(f)
        head = next(rd)
        rows = [r for r in rd]
    P = np.array([[float(x) for x in r[3:]] for r in rows])
    interval = np.array([int(r[1]) for r in rows])
    col = {p: i for i, p in enumerate(head[3:])}
    indep = [p for p, s in rules.items() if s == "LAST_PRICE"]
    last = int(np.argmax(interval == SPLIT)) + 10
    L = np.log(P[:last, [col[p] for p in indep]])
    vol = {p: round(float(np.diff(L[:, j]).std() * 1e4), 2) for j, p in enumerate(indep)}
    gitems = []
    for g in bk.literal(ex, "PRODUCT_GROUPS"):
        ws = ",".join(f"{bk.fmt(float(w))}*{q}" for q, w in g["weights"].items())
        nums = ",".join(bk.fmt(float(g[k])) for k in ("interval_limit", "limit", "max_risk", "breach_penalty_per_unit",
                                                        "max_risk_penalty_per_unit"))
        gitems.append(f"{g['group_id']}={ws}|{nums}")
    specs = bk.literal(ex, "PRODUCT_SPECS")
    ids = sorted(specs)
    fields = ["tick_size", "lot_size", "max_long", "max_short", "interval_max_long", "interval_max_short",
              "fee_per_unit", "fee_rate", "liquidity", "impact_half_life", "max_risk"]
    cols = {"ids": ids, **{f: [specs[q].get(f) for q in ids] for f in fields}}
    roster = constants()["roster"]
    src = re.sub(r'^RULES_R8 = ".*"$', lambda _: f'RULES_R8 = "{";".join(items)}"', src, count=1, flags=re.M)
    src = re.sub(r"^VOL_BPS_R8 = \{.*\}$", lambda _: f"VOL_BPS_R8 = {vol!r}", src, count=1, flags=re.M)
    src = re.sub(r'^GROUPS_R8 = ".*"$', lambda _: f'GROUPS_R8 = "{";".join(gitems)}"', src, count=1, flags=re.M)
    src = re.sub(r"^SPECS_R8 = \{.*\}$", lambda _: f"SPECS_R8 = {cols!r}", src, count=1, flags=re.M)
    src = re.sub(r"^ROSTER_R8 = \{.*?\}$", lambda _: f"ROSTER_R8 = {roster!r}", src, count=1, flags=re.M | re.S)
    n = len(re.findall(r"\bhorizon=6\b", src))
    assert n >= 1, n
    src = re.sub(r"\bhorizon=6\b", f"horizon={HORIZON}", src)
    assert not re.search(r"['\"=*]M\d{3}", src), "an R8 id is left in the crowd bot"
    hdr = "# R9 port of round8/strategies/kalp_r8_core.py (the backtester's crowd) by round9/port_r9.py: R9 constants, horizon 5.\n"
    (HERE / "strategies" / "kalp_r9_core.py").write_text(hdr + src, encoding="utf-8", newline="\n")
    print("ported kalp_r9_core (crowd)")


if __name__ == "__main__":
    sys.exit(main())
