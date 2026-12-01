"""Correctness check of kalp_r9_v1 (NOT a ranking tool): replays N history intervals through the callbacks with synthetic
customer results. Options off must give raj_r9_v3's outputs; every option must run with no internal error.
    python round9/analysis/check_kalp.py [--intervals 60]
"""
import argparse, csv, importlib.util, random, sys, time
from collections import defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from r9 import r9_exchange as X
from round8.backtest.gen_session import read_history

ids, H = read_history(ROOT / "r9/r9_data.csv")
RF = defaultdict(list)
for r in csv.DictReader(open(ROOT / "r9/r9_rfqs.csv")):
    RF[int(r["interval_id"])].append(dict(order_id=r["order_id"], customer_id=r["customer_id"], product_id=r["product_id"],
                                         side=r["side"], quantity=int(r["quantity"])))
MARKET = dict(products=X.PRODUCT_SPECS, groups=X.PRODUCT_GROUPS, round=X.ROUND_INFO)


def load(name):
    s = importlib.util.spec_from_file_location(name, ROOT / f"round9/strategies/{name}.py")
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


def play(name, params, n):
    b = load(name).Dealer(**params); rng = random.Random(3); log = []; ver = 0; T = []
    pos = dict.fromkeys(ids, 0)
    won = deep = quoted = 0
    for k in range(1, n + 1):
        o = RF[k]; live = {}
        for t in range(3):
            ver += 1
            m = {**MARKET, "interval_id": k, "price_version": ver, "prices": dict(zip(ids, H[10 * (k - 1) + 3 * t].tolist())),
                 "active_orders": o, "interval_seconds": 5.0}
            pf = {"positions": pos, "cash": 0.0, "pnl": 2000.0 * k, "breach_count": 0}
            if t == 0: log.append(("m", b.on_market(m, pf)))
            t0 = time.perf_counter(); q = b.quote(o, m, pf); T.append(time.perf_counter() - t0)
            live.update(q); log.append(("q", q)); log.append(("h", b.hedge(m, pf)))
        px = H[10 * k - 1]; ix = {p: i for i, p in enumerate(ids)}
        for r in o:
            f = px[ix[r["product_id"]]]; s = 1 if r["side"] == "BUY" else -1
            riv = f * (1 + s * rng.gauss(-60 if r["quantity"] == 2 else -30, 25) / 1e4)
            mine = live.get(r["order_id"])
            if mine is not None:
                quoted += 1; deep += s * (mine / f - 1) * 1e4 < -45
            w = mine is not None and s * (mine - riv) < 0
            won += w
            b.on_customer_result({"interval_id": k, **r, "status": "filled", "price": mine if w else riv, "traded": w,
                                  "winner": "me" if w else "x"})
    T.sort()
    return b, log, won, deep, quoted, 1e3 * T[len(T) // 2], 1e3 * T[int(.99 * len(T))]


a = argparse.ArgumentParser(); a.add_argument("--intervals", type=int, default=60); n = a.parse_args().intervals
base = play("raj_r9_v3", {}, n); ok = True
D = {"grid_lo": -200}; C = {"rival_key": "class"}
for tag, p in (("same", {}), ("deep", D), ("key", C), ("deepkey", {**D, **C}), ("all", {**D, **C, "edge_beta": True}),
               ("v2", {"grid_lo": -400, **C, "edge_beta": True, "skew_bps": 8, "q_alpha": 1.5, "order_val_max": 10, "flow_val_max": 40, "gap_k": 0.2,
                       "gap_margin_bps": 4, "l2_cut": 30, "book_margin_bps": 5, "book_gamma": 3, "gap_every": 0.01, "gap_skew": True, "gap_max_lots": 6})):
    r = play("kalp_r9_v1", p, n); b = r[0]
    print(f"{tag:8s} errors {b.failed}  identical-to-raj {r[1] == base[1]}  won {r[2]}  deeper than -45: {r[3]} of {r[4]}  "
          f"b_edge {b.b_edge:.2f}  keys {b._nR}  hedge trades {sum(len(x) for t, x in r[1] if t == 'h' and x)}  quote ms p50 {r[5]:.2f} p99 {r[6]:.2f}")
    ok &= b.failed == 0 and (tag != "same" or r[1] == base[1])
    if b.failed: print(b.last_error)
print(f"raj_v3   errors {base[0].failed}  won {base[2]}  deeper than -45: {base[3]} of {base[4]}  quote ms p50 {base[5]:.2f} p99 {base[6]:.2f}")
sys.exit(0 if ok else 1)
