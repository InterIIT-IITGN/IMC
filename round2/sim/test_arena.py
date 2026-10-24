"""Tests for round2/sim/arena.py. Run: python round2/sim/test_arena.py (plain asserts, well under a minute)."""
import json
import math
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from round2.sim.arena import clean, plan_heats, run_arena  # noqa: E402

QUOTER = '''
from rfq.sdk import round_quote

class Dealer:
    def __init__(self, edge=0.05):
        self.edge = edge
    def quote(self, orders, market, portfolio):
        out = {}
        for o in orders:
            fair = market["prices"][o["product_id"]]
            tick = market["products"][o["product_id"]]["tick_size"]
            px = fair + self.edge if o["side"] == "BUY" else fair - self.edge
            out[o["order_id"]] = round_quote(px, tick, o["side"])
        return out
    def hedge(self, market, portfolio):
        return []
'''
SILENT = '''
class Dealer:
    def quote(self, orders, market, portfolio):
        return {}
    def hedge(self, market, portfolio):
        return []
'''
RAISER = '''
class Dealer:
    def quote(self, orders, market, portfolio):
        raise RuntimeError("boom")
    def hedge(self, market, portfolio):
        return []
'''
TMP = Path(tempfile.mkdtemp(prefix="arena_test_"))
for name, src in (("quoter", QUOTER), ("silent", SILENT), ("raiser", RAISER)):
    (TMP / f"{name}.py").write_text(src)
SMALL = dict(intervals=3, rfqs=12)


def bot(name, label=None, **params):
    return (label or name, str(TMP / f"{name}.py"), params)


def pnls(res):
    return [s["pnl"] for s in res["scenarios"]]


def test_determinism():
    bots = [bot("quoter", "q1", edge=0.03), bot("quoter", "q2", edge=0.08), bot("silent")]
    sc = [("medium", "clean"), ("none", "heavy")]
    a = run_arena(bots, sc, sessions=4, mode="pit", jobs=1, **SMALL)
    b = run_arena(bots, sc, sessions=4, mode="pit", jobs=2, **SMALL)
    assert pnls(a) == pnls(b), "same arguments must give the same PnL (any number of workers)"
    assert a["overall"] == b["overall"]


def test_heats_equal_appearance():
    bots = [bot("quoter", f"q{i}", edge=0.02 + 0.01 * i) for i in range(9)]
    res = run_arena(bots, [("medium", "clean")], sessions=6, mode="heats", heat_size=4, jobs=1, **SMALL)
    assert res["config"]["tasks"] == 6 * 3                          # ceil(9/4) = 3 heats per round
    counts = {r["label"]: r["sessions"] for r in res["overall"]}
    assert len(counts) == 9 and set(counts.values()) == {6}, counts
    for rnd in range(5):                                           # balanced, disjoint, complete
        parts = plan_heats(9, 1, rnd, 4)
        assert sorted(len(p) for p in parts) == [3, 3, 3]
        assert sorted(i for p in parts for i in p) == list(range(9))
    assert plan_heats(9, 1, 0, 4) == plan_heats(9, 1, 0, 4)
    assert plan_heats(9, 1, 0, 4) != plan_heats(9, 1, 1, 4)
    res2 = run_arena(bots, [("medium", "clean")], sessions=3, mode="heats", heats=2, jobs=1, **SMALL)
    assert res2["config"]["tasks"] == 3 * 2


def test_pit_rank_average():
    bots = [bot("silent", f"s{i}") for i in range(10)]
    res = run_arena(bots, [("none", "clean")], sessions=3, mode="pit", jobs=1, **SMALL)
    ranks = [r["mean_rank"] for r in res["overall"]]
    assert abs(sum(ranks) / len(ranks) - 5.5) < 1e-6 and all(abs(r - 5.5) < 1e-6 for r in ranks), ranks
    # real bots: mean ranks still average (n+1)/2, and the tighter quoter beats the silent one
    mix = [bot("quoter", "q1", edge=0.03), bot("quoter", "q2", edge=0.1), bot("silent")]
    r = run_arena(mix, [("none", "clean")], sessions=6, mode="pit", jobs=1, **SMALL)
    assert abs(sum(x["mean_rank"] for x in r["overall"]) / 3 - 2.0) < 1e-6
    assert r["overall"][0]["label"] in ("q1", "q2") and abs(sum(x["win_pct"] for x in r["overall"]) - 100) < 1e-6


def test_stopped_bot():
    bots = [bot("raiser"), bot("quoter", "q"), bot("silent")]
    res = run_arena(bots, [("medium", "clean")], sessions=3, mode="pit", jobs=1, **SMALL)
    rows = {r["label"]: r for r in res["overall"]}
    assert rows["raiser"]["stopped"] == 3 and rows["q"]["stopped"] == 0 and rows["silent"]["stopped"] == 0
    assert res["config"]["failed_sessions"] == 0 and rows["q"]["units"] > 0


def test_json_roundtrip_and_clean():
    assert clean({"a": float("nan"), "b": [float("inf"), 1.23456789]}) == {"a": None, "b": [None, 1.2346]}
    bots = [bot("quoter", "q1"), bot("silent")]
    res = run_arena(bots, [("tight", "heavy")], sessions=3, mode="pit", jobs=1, record=2, **SMALL)
    text = json.dumps(res, allow_nan=False)                         # raises on NaN / inf
    assert json.loads(text) == res
    assert len(res["recorded"]) == 2
    rec = res["recorded"][0]
    assert rec["scenario"] == ["tight", "heavy"] and len(rec["trace"]["pv"]) == len(rec["trace"]["prices"])
    assert set(rec["trace"]["pnl"]) == {"q1", "silent"} and rec["trades"]
    row = res["overall"][0]
    for k in ("label", "mean", "se", "sd", "p5", "losing_pct", "win_pct", "mean_rank", "edge", "inventory", "exch",
              "penalties", "fees", "units", "fills", "edge_per_unit", "toxic_units", "toxic_pnl", "stopped",
              "sessions", "score"):
        assert k in row, k
    assert math.isclose(row["score"], row["mean"] - 0.5 * row["sd"], abs_tol=1e-3)
    assert "silent" in res["head_to_head"]["q1"] and 0 <= res["head_to_head"]["q1"]["silent"] <= 1


def test_errors_are_validated():
    for bad in (dict(scenarios=[("nope", "clean")]), dict(scenarios=[("medium", "nope")])):
        try:
            run_arena([bot("silent")], bad["scenarios"], sessions=1, jobs=1, **SMALL)
        except ValueError:
            continue
        raise AssertionError("expected ValueError")
    try:
        run_arena([bot("silent", "x"), bot("quoter", "x")], [("none", "clean")], sessions=1, jobs=1, **SMALL)
    except ValueError:
        return
    raise AssertionError("duplicate labels must be rejected")


if __name__ == "__main__":
    t0 = time.perf_counter()
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok   ", name)
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL ", name, repr(exc))
    print(f"{'all passed' if not fails else str(fails) + ' failed'} in {time.perf_counter() - t0:.1f} s")
    sys.exit(1 if fails else 0)
