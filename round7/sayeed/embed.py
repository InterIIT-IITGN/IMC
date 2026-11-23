"""Write the kit's numbers into the bot (bots may not read files at run time).

    python round7/sayeed/embed.py [--kit r7] [--horizon 4] [--bot round7/sayeed/sayeed_r7.py]

RULES    settlement formula of each formula product, {product: {product: weight}}
VOL_BPS  one-interval move (sd, bps) of each independent product in the history
ROSTER   each customer's accuracy: share of its RFQs whose side matched the fair move over `horizon` intervals
"""
import argparse
import csv
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit", default="r7")
    ap.add_argument("--horizon", type=int, default=4)
    ap.add_argument("--bot", default=str(Path(__file__).with_name("sayeed_r7.py")))
    a = ap.parse_args()
    kit = ROOT / a.kit
    rules = {}
    with open(kit / f"{a.kit}_settlement_rules.csv", newline="") as f:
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
    with open(kit / f"{a.kit}_data.csv", newline="") as f:
        rd = csv.reader(f)
        head = next(rd)
        rows = [r for r in rd]
    interval = np.array([int(r[1]) for r in rows])
    P = np.array([[float(x) for x in r[3:]] for r in rows])
    col = {p: i for i, p in enumerate(head[3:])}
    opens = P[[int(np.argmax(interval == k)) for k in range(1, interval.max() + 1)]]
    L = np.log(opens)
    vol = {p: round(float(np.diff(L[:, col[p]]).std() * 1e4), 1) for p in col if p not in rules}
    hit = defaultdict(list)
    with open(kit / f"{a.kit}_rfqs.csv", newline="") as f:
        for r in csv.DictReader(f):
            t = int(r["interval_id"]) - 1
            if t + a.horizon < len(L):
                s = 1 if r["side"] == "BUY" else -1
                hit[r["customer_id"]].append(s * (L[t + a.horizon, col[r["product_id"]]] - L[t, col[r["product_id"]]]) > 0)
    roster = {c: round(float(np.mean(v)), 3) for c, v in sorted(hit.items(), key=lambda cv: -np.mean(cv[1]))}
    block = f"# <<< CONSTANTS\nRULES = {rules!r}\nVOL_BPS = {vol!r}\nROSTER = {roster!r}\n# >>> CONSTANTS"
    bot = Path(a.bot)
    src = bot.read_text(encoding="utf-8")
    new = re.sub(r"# <<< CONSTANTS.*?# >>> CONSTANTS", lambda _: block, src, flags=re.S)
    bot.write_text(new, encoding="utf-8", newline="\n")
    print(f"{bot.name}: {len(rules)} formulas, {len(vol)} independent products (median vol {np.median(list(vol.values())):.0f} bps)")
    print("roster:", roster)


if __name__ == "__main__":
    main()
