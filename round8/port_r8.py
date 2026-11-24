"""Port the team's R7 bots (and the arena's rival engines) to Round 8. TRAINING HALF ONLY for anything estimated from data.

    python round8/port_r8.py              # writes round8/ports/*.py and round8/constants_r8.json

The R8 history (300 intervals) is split at interval 150, as in R7 (round7/harsh/README.md section 1). Embedded data
estimates come from intervals 1-150; intervals 151-300 stay for testing (holdout replay) only.

Sayeed-family bots (Sayeed, Harsh v1/v2, kalp_harsh_r7, claude_r7_v2, Bhavay_r7_v2): one-line blocks
    RULES    settlement formulas (r8_settlement_rules.csv: kit rules, not data)
    VOL_BPS  one-interval move sd (bps) of each independent product: opening prices of intervals 1-150
    ROSTER   each customer's accuracy on the 6-INTERVAL fair move (R8 horizon, round8/analysis/horizon_check.py),
             RFQs of intervals 1-144 so the scored move ends inside the training half
and the constructor default horizon=4 -> 6.
Kalp-core bots (arena rivals only): RULES_R7 / VOL_BPS_R7 (per 0.5 s row) / GROUPS_R7 / SPECS_R7 / ROSTER_R7 get R8 values
(names kept), horizon=4 -> 6.
"""
import ast
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
KIT = ROOT / "r8"
SPLIT = 150
HORIZON = 6
RPI = 10

SAYEED_FAMILY = {
    "sayeed_r8": "round7/sayeed/sayeed_r7.py",
    "harsh_v1_r8": "round7/harsh/harsh_r7_v1_fast.py",
    "harsh_v2_r8": "round7/harsh/harsh_r7_v2.py",
    "kalp_harsh_r8": "round7/strategies/kalp_harsh_r7_fast.py",
    "claude_v2_r8": "round7/claude/claude_r7_v2.py",
    "claude_v1_r8": "round7/claude/claude_r7.py",
    "bhavay_v2_r8": "round7/bhavay/Bhavay_r7_v2.py",
}
KALP_FAMILY = {
    "kalp_core_r8": "round7/strategies/kalp_r7_core.py",
    "kalp_port_r8": "round7/strategies/kalp_r7_port.py",
}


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
    with open(KIT / "r8_settlement_rules.csv", newline="") as f:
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
    with open(KIT / "r8_data.csv", newline="") as f:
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
    # per-row (0.5 s) vol for Kalp's core, rows of intervals 1-150 only
    Lr = np.log(P[: first[SPLIT] + RPI])
    vol_row = {p: round(float(np.diff(Lr[:, col[p]]).std() * 1e4), 2) for p in indep}
    hit = defaultdict(list)
    with open(KIT / "r8_rfqs.csv", newline="") as f:
        for r in csv.DictReader(f):
            t = int(r["interval_id"]) - 1
            if t + HORIZON < SPLIT:
                s = 1 if r["side"] == "BUY" else -1
                mv = L[t + HORIZON, col[r["product_id"]]] - L[t, col[r["product_id"]]]
                if mv != 0:
                    hit[r["customer_id"]].append(s * mv > 0)
    roster = {c: round(float(np.mean(v)), 3) for c, v in sorted(hit.items(), key=lambda cv: -np.mean(cv[1]))}
    counts = {c: len(v) for c, v in hit.items()}
    src = (KIT / "r8_exchange.py").read_text(encoding="utf-8")
    specs = literal(src, "PRODUCT_SPECS")
    groups = literal(src, "PRODUCT_GROUPS")
    return dict(rules=rules, raw=raw, vol_int=vol_int, vol_row=vol_row, roster=roster, counts=counts, specs=specs,
                groups=groups)


def port_sayeed(src, C):
    out = []
    seen = set()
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
    n = text.count("def __init__(self, horizon=4,")
    assert n == 1, n
    return text.replace("def __init__(self, horizon=4,", f"def __init__(self, horizon={HORIZON},")


def port_kalp(src, C):
    items = []
    for p, s in C["raw"].items():
        if s == "LAST_PRICE":
            continue
        items.append(f"{p}={'+'.join(f'{fmt(w)}*{q}' for q, w in C['rules'][p].items())}")
    rules_s = ";".join(items)
    gitems = []
    for g in C["groups"]:
        ws = ",".join(f"{fmt(float(w))}*{q}" for q, w in g["weights"].items())
        nums = ",".join(fmt(float(g[k])) for k in ("interval_limit", "limit", "max_risk", "breach_penalty_per_unit",
                                                     "max_risk_penalty_per_unit"))
        gitems.append(f"{g['group_id']}={ws}|{nums}")
    ids = list(C["specs"])
    cols = {"ids": ids}
    for f in ("tick_size", "lot_size", "max_long", "max_short", "interval_max_long", "interval_max_short", "fee_per_unit",
              "fee_rate", "liquidity", "impact_half_life", "max_risk"):
        cols[f] = [C["specs"][p].get(f) for p in ids]
    roster = ", ".join(f'"{c}": {x}' for c, x in C["roster"].items())
    src = re.sub(r'^RULES_R7 = ".*"$', lambda _: f'RULES_R7 = "{rules_s}"', src, count=1, flags=re.M)
    src = re.sub(r"^VOL_BPS_R7 = \{.*\}$", lambda _: f"VOL_BPS_R7 = {C['vol_row']!r}", src, count=1, flags=re.M)
    src = re.sub(r'^GROUPS_R7 = ".*"$', lambda _: f'GROUPS_R7 = "{";".join(gitems)}"', src, count=1, flags=re.M)
    src = re.sub(r"^SPECS_R7 = \{.*\}$", lambda _: f"SPECS_R7 = {cols!r}", src, count=1, flags=re.M)
    src = re.sub(r"^ROSTER_R7 = \{.*?\}$", lambda _: f"ROSTER_R7 = {{{roster}}}", src, count=1, flags=re.M | re.S)
    n = len(re.findall(r"\bhorizon=4\b", src))
    assert n >= 1, n
    return re.sub(r"\bhorizon=4\b", f"horizon={HORIZON}", src)


def main():
    C = constants()
    outdir = HERE / "ports"
    outdir.mkdir(exist_ok=True)
    for name, path in SAYEED_FAMILY.items():
        text = port_sayeed((ROOT / path).read_text(encoding="utf-8"), C)
        assert not re.search(r"['\"]K\d{3}['\"]", text), name
        hdr = f"# R8 port of {path} by round8/port_r8.py: R8 rules, train-half (intervals 1-150) vol and roster, horizon {HORIZON}.\n"
        (outdir / f"{name}.py").write_text(hdr + text, encoding="utf-8", newline="\n")
        print("ported", name)
    for name, path in KALP_FAMILY.items():
        text = port_kalp((ROOT / path).read_text(encoding="utf-8"), C)
        assert not re.search(r"['\"=*]K\d{3}", text), name
        hdr = f"# R8 port of {path} by round8/port_r8.py (arena rival engine): R8 constants, horizon {HORIZON}.\n"
        (outdir / f"{name}.py").write_text(hdr + text, encoding="utf-8", newline="\n")
        print("ported", name)
    (HERE / "constants_r8.json").write_text(json.dumps({"roster_train_h6": C["roster"], "roster_counts": C["counts"],
                                                         "vol_int_bps_train": C["vol_int"], "split": SPLIT,
                                                         "horizon": HORIZON}, indent=1))
    print("roster (train half, 6-interval move):", C["roster"])
    print("median interval vol (bps):", np.median(list(C["vol_int"].values())))


if __name__ == "__main__":
    main()
