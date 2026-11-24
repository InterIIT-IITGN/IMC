"""python -m pytest round8/backtest/test_backtest.py -q"""
import collections
import csv
import random
from pathlib import Path

from round8.backtest.backtest import points_for
from round8.backtest.serve import LiveServer

ROOT = Path(__file__).resolve().parents[2]


class FakePeer:
    def __init__(self, name, log):
        self.name, self.log = name, log

    def send(self, event):
        self.log.append((self.name, event["n"]))


def test_broadcast_order_is_random_and_complete():
    s = object.__new__(LiveServer)
    log = []
    s.peers = {f"d{i}": FakePeer(f"d{i}", log) for i in range(23)}
    s.order_rng, s.version_time = random.Random(1), {}
    first = collections.Counter()
    for n in range(4600):
        log.clear()
        s.publish([("*", {"type": "prices", "price_version": n, "n": n}), ("d3", {"type": "fill", "n": n})])
        assert sorted(name for name, _ in log[:23]) == sorted(s.peers) and log[23] == ("d3", n)
        first[log[0][0]] += 1
    assert len(first) == 23 and max(first.values()) < 2 * 4600 / 23        # every seat is first about equally often


def test_points_match_the_official_r7_table():
    rows = list(csv.DictReader(open(ROOT / "r7" / "scoring.csv")))
    table = {r["team"]: {"mean_pnl": float(r["mean_pnl"]), "notional": float(r["customer_notional"]),
                         "orders": int(r["customer_orders"])} for r in rows}
    pts = points_for(table, 23)
    for r in rows:
        assert abs(pts[r["team"]] - float(r["total_points"])) < 0.02, r["team"]
