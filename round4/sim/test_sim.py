"""Round 4 simulator tests:  python round4/sim/test_sim.py [--demo]

--demo also plays two tiny bots through the organisers' own demo exchange (python r4/r4_demo.py, real time, ~70 s) and
compares PnL, trades, fees and penalties with the simulator on the same replay window, seed and rand = mean: they agree exactly.
"""
import json
import math
from pathlib import Path
import re
import statistics as st
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from r4.r4_exchange import PRODUCT_SPECS  # noqa: E402
from rfq.models import CustomerOrder  # noqa: E402
from round4.sim import points as P  # noqa: E402
from round4.sim import r4sim as S  # noqa: E402

TINY = ROOT / "round4" / "sim" / "tiny_bot.py"
STARTER = ROOT / "r4" / "r4_participant.py"


class Quiet:
    def quote(self, orders, market, portfolio):
        return {}

    def hedge(self, market, portfolio):
        return []


class Scripted:
    """One BUY RFQ of size 10 on `pid` per interval with an unbounded hidden limit."""
    def __init__(self, pid="P069", count=1):
        self.pid, self.count, self.cust_of = pid, count, {}

    def generate(self, interval_id, market, state, rng):
        out = [CustomerOrder(order_id=f"r{interval_id}-{i + 1}", customer_id="GY8M", product_id=self.pid, side="BUY",
                             quantity=10.0, expires_interval=interval_id, limit_offset=1e9) for i in range(self.count)]
        return state, out


class Cheap:
    """Sells every RFQ at a price any customer accepts, never hedges: position piles up."""
    def quote(self, orders, market, portfolio):
        return {o["order_id"]: round(market["prices"][o["product_id"]] * 0.9, 2) for o in orders}

    def hedge(self, market, portfolio):
        return []


def test_rules():
    rules = S.RULE_TEXT
    assert len(rules) == 170 and all(p in S.PIDS for p in rules)
    assert sum(1 for r in rules.values() if r[2]) == 30, "30 rules carry a rand() term"
    R = json.load(open(ROOT / "round4" / "analysis" / "resolved_rules.json"))
    for p, (legs, c, v) in R.items():
        mine = S.RESOLVED[p]
        assert abs(mine[1] - c) < 1e-6 and abs(mine[2] - v) < 1e-6 * max(1, v), p
        for k in set(legs) | set(mine[0]):
            assert abs(mine[0].get(k, 0.0) - legs.get(k, 0.0)) < 1e-9, (p, k)
    # parser spot checks against the rule text
    assert S.parse_rule("P031 - P034 + 2538.77") == ({"P031": 1.0, "P034": -1.0}, 2538.77, [])
    t, c, r = S.parse_rule("0.5*P029 + 2*P013 - 0.25*P031 + 47.09 + rand(0, 60)")
    assert t == {"P029": 0.5, "P013": 2.0, "P031": -0.25} and c == 47.09 and r == [(0, 60)]
    # chained settlement: P034 = 2*P031 shares P031's draw; P050 = P031 - P034 + 2538.77 = 2538.77 - P031
    base = {p: 100.0 + i for i, p in enumerate(S.PIDS[:30])}
    draws = {p: [s for s in (3.0,) for _ in rules[p][2]] for p in rules if rules[p][2]}
    v = S.settle(base, draws)
    p31 = 2 * base["P025"] + 1.5 * base["P017"] + 0.25 * base["P026"] + 3.0
    assert abs(v["P031"] - p31) < 1e-9 and abs(v["P034"] - 2 * p31) < 1e-9
    assert abs(v["P050"] - (p31 - 2 * p31 + 2538.77)) < 1e-9 and abs(v["P069"] - 3 * v["P050"]) < 1e-9
    # mean mode == formula on the legs with the resolved constant
    vm = S.settle(base, S.draw_rands(None, "mean"))
    for p in ("P031", "P050", "P132", "P200"):
        assert abs(vm[p] - S.formula_fair(base, p)) < 1e-6, p
    print("ok rules (170 rules resolved, chained rand shared, parser)")


def test_rand_draws():
    import random
    xs = [S.draw_rands(random.Random(i))["P132"][0] for i in range(4000)]
    assert -776 <= min(xs) and max(xs) <= 777 and abs(st.mean(xs)) < 25 and abs(st.pstdev(xs) - 1553 / math.sqrt(12)) < 20
    a, b = S.SynthPrices(3), S.SynthPrices(3)
    assert a.rands == b.rands and a.rands != S.SynthPrices(4).rands
    # the exchange price tracks the formula with rand at its MEAN: gap = AR(1) only, starts at 0, independent of the draw
    row0 = a._row(0)
    assert all(abs(row0[p] - S.formula_fair(row0, p)) < 1e-3 for p in S.PIDS[30:])
    gaps = []
    for seed in range(1, 41):
        pm = S.SynthPrices(seed)
        pm._row(100)
        gaps.append([pm.rows[100][p] - S.formula_fair(pm.rows[100], p) for p in ("P132", "P050", "P031")])
        draw = pm.settle(100)
    g = np.array(gaps)
    assert abs(g.mean(0)).max() < 6 and g.std(0)[2] < 1.0
    # settlement differs from the formula on exchange prices by the rand part (P132: sd 450)
    dev = []
    for seed in range(1, 200):
        pm = S.SynthPrices(seed)
        row = pm._row(100)
        dev.append(pm.settle(100)["P132"] - S.formula_fair({k: pm.rows[100][k] for k in S.PIDS[:30]}, "P132"))
    assert 380 < np.std(dev) < 520 and abs(np.mean(dev)) < 90, (np.std(dev), np.mean(dev))
    print(f"ok rand draws (P132 settle-vs-formula sd {np.std(dev):.0f}, exchange price carries no rand)")


def test_prices():
    p = S.params()
    n = 400
    sds, vr, gaps = [], [], []
    for seed in range(1, 21):
        pm = S.SynthPrices(seed, intervals=30)
        lr = np.diff(np.log(pm.base[:n]), axis=0)
        sds.append(lr.std(0) / np.array(p["sig"]))
        c = np.log(pm.base[:n, 0])
        vr.append((c[50:] - c[:-50]).var() / (50 * np.diff(c).var()))
        gaps.append(pm.gap.std(0))
    assert 0.9 < np.mean(sds) < 1.1, np.mean(sds)
    assert 0.6 < np.median(vr) < 1.6, "driftless"
    pm = S.SynthPrices(1)
    assert np.median(pm.gap.std(0)) > 0.1
    assert S.SynthPrices(5, 4)._row(20) == S.SynthPrices(5, 4)._row(20)
    # replay rows come from the data
    X = S.history()
    rp = S.ReplayPrices(1, 250, 10, split="train")
    assert rp.start == 250 and rp._row(7)["P005"] == X[257, 4]
    # holdout replay never leaves rows 2401-3000, whatever start is asked, and refuses sessions longer than the split
    ho = S.ReplayPrices(1, 0, 10)
    assert ho.start >= 2401 and ho.start + ho.n <= 3001
    assert S._window_start(7, 50) >= 2401
    try:
        S.ReplayPrices(1, 0, 70)
        raise AssertionError("expected ValueError")
    except ValueError:
        pass
    # all prices positive over many synth sessions
    for seed in range(30):
        pm = S.SynthPrices(seed)
        for i in (0, 50, 100):
            assert min(pm._row(i).values()) > 0
    print(f"ok prices (tick sd / fitted {np.mean(sds):.2f}, VR50 {np.median(vr):.2f}, replay window aligned)")


class _FakePath:
    def __init__(self):
        self.calls = []

    def add_impulse(self, tick, pid, total, ramp):
        self.calls.append((tick, pid, total, ramp))

    def fair_sd(self, pid):
        return 2.0


def test_customers():
    path = _FakePath()
    c = S.SynthCustomers(path, seed=3, impact=0.1, ramp=20)
    allo = []
    for iv in range(1, 41):
        _, o = c.generate(iv, {}, None, None)
        assert len(o) == 50 and len({x.order_id for x in o}) == 50
        allo += o
    assert {x.quantity for x in allo} == {2.0, 4.0, 10.0} and len({x.customer_id for x in allo}) == 12
    assert 0.47 < sum(x.side == "BUY" for x in allo) / len(allo) < 0.53
    assert all(0.05 <= x.limit_offset <= 0.25 for x in allo)
    assert len({x.product_id for x in allo}) > 190
    # impulses: only smart / dumb, signed by side, magnitude impact x fair sd, start at the 2nd tick of the interval
    n_typed = sum(1 for x in allo if S.CUSTOMER_TYPES[x.customer_id] != "normal")
    assert len(path.calls) == n_typed and 0.4 < n_typed / len(allo) < 0.6
    k = 0
    for x in allo:
        kind = S.CUSTOMER_TYPES[x.customer_id]
        if kind == "normal":
            continue
        tick, pid, total, ramp = path.calls[k]
        k += 1
        assert pid == x.product_id and ramp == 20 and tick % 10 == 1
        want = 0.1 * 2.0 * (1 if x.side == "BUY" else -1) * (1 if kind == "smart" else -1)
        assert abs(total - want) < 1e-12
    # same seed => same RFQs whatever the situation (paired)
    a = S.SynthCustomers(_FakePath(), seed=9, impact=0.0).generate(1, {}, None, None)[1]
    b = S.SynthCustomers(_FakePath(), seed=9, impact=0.3).generate(1, {}, None, None)[1]
    assert a == b
    # vol mode scales the hidden limit by the product's per-interval vol
    v = S.SynthCustomers(_FakePath(), seed=9, impact=0.0, limit_mode="vol").generate(1, {}, None, None)[1]
    for x, y in zip(a, v):
        assert abs(y.limit_offset - x.limit_offset * S.scale_table("vol")[x.product_id]) < 1e-12
    # real effect on the price path: a lone smart BUY ramps the fair value up by impact x sd over the ramp
    pm = S.SynthPrices(2, 5)
    pm._row(10)
    f0 = pm.share  # noqa: F841
    base_before = [pm._row(i)["P005"] for i in range(11, 60)]
    pm2 = S.SynthPrices(2, 5)
    pm2._row(10)
    pm2.add_impulse(11, "P005", 1.5, 30)
    after = [pm2._row(i)["P005"] for i in range(11, 60)]
    d = np.array(after) - np.array(base_before)
    assert abs(d[-1] - 1.5) < 1e-3 and abs(d[14] - 1.5 * 15 / 30) < 1e-3 and d[0] > 0
    # a formula product moves by its total too (legs share the shift), other products do not
    pm3 = S.SynthPrices(2, 5)
    pm3._row(10)
    pm3.add_impulse(11, "P031", 2.0, 10)
    r_a, r_b = S.SynthPrices(2, 5), None
    for i in range(11, 40):
        pm3._row(i); r_a._row(i)
    dd = pm3.rows[39]["P031"] - r_a.rows[39]["P031"]
    assert abs(dd - 2.0) < 1e-3, dd
    print("ok customers (50/interval, 12 ids, sizes, typed impulses, paired draws)")


def test_replay_customers():
    sess = S.run_session([("q", Quiet, {})], seed=4, source="replay", split="train", start_row=120, intervals=3, detail=False)
    assert sess["dealers"]["q"]["pnl"] == 0
    c = S.HistoryCustomers(120)
    _, o = c.generate(1, {"prices": {p: 1.0 for p in S.PIDS}}, None, __import__("random").Random(1))
    rows = [r for r in csv_rows() if r["interval_id"] == "13"]
    assert [x.product_id for x in o] == [r["product_id"] for r in rows] and len(o) == 50
    print("ok replay customers (window aligned to the history interval)")


def csv_rows():
    import csv
    with open(S.RFQS, newline="") as fh:
        return list(csv.DictReader(fh))


def test_no_quote_scores_zero():
    for src in ("synth", "replay"):
        r = S.run_session([("q", Quiet, {})] + P.population("competitive"), seed=2, source=src)
        d = r["dealers"]["q"]
        assert d["pnl"] == 0 and d["cust_trades"] == 0 and d["cust_notional"] == 0 and d["fees"] == 0 and d["penalties"] == 0
    res = P.evaluate([("q", Quiet, {})], ("competitive",), ("synth",), ("abs",), "default", rounds=1, sessions=4, jobs=1)
    row = next(iter(res.values()))["q"][0]
    assert row["total"] == 0 and not row["eligible"] and row["rk_pnl"] is None
    print("ok a no-quote bot scores 0 points (PnL 0, ineligible)")


def test_limits_penalties_fees():
    # --- the engine's products carry the organisers' specs
    eng_prod = S.make_products(S.SynthPrices(1)._row(0))
    for p in eng_prod:
        spec = PRODUCT_SPECS[p.product_id]
        for k, v in spec.items():
            assert getattr(p, k) == v, (p.product_id, k)
    spec = PRODUCT_SPECS["P069"]
    assert (spec["max_long"], spec["interval_max_long"], spec["breach_penalty_per_unit"], spec["fee_per_unit"]) == (5, 10, 66.37, 0.05)
    # --- customer fills may go beyond both limits; penalties at each interval boundary (before matching) and at settlement
    r = S.run_session([("c", Cheap, {})], seed=1, source="synth", intervals=4, customers=Scripted(), rand="mean")
    d = r["dealers"]["c"]
    assert d["cust_trades"] == 4 and d["final_pos"]["P069"] == -40.0
    # positions at the interval checkpoints: 0, -10, -20, -30 -> excess over 10: 0, 0, 10, 20; settlement: 40 - 5 = 35
    want = (10 + 20 + 35) * 66.37
    assert abs(d["penalties"] - want) < 1e-6, (d["penalties"], want)
    assert abs(d["pen_interval"] - 30 * 66.37) < 1e-6 and abs(d["pen_end"] - 35 * 66.37) < 1e-6

    class Sell10:        # exchange trades: allowed up to the interval limit, rejected when they would go further beyond it
        def __init__(self):
            self.n = 0
        def quote(self, orders, market, portfolio):
            return {}
        def hedge(self, market, portfolio):
            self.n += 1
            return [("P069", "SELL", 10.0)] if self.n <= 3 else []
    r = S.run_session([("s", Sell10, {})], seed=1, intervals=2, customers=Scripted(count=0), rand="mean")
    d = r["dealers"]["s"]
    assert d["final_pos"]["P069"] == -10.0 and d["rejects"].get("POSITION_LIMIT") == 2, (d["final_pos"]["P069"], d["rejects"])
    assert abs(d["fees"] - 0.05 * 10) < 1e-9 and d["exch_trades"] == 1

    class Buy3:          # exchange fee = fee_per_unit x quantity; flat again => pnl = -fee - (round trip at one price)
        def __init__(self):
            self.n = 0
        def quote(self, orders, market, portfolio):
            return {}
        def hedge(self, market, portfolio):
            self.n += 1
            return [("P069", "BUY", 3.0)] if self.n == 1 else [("P069", "SELL", 3.0)] if self.n == 2 else []
    r = S.run_session([("b", Buy3, {})], seed=1, intervals=2, customers=Scripted(count=0), rand="mean")
    d = r["dealers"]["b"]
    assert abs(d["fees"] - 0.05 * 6) < 1e-9 and d["final_pos"]["P069"] == 0
    print("ok limits / penalties / fees (organiser specs, 2 tiers, customer fills past limits, rejections)")


def test_starter_runs():
    r = S.run_session([("starter", STARTER, {}), ("tiny", TINY, {"flatten": True})] + P.population("competitive", n=21), seed=3)
    for lab in ("starter", "tiny"):
        d = r["dealers"][lab]
        assert d["stopped"] is None and not d["rejects"].get("INVALID"), (lab, d["stopped"], d["rejects"])
    r2 = S.run_session([("starter", STARTER, {"settlement_weight": 1.0}), ("tiny", TINY, {})], seed=3, source="replay")
    assert r2["dealers"]["starter"]["stopped"] is None
    print("ok organiser starter + tiny bot run through the simulator")


def test_exceptions_and_handles():
    class Boom:
        def quote(self, orders, market, portfolio):
            raise ValueError("x")

    class Trader:        # uses the organisers' Exchange handle in on_market
        def __init__(self):
            self.done = False
        def on_market(self, market, portfolio, exchange):
            if not self.done:
                exchange.buy("P001", 2)
                self.done = True
        def quote(self, orders, market, portfolio):
            return {}
    r = S.run_session([("boom", Boom, {}), ("t", Trader, {})], seed=1, intervals=2)
    assert r["dealers"]["boom"]["stopped"].startswith("quote() raised")
    assert r["dealers"]["t"]["exch_trades"] == 1
    print("ok a raising bot is withdrawn; on_market Exchange handle works")


def test_scoring():
    # 23 teams: one with the best values on all three, the rest below; r = 0 for 1st
    tab = {f"t{i}": (100.0 - i, 1000.0 - i, 100 - i) for i in range(23)}
    sc = P.score_round(tab, n=23)
    assert abs(sc["t0"]["total"] - 2000.0) < 1e-9 and abs(sc["t1"]["pnl"] - 1000 * (22 / 23) ** 2) < 1e-9
    assert abs(sc["t9"]["vol"] - 500 * (14 / 23) ** 2) < 1e-9
    # ineligible: zero / negative PnL gets nothing; no customer trade => no volume / orders points but PnL points
    tab = {"a": (10.0, 500.0, 10), "b": (0.0, 900.0, 50), "c": (-5.0, 9e9, 99), "d": (5.0, 0.0, 0), "e": (7.0, 100.0, 5)}
    sc = P.score_round(tab, n=23)
    assert sc["b"]["total"] == 0 and sc["c"]["total"] == 0
    assert sc["d"]["vol"] == 0 and sc["d"]["ord"] == 0 and sc["d"]["pnl"] > 0
    assert sc["a"]["rk_pnl"] == 1 and sc["e"]["rk_pnl"] == 2 and sc["d"]["rk_pnl"] == 3 and sc["a"]["rk_vol"] == 1 and sc["e"]["rk_vol"] == 2
    # ties share the points of the ranks they occupy
    sc = P.score_round({"a": (5.0, 1.0, 1), "b": (5.0, 1.0, 1), "c": (1.0, 1.0, 1)}, n=23)
    assert abs(sc["a"]["pnl"] - 1000 * ((1 + (22 / 23) ** 2) / 2)) < 1e-9 and sc["a"]["pnl"] == sc["b"]["pnl"]
    print("ok scoring (r = 0 for 1st, eligibility cliff, ties)")


def test_session_speed():
    import time
    riv = P.population("competitive")
    t0 = time.time()
    S.run_session([("tiny", TINY, {"flatten": True})] + riv, seed=8)
    dt = time.time() - t0
    assert dt < 3.0, dt
    print(f"ok one 10-interval session with 22 rivals + tiny bot: {dt:.2f} s")


def test_organiser_preflight():
    rules = (ROOT / "r4" / "r4_settlement_rules.csv").read_text()
    mean_rules = demo_rules(rules)
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "rules_mean.csv"
        path.write_text(mean_rules)
        out = subprocess.run([sys.executable, str(ROOT / "r4" / "r4_demo.py"), "--bot", str(TINY), "--check-only",
                              "--rules", str(path)], capture_output=True, text=True, cwd=ROOT, timeout=300)
    assert "pre-flight passed" in out.stdout, out.stdout[-800:] + out.stderr[-800:]
    print("ok organisers' pre-flight (r4_demo.py --check-only) passes for tiny_bot.py")


def demo_rules(text):
    """The local rfq/ parser does not know rand(); replace each +-rand(lo, hi) by its mean as a signed constant."""
    def rep(m):
        mid = (float(m.group(2)) + float(m.group(3))) / 2 * (-1 if m.group(1) == "-" else 1)
        return ("- " if mid < 0 else "+ ") + repr(abs(mid))
    return re.sub(r"([+-])\s*rand\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)", rep, text)


def test_vs_organiser_demo():
    mean_rules = demo_rules((ROOT / "r4" / "r4_settlement_rules.csv").read_text())
    for params in ({"edge": 0.05}, {"edge": 0.05, "flatten": True}):
        with tempfile.TemporaryDirectory() as td:
            rules = Path(td) / "rules_mean.csv"
            rules.write_text(mean_rules)
            out = subprocess.run([sys.executable, str(ROOT / "r4" / "r4_demo.py"), "--bot", str(TINY), "--params", json.dumps(params),
                                  "--opponents", "0", "--intervals", "6", "--seed", "42", "--start-row", "0", "--rules", str(rules),
                                  "--output", str(Path(td) / "out")], capture_output=True, text=True, cwd=ROOT, timeout=600)
        m = re.search(r"FINAL PnL=(-?[\d.]+) customer_trades=(\d+)", out.stdout)
        assert m, out.stdout[-1500:] + out.stderr[-500:]
        demo_pnl, demo_trades = float(m.group(1)), int(m.group(2))
        r = S.run_session([("t", TINY, params)], seed=42, source="replay", split="train", start_row=0, intervals=6, rand="mean")
        d = r["dealers"]["t"]
        assert d["cust_trades"] == demo_trades and abs(d["pnl"] - demo_pnl) < 1e-3, (params, d["pnl"], demo_pnl)
        print(f"ok organiser demo vs simulator {params}: PnL {demo_pnl:.4f} = {d['pnl']:.4f}, {demo_trades} customer trades")


def main():
    tests = [test_rules, test_rand_draws, test_prices, test_customers, test_replay_customers, test_no_quote_scores_zero,
             test_limits_penalties_fees, test_starter_runs, test_exceptions_and_handles, test_scoring, test_session_speed,
             test_organiser_preflight]
    if "--demo" in sys.argv:
        tests.append(test_vs_organiser_demo)
    for t in tests:
        t()
    print("all tests passed")


if __name__ == "__main__":
    main()
