"""Checks for the Round 2 simulator. Run: python round2/sim/test_sim.py (no pytest needed)."""
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from round2.sim.r2sim import (FACTORS, PENALTY_PER_UNIT, formula_fair, price_model,  # noqa: E402
                              run_session)
from rfq.sdk import round_quote  # noqa: E402

STARTER = str(Path(__file__).resolve().parents[1] / "kit" / "r2_participant.py")


# ---------------------------------------------------------------------------------------------
# test bots
# ---------------------------------------------------------------------------------------------
class Silent:
    def quote(self, orders, market, portfolio):
        return {}

    def hedge(self, market, portfolio):
        return []


class Recorder(Silent):
    """Records every RFQ it is shown (order id, product, side, qty, customer id)."""
    log = None

    def __init__(self):
        self.seen = {}
        Recorder.log = self.seen

    def quote(self, orders, market, portfolio):
        for o in orders:
            self.seen.setdefault(o["order_id"], (o["product_id"], o["side"], o["quantity"], o["customer_id"]))
        return {}


class AtMid:
    """Quotes every RFQ (optionally only some products/sides/intervals) at the exchange price."""
    products, customer_side, until_interval = "ABCDE", ("BUY", "SELL"), 10 ** 9

    def quote(self, orders, market, portfolio):
        out = {}
        for o in orders:
            ok = (o["product_id"] in self.products and o["side"] in self.customer_side
                  and market["interval_id"] <= self.until_interval)
            px = market["prices"][o["product_id"]]
            out[o["order_id"]] = round_quote(px, 0.01, o["side"]) if ok else None
        return out

    def hedge(self, market, portfolio):
        return []


class BuyEOnce(AtMid):
    """Wins customer SELLs of E (we buy) in interval 1 only, then sits on the position."""
    products, customer_side, until_interval = "E", ("SELL",), 1


class ExchangeBuyer(Silent):
    def __init__(self):
        self.done = False

    def hedge(self, market, portfolio):
        if self.done:
            return []
        self.done = True
        return [("A", "BUY", 101), ("B", "BUY", 100)]   # A past its interval limit 100; B exactly at it


class RaiseSecondQuote(AtMid):
    def __init__(self):
        self.calls = 0

    def quote(self, orders, market, portfolio):
        self.calls += 1
        if self.calls >= 2:
            raise RuntimeError("boom")
        return super().quote(orders, market, portfolio)


class SlowHedge(Silent):
    def hedge(self, market, portfolio):
        time.sleep(0.06)
        return []


class OrderRecorder(AtMid):
    def __init__(self):
        self.events = []

    def quote(self, orders, market, portfolio):
        if orders:
            self.events.append(("quote", int(orders[0]["order_id"][1:].split("-")[0])))
        return super().quote(orders, market, portfolio)

    def on_fill(self, fill, portfolio, exchange):
        self.events.append(("fill", fill["interval_id"]))


# ---------------------------------------------------------------------------------------------
def close(a, b, tol=1e-6):
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def test_silent_scores_zero():
    for field in ("none", "mixed"):
        d = run_session([("s", Silent, {})], seed=3, field=field)["dealers"]["s"]
        assert d["pnl"] == 0 and d["fees"] == 0 and d["penalties"] == 0 and d["cust_trades"] == 0, d


def test_exchange_rejected_past_interval_limit():
    d = run_session([("x", ExchangeBuyer, {})], seed=1, field="none")["dealers"]["x"]
    assert d["rejects"].get("POSITION_LIMIT") == 1, d["rejects"]
    assert d["final_pos"]["A"] == 0 and d["final_pos"]["B"] == 100, d["final_pos"]
    # B 100 is inside the interval limit (100) but 50 past the end limit (50): settlement only
    assert d["pen_interval"] == 0, d["pen_interval"]
    assert close(d["pen_end"], 50 * PENALTY_PER_UNIT["B"]), d["pen_end"]


def test_customer_fill_past_interval_limit_charged():
    over = {"E": {"interval_max_long": 4, "interval_max_short": 4, "max_long": 2, "max_short": 2}}
    r = run_session([("e", BuyEOnce, {})], seed=5, field="none", product_overrides=over)
    d = r["dealers"]["e"]
    pos = d["final_pos"]["E"]
    assert pos > 4, f"test needs a fill past the interval limit, got {pos}"
    # filled at match 1, then held through the checkpoints of boundaries 2..20 (19 interval checkpoints)
    assert close(d["pen_interval"], 19 * (pos - 4) * PENALTY_PER_UNIT["E"]), (d["pen_interval"], pos)
    assert close(d["pen_end"], (pos - 2) * PENALTY_PER_UNIT["E"]), (d["pen_end"], pos)
    assert close(d["penalties"], d["pen_interval"] + d["pen_end"])


def test_within_interval_beyond_end_only_settlement():
    over = {"E": {"interval_max_long": 1000, "interval_max_short": 1000, "max_long": 2, "max_short": 2}}
    d = run_session([("e", BuyEOnce, {})], seed=5, field="none", product_overrides=over)["dealers"]["e"]
    pos = d["final_pos"]["E"]
    assert pos > 2
    assert d["pen_interval"] == 0
    assert close(d["pen_end"], (pos - 2) * PENALTY_PER_UNIT["E"])


def test_settlement_and_pnl_identity():
    for source, field in (("synth", "mixed"), ("replay", "r1")):
        r = run_session([("mid", AtMid, {}), ("starter", STARTER, {})], seed=7, source=source,
                        start_row=300, field=field)
        s = r["meta"]["settle"]
        assert close(s["C"], 2 * s["A"], 1e-12) and close(s["D"], 2 * s["B"], 1e-12)
        assert close(s["E"], 2 * s["A"] + 2 * s["B"], 1e-12), s
        for label, d in r["dealers"].items():
            ident = d["edge_fair"] + d["inventory"] + d["exch_pnl"] - d["penalties"]
            assert close(ident, d["pnl"]), (label, ident, d["pnl"])
        if field == "mixed":
            assert r["dealers"]["mid"]["cust_trades"] > 0


def test_determinism_across_bot_sets():
    run_session([("r", Recorder, {})], seed=11, field="none")
    log1 = dict(Recorder.log)
    m1 = run_session([("r", Recorder, {})], seed=11, field="none")["meta"]
    r2 = run_session([("r", Recorder, {}), ("mid", AtMid, {}), ("starter", STARTER, {})], seed=11, field="mixed")
    log2 = dict(Recorder.log)
    assert log1 == log2 and len(log1) == 50 * 20, (len(log1), len(log2))
    assert m1["settle"] == r2["meta"]["settle"]


def test_toxic_customers():
    seed, h = 13, 10
    rows = price_model("synth", seed).rows
    run_session([("r", Recorder, {})], seed=seed, field="none",
                toxic={"toxic_frac": 1.0, "accuracy": 1.0, "horizon": h})
    for oid, (prod, side, qty, cid) in Recorder.log.items():
        iv = int(oid[1:].split("-")[0])
        i0 = min(10 * iv - 1, len(rows) - 1)
        i1 = min(i0 + h, len(rows) - 1)
        up = formula_fair(rows[i1])[prod] > formula_fair(rows[i0])[prod]
        assert side == ("BUY" if up else "SELL"), (oid, prod, side)
    run_session([("r", Recorder, {})], seed=seed, field="none")
    clean = dict(Recorder.log)
    for mode in ("fixed", "pool", "anon"):
        run_session([("r", Recorder, {})], seed=seed, field="none",
                    toxic={"toxic_frac": 0.0, "id_mode": mode, "n_customers": 200})
        tox = Recorder.log
        same = {k: v[:3] for k, v in tox.items()} == {k: v[:3] for k, v in clean.items()}
        assert same, f"toxic_frac=0 ({mode}) changed the RFQ stream"
        if mode == "fixed":
            assert tox == clean
    # any toxic situation keeps the base stream for products and sizes (paired comparisons)
    run_session([("r", Recorder, {})], seed=seed, field="none",
                toxic={"toxic_frac": 0.3, "accuracy": 0.8, "id_mode": "pool", "n_customers": 200})
    assert {k: (v[0], v[2]) for k, v in Recorder.log.items()} == {k: (v[0], v[2]) for k, v in clean.items()}


def test_raising_bot_stopped_and_withdrawn():
    d = run_session([("x", RaiseSecondQuote, {})], seed=2, field="none")["dealers"]["x"]
    assert d["stopped"] and "raised" in d["stopped"], d["stopped"]
    assert d["cust_trades"] == 0, "quotes of a stopped bot must be withdrawn"


def test_slow_bot_stopped():
    d = run_session([("x", SlowHedge, {})], seed=2, field="none", time_limit=0.05,
                    intervals=2)["dealers"]["x"]
    assert d["stopped"] and "took" in d["stopped"], d["stopped"]


def test_call_order():
    bot = OrderRecorder()
    run_session([("o", lambda: bot, {})], seed=4, field="none", intervals=4)
    ev = bot.events
    for k in (1, 2, 3):
        first_quote_next = next(i for i, e in enumerate(ev) if e == ("quote", k + 1))
        fills = [i for i, e in enumerate(ev) if e == ("fill", k)]
        assert fills, f"no fills from match {k}"
        assert first_quote_next < min(fills), (k, first_quote_next, fills[:3])


def test_factors():
    assert FACTORS["E"] == (2.0, 2.0) and FACTORS["C"] == (2.0, 0.0)


if __name__ == "__main__":
    t0 = time.perf_counter()
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"ok    {name}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL  {name}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed in {time.perf_counter() - t0:.1f} s")
    sys.exit(1 if failed else 0)
