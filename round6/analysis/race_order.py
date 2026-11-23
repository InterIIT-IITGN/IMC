"""Who reaches the exchange first? From demo sessions' trades.csv (kit/run_demo.py --output DIR).

    python round6/analysis/race_order.py DIR [DIR ...]

For every interval, dealers are ranked by their first exchange trade (execution order = arrival order at the exchange).
Prints, per dealer over all the given sessions: the share of intervals in which it traded first, its mean rank among the
dealers that traded in the interval, and the number of intervals it traded in.
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path


def main(folders):
    first = defaultdict(int); ranks = defaultdict(list)
    n_int = 0
    for folder in folders:
        f = Path(folder) / "trades.csv"
        if not f.is_file():
            continue
        seen = defaultdict(dict)            # interval -> dealer -> first trade_no
        with open(f, newline="", encoding="utf-8") as h:
            for r in csv.DictReader(h):
                if r["counterparty"] != "exchange":
                    continue
                d = seen[int(r["interval_id"])]
                d.setdefault(r["dealer_id"], int(r["trade_no"]))
        for k, d in seen.items():
            order = sorted(d, key=d.get)
            n_int += 1
            first[order[0]] += 1
            for j, name in enumerate(order):
                ranks[name].append(j + 1)
    print(f"{n_int} intervals with exchange trades")
    for name in sorted(ranks):
        r = ranks[name]
        print(f"  {name:10s} first in {100.0 * first[name] / max(n_int, 1):5.1f} %   mean rank {sum(r) / len(r):.2f}   "
              f"traded in {len(r)} intervals")


if __name__ == "__main__":
    main(sys.argv[1:])
