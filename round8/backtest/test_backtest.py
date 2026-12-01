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


def test_r9_settings_match_the_r9_kit():
    from r9.r9_exchange import ROUND_INFO
    from round8.backtest.gen_session import Fit
    from round8.backtest.hidden_live import settings
    s = settings(rn="r9")
    ids = {r["customer_id"] for r in csv.DictReader(open(ROOT / "r9" / "r9_rfqs.csv"))}
    assert set(s["ROSTER"]) == ids and len(ids) == 12
    assert s["HORIZON_INTERVALS"] == 5 and ROUND_INFO["MAX_RFQS_PER_INTERVAL"] == 300
    assert s["EVENT_RULES"][0]["latest"] <= ROUND_INFO["NUM_INTERVALS"]
    fit = Fit("r9")
    assert len(fit.products) == 300 and fit.products[0] == "T001"
    assert len({round(x, 12) for x in s["IMPACT_CAP"]}) == 2 and s["IMPACT_CAP"] == [0.002, 0.010]
