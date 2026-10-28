"""Round 3 simulator tests: python round3/sim/test_sim.py"""
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from round3.sim import r3sim as S  # noqa: E402

STARTER = ROOT / "r3" / "r3_participant.py"


class Quiet:
    def quote(self, orders, market, portfolio):
        return {}

    def hedge(self, market, portfolio):
        return []


class BuyC:
    """Sells C to every buyer and never hedges: piles up a short C position, must hit limits."""
    def quote(self, orders, market, portfolio):
        out = {}
        for o in orders:
            if o["product_id"] == "C" and o["side"] == "BUY":
                out[o["order_id"]] = 1.0       # sell C absurdly cheap: only ever short
        return out

    def hedge(self, market, portfolio):
        return []


def test_prices():
    vr = []
    for seed in range(1, 201):
        rows = S.synthetic_rows(seed, n=3001)     # as long as the data: VR is biased down on short paths
        x = np.log([r["A"] for r in rows]); v1 = np.diff(x).var()
        vr.append((x[100:] - x[:-100]).var() / (100 * v1))
    m = float(np.mean(vr))
    assert 2.5 < m < 3.5, f"VR(100) {m:.2f}, data 2.96"
    rows = S.synthetic_rows(3, n=500)
    gap = np.array([r["C"] - r["A"] - r["B"] for r in rows])
    assert 0.06 < gap.std() < 0.14, gap.std()
    assert S.synthetic_rows(5, n=50) == S.synthetic_rows(5, n=50)
    print(f"ok prices (VR100 {m:.2f}, gap sd {gap.std():.3f})")


def test_informed_hit_rate():
    hit = {True: [0, 0], False: [0, 0]}
    for seed in range(1, 40):
        pm = S.price_model("synth", seed)
        c = S.RosterCustomers(pm.rows, seed=seed)
        for iv in range(1, 11):
            _, orders = c.generate(iv, {}, None, None)
            i0 = 10 * iv - 1; i1 = min(i0 + 100, S.SETTLE_ROW)
            f0, f1 = S.formula_fair(pm.rows[i0]), S.formula_fair(pm.rows[i1])
            for o in orders:
                inf = o.customer_id in c.informed_ids
                ok = (f1[o.product_id] > f0[o.product_id]) == (o.side == "BUY")
                hit[inf][0] += ok; hit[inf][1] += 1
    hi, hr = hit[True][0] / hit[True][1], hit[False][0] / hit[False][1]
    assert abs(hi - 0.58) < 0.03 and abs(hr - 0.5) < 0.03, (hi, hr)
    share = hit[True][1] / (hit[True][1] + hit[False][1])
    assert 0.2 < share < 0.3, share        # 3 of 12 customers
    print(f"ok informed hit rate {hi:.3f}, others {hr:.3f}, informed share of RFQs {share:.2f}")


def test_paired_rfqs():
    a = S.run_session([("q", Quiet, {})], seed=4, field="none")
    b = S.run_session([("q", Quiet, {})], seed=4, field="none", customers="clean")
    assert a["meta"]["settle"] == b["meta"]["settle"]
    print("ok same seed -> same prices across customer scenarios")


def test_quiet_zero_and_settlement():
    r = S.run_session([("q", Quiet, {})], seed=2, field="none")
    d = r["dealers"]["q"]
    assert d["pnl"] == 0 and d["cust_trades"] == 0, d
    s = r["meta"]["settle"]
    assert abs(s["C"] - (s["A"] + s["B"])) < 1e-9, s            # C settles at A + B
    print("ok quiet bot scores 0; C settles at A + B")


def test_starter_and_field():
    r = S.run_session([("starter", STARTER, {})], seed=7, field="mixed")
    d = r["dealers"]["starter"]
    assert d["stopped"] is None and d["rejects"] == {}, d
    assert sum(b["trades"] for b in d["by_product"].values()) == d["cust_trades"]
    print(f"ok starter vs mixed field: pnl {d['pnl']:+.2f}, {d['cust_trades']} fills, {d['cust_units']:.0f} units")


def test_limits():
    r = S.run_session([("b", BuyC, {})], seed=3, field="none")
    d = r["dealers"]["b"]
    assert d["max_abs_pos"]["C"] > 50 and d["final_pos"]["C"] < -25, d["max_abs_pos"]          # customer fills may pass the interval limit
    assert d["penalties"] > 0 and d["pen_end"] > 0, (d["penalties"], d["pen_end"])
    print(f"ok limits: max |C| {d['max_abs_pos']['C']:.0f}, penalties {d['penalties']:.1f} (end {d['pen_end']:.1f})")


def test_replay():
    r = S.run_session([("starter", STARTER, {})], seed=1, source="replay", start_row=600, field="none")
    d = r["dealers"]["starter"]
    assert d["stopped"] is None
    print(f"ok replay window: pnl {d['pnl']:+.2f}, {d['cust_trades']} fills")


def test_informed_flow_costs_a_tight_quoter():
    """A tight fair-value quoter that fills everything should lose on informed customers and earn on the rest."""
    class Tight:
        def quote(self, orders, market, portfolio):
            f = S.formula_fair(market["prices"])
            return {o["order_id"]: round(f[o["product_id"]] + (0.02 if o["side"] == "BUY" else -0.02), 2) for o in orders}

        def hedge(self, market, portfolio):
            return []
    inf = oth = 0.0
    for seed in range(1, 31):
        r = S.run_session([("t", Tight, {})], seed=seed, field="none", customers="strong")
        d = r["dealers"]["t"]
        inf += d["informed_pnl"]
        oth += sum(c["held"] for k, c in d["by_customer"].items() if k not in S.FITTED_INFORMED)
    assert inf < 0 < oth + 1e9 and inf < oth, (inf, oth)
    print(f"ok adverse selection: held-to-settlement PnL on informed {inf / 30:+.1f}/session, on the rest {oth / 30:+.1f}")


def test_gap_arb_is_profitable_and_flat():
    """The C vs A + B arb locks in the gap: positive PnL on average, no penalties, no net exposure to the factors."""
    tot = pen = 0.0
    for seed in range(1, 41):
        r = S.run_session([("arb", S.RivalDealer, dict(arb_thr=0.08, arb_size=20, lo=9, hi=9))], seed=seed, field="none")
        d = r["dealers"]["arb"]
        tot += d["pnl"]; pen += d["penalties"]
        fp = d["final_pos"]
        assert abs(fp.get("C", 0) + fp.get("A", 0)) < 1e-9 and abs(fp.get("C", 0) + fp.get("B", 0)) < 1e-9, fp
    assert tot / 40 > 1 and pen == 0, (tot / 40, pen)
    print(f"ok gap arb: {tot / 40:+.1f}/session, legs balanced, no penalties")


def test_impact_mode():
    """Impact mode: no impulses = the plain path; informed RFQs push the price their way afterwards (not before); the
    customers can never change a row that is already fixed; same seed = same RFQs whatever the bots."""
    base = S.synthetic_rows(7)
    lp = S.LazyPath(7)
    assert all(abs(lp[i]["A"] - base[i]["A"]) < 1e-12 and abs(lp[i]["C"] - base[i]["C"]) < 1e-12 for i in range(len(base)))
    try:
        lp.add_impulse(5, "A", 0.01)
        raise AssertionError("impulse on a fixed row was accepted")
    except ValueError:
        pass
    lead = lag = n = 0.0
    for seed in range(1, 61):
        rows = S.LazyPath(seed, drift_share=S.IMPACT_DRIFT_SHARE)
        rows[0]
        cust = S.RosterCustomers(rows, seed=seed, mode="impact")
        gen = []
        for iv in range(1, S.INTERVALS + 1):
            rows[S.TICKS * (iv - 1)]                     # the engine has computed this row when the RFQs appear
            gen.append((iv, cust.generate(iv, None, None, None)[1]))
        for iv, orders in gen:
            r0 = S.TICKS * (iv - 1)
            past = {k: rows[r0][k] - rows[max(0, r0 - 20)][k] for k in "AB"}
            fut = {k: rows[min(r0 + 30, S.SETTLE_ROW)][k] - rows[r0][k] for k in "AB"}
            for o in orders:
                if o.customer_id in cust.informed_ids:
                    s = 1 if o.side == "BUY" else -1
                    for k, w in zip("AB", S.FACTORS[o.product_id]):
                        if w:
                            lead += s * fut[k]; lag += s * past[k]; n += 1
    assert lead / n > 0.05 and abs(lag / n) < lead / n / 2, (lead / n, lag / n)
    a = S.run_session([("q", Quiet, {})], seed=3, customers="impact", field="mixed")
    b = S.run_session([("q", Quiet, {}), ("s", STARTER, {})], seed=3, customers="impact", field="mixed")
    assert a["meta"]["settle"] == b["meta"]["settle"]
    print(f"ok impact mode: informed side x next-30-tick move {lead / n:+.3f}, x past move {lag / n:+.3f}; paths paired")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("all passed")
