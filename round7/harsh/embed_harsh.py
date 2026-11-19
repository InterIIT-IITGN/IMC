"""Write the kit's numbers into harsh_r7_v1.py (bots may not read files at run time). TRAINING HALF ONLY.

    python round7/harsh/embed_harsh.py

The R7 history (300 intervals) is split at interval 150: everything the bot embeds that is estimated from data comes from
intervals 1-150; intervals 151-300 are kept for testing (holdout replay) and never used to build or tune the bot.

RULES    settlement formula of each formula product (from r7_settlement_rules.csv: rules, not data)
VOL_BPS  one-interval move (sd, bps) of each independent product, intervals 1-150
ROSTER   each customer's accuracy: share of its RFQs (intervals 1-146) whose side matched the fair move over the
         next 4 intervals (the move ends inside the training half)
"""
import csv
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SPLIT = 150
HORIZON = 4


def main(bot=Path(__file__).with_name("harsh_r7_v1.py")):
    kit = ROOT / "r7"
    rules = {}
    with open(kit / "r7_settlement_rules.csv", newline="") as f:
        rd = csv.reader(f)
        next(rd)
        for product, text in rd:
            if text.strip() == "LAST_PRICE":
                continue
            terms = {}
            for t in text.split("+"):
                m = re.match(r"(?:([\d.]+)\*)?([A-Z]\d+)$", t.strip())
                terms[m.group(2)] = terms.get(m.group(2), 0.0) + float(m.group(1) or 1)
            rules[product] = terms
    with open(kit / "r7_data.csv", newline="") as f:
        rd = csv.reader(f)
        head = next(rd)
        rows = [r for r in rd]
    interval = np.array([int(r[1]) for r in rows])
    P = np.array([[float(x) for x in r[3:]] for r in rows])
    col = {p: i for i, p in enumerate(head[3:])}
    # opening prices of intervals 1..SPLIT (interval k opens at its first row)
    opens = P[[int(np.argmax(interval == k)) for k in range(1, SPLIT + 1)]]
    L = np.log(opens)
    vol = {p: round(float(np.diff(L[:, col[p]]).std() * 1e4), 1) for p in col if p not in rules}
    hit = defaultdict(list)
    with open(kit / "r7_rfqs.csv", newline="") as f:
        for r in csv.DictReader(f):
            t = int(r["interval_id"]) - 1
            if t + HORIZON < SPLIT:                     # the scored move ends inside the training half
                s = 1 if r["side"] == "BUY" else -1
                mv = L[t + HORIZON, col[r["product_id"]]] - L[t, col[r["product_id"]]]
                if mv != 0:
                    hit[r["customer_id"]].append(s * mv > 0)
    roster = {c: round(float(np.mean(v)), 3) for c, v in sorted(hit.items(), key=lambda cv: -np.mean(cv[1]))}
    block = f"# <<< CONSTANTS\nRULES = {rules!r}\nVOL_BPS = {vol!r}\nROSTER = {roster!r}\n# >>> CONSTANTS"
    src = bot.read_text(encoding="utf-8")
    new = re.sub(r"# <<< CONSTANTS.*?# >>> CONSTANTS", lambda _: block, src, flags=re.S)
    bot.write_text(new, encoding="utf-8", newline="\n")
    print(f"{bot.name}: {len(rules)} formulas, {len(vol)} independent products (median vol {np.median(list(vol.values())):.0f} bps)")
    print("roster (train half):", roster, {c: len(v) for c, v in hit.items()})


if __name__ == "__main__":
    main()
