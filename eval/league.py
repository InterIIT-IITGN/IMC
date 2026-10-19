"""League: several bots trade in the SAME sessions (one shared customer flow), seats rotated.

Scores each bot with the competition rules applied to the league: rankings by mean PnL (P), total
customer notional (P/2) and total customer orders (P/2), points ((N - r)/N)^2 with r = 0 for first,
and zero in every category for a bot whose mean PnL <= 0.
Usage: python eval/league.py --bots a.py,b.py,... --data demo/demo_data_holdout.csv --seeds 1-4
"""
import argparse, copy, json, os, statistics, sys, time
from dataclasses import asdict
from multiprocessing import Pool
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]
from eval.harness import load_class, load_rows, load_rules, parse_range, DEMO_SPECS, DEFAULT_SPEC   # noqa
from rfq.engine import Engine, Reject                      # noqa: E402
from rfq.models import HostConfig, Product, RandomCustomers, ReplayPrices   # noqa: E402
from rfq.sdk import Exchange, trades_action                # noqa: E402
from rfq.store import Store                                # noqa: E402


def session(job):
    bots_spec, data, rules_path, start, seed, rfqs, intervals, extra = job
    rows = load_rows(data)
    prices = ReplayPrices(rows, load_rules(rules_path), start)
    prods = [Product(p, v, **{**DEMO_SPECS.get(p, DEFAULT_SPEC)}) for p, v in rows[start].items()]
    config = HostConfig(products=prods, price_model=prices,
                        customer_model=RandomCustomers(orders_per_interval=rfqs, quantities=(2, 4, 10),
                                                       limit_offset=(0.03, 0.30)), seed=seed)
    store = Store(":memory:")
    engine = Engine(config, store)
    k = len(bots_spec)
    order = [bots_spec[(i + seed) % k] for i in range(k)]          # rotate seats with the seed
    bots, label = {}, {}
    for i, (name, path, prm) in enumerate(order):
        dn = f"dealer_{i + 1}"
        bots[dn] = load_class(path)(**prm)
        label[dn] = name
    for i, (path, prm) in enumerate(extra):                          # extra non-scored dealers
        dn = f"dealer_x{i}"
        prm = dict(prm)
        if path.endswith("examples/dealer.py"):
            prm.setdefault("seed", seed + 2 + i)
        bots[dn] = load_class(path)(**prm)
    for n in bots:
        engine.register(n)
    specs = {p.product_id: asdict(p) for p in config.products}
    errors = {n: 0 for n in bots}

    def market():
        return {**engine.market(), "products": copy.deepcopy(specs)}

    def call(n, m, *a):
        try:
            return getattr(bots[n], m)(*copy.deepcopy(a))
        except Exception:
            errors[n] += 1
            return None

    def quote_all(old=None):
        m = market()
        for n in bots:
            q = call(n, "quote", m["active_orders"], m, old[n] if old else engine.portfolio(n))
            for oid, px in (q or {}).items() if isinstance(q, dict) else []:
                try:
                    engine.set_quote(n, oid, None if px is None else float(px))
                except Reject:
                    pass

    def hedge_all():
        m = market()
        for n in bots:
            tr = call(n, "hedge", m, engine.portfolio(n))
            try:
                batches = trades_action(tr)
            except Exception:
                continue
            for b in batches:
                ex = []
                for i, t in enumerate(b["trades"]):
                    try:
                        ex.append(engine.trade(n, t, f"x:{engine.price_version}:{i}"))
                    except Reject:
                        pass
                if callable(getattr(bots[n], "on_fill", None)):
                    for fl in ex:
                        call(n, "on_fill", fl, engine.portfolio(n), None)

    def notify(old=None):
        for n, b in bots.items():
            if callable(getattr(b, "on_market", None)):
                call(n, "on_market", market(), old[n] if old else engine.portfolio(n), Exchange([]))

    notify(); quote_all(); hedge_all()
    for it in range(intervals):
        for _ in range(config.price_ticks_per_interval - 1):
            engine.tick(); quote_all(); hedge_all()
        prev = {n: engine.portfolio(n) for n in bots}
        events = engine.advance(final=it == intervals - 1)
        notify(prev)
        if not engine.closing:
            quote_all(prev)
        delivered = copy.deepcopy(prev)
        for rcp, ev in events:
            if ev["type"] == "fill" and rcp in bots:
                p = delivered[rcp]
                s = ev["quantity"] if ev["side"] == "BUY" else -ev["quantity"]
                p["positions"][ev["product_id"]] += s
                p["cash"] -= s * ev["price"]
                if callable(getattr(bots[rcp], "on_fill", None)):
                    call(rcp, "on_fill", ev, p, None)
            if ev["type"] == "customer_results":
                for n, b in bots.items():
                    cb = getattr(b, "on_customer_result", None)
                    if cb:
                        for r in ev["results"]:
                            call(n, "on_customer_result", {**r, "traded": r["winner"] == n})
        hedge_all()
    for _ in range(round(config.final_hedge_seconds / engine.tick_seconds) - 1):
        engine.tick(); hedge_all()
    engine.finish()
    out = {}
    for dn, name in label.items():
        a = engine.portfolio(dn)
        out[name] = {"pnl": a["pnl"], "fills": a["customer_trades"], "notional": a["customer_notional"],
                     "fees": a["fees_paid"], "penalties": a["penalties_paid"], "errors": errors[dn]}
    store.close()
    return out


def points(agg, P=100.0):
    names = list(agg)
    N = len(names)
    mean = {n: statistics.mean(agg[n]["pnl"]) for n in names}
    elig = [n for n in names if mean[n] > 0]
    res = {n: {"A": 0.0, "B": 0.0, "C": 0.0} for n in names}
    for cat, w, key in (("A", 1.0, lambda n: mean[n]), ("B", 0.5, lambda n: agg[n]["notional"]),
                        ("C", 0.5, lambda n: agg[n]["fills"])):
        for n in elig:
            r = sum(key(m) > key(n) for m in elig)
            res[n][cat] = w * P * ((N - r) / N) ** 2
    for n in names:
        res[n]["total"] = sum(res[n].values())
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bots", required=True, help="name=path[,name=path...] or paths")
    ap.add_argument("--data", default="demo/demo_data_holdout.csv")
    ap.add_argument("--rules", default="demo/demo_settlement_rules.csv")
    ap.add_argument("--seeds", default="1-4")
    ap.add_argument("--starts", default="0-992:124")
    ap.add_argument("--rfqs", type=int, default=3)
    ap.add_argument("--intervals", type=int, default=12)
    ap.add_argument("--extra", default="demo", help="non-scored dealers: demo|tight|none")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    specs = []
    for part in (a.bots.split(";") if ";" in a.bots else a.bots.split(",")):
        name, path = part.split("=", 1) if "=" in part else (Path(part).stem, part)
        path, _, prm = path.partition("|")              # name=path|{"json": "params"}
        specs.append((name, path, json.loads(prm) if prm else {}))
    ex = {"demo": [("examples/dealer.py", {"edge_range": [0.03, 0.20]})] * 2,
          "tight": [("examples/dealer.py", {"edge_range": [0.01, 0.06]})] * 2, "none": []}[a.extra]
    jobs = [(specs, a.data, a.rules, st, sd, a.rfqs, a.intervals, ex)
            for st in parse_range(a.starts) for sd in parse_range(a.seeds)]
    t = time.time()
    with Pool(os.cpu_count() or 2) as pool:
        res = pool.map(session, jobs, chunksize=1)
    agg = {n: {"pnl": [], "fills": 0, "notional": 0.0, "fees": 0.0, "errors": 0} for n, _, _ in specs}
    for r in res:
        for n, v in r.items():
            agg[n]["pnl"].append(v["pnl"]); agg[n]["fills"] += v["fills"]; agg[n]["notional"] += v["notional"]
            agg[n]["fees"] += v["fees"]; agg[n]["errors"] += v["errors"]
    pts = points(agg)
    S = len(res)
    print(f"league: {len(specs)} bots + {len(ex)} extra dealers, {S} sessions on {Path(a.data).stem}, {time.time() - t:.0f}s")
    print("| bot | mean PnL | std | % positive | fills/session | notional/session | fees/session | A (PnL) | B (notional) | C (orders) | total /200 |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for n in sorted(agg, key=lambda n: -pts[n]["total"]):
        v = agg[n]
        print(f"| {n} | {statistics.mean(v['pnl']):.2f} | {statistics.stdev(v['pnl']):.2f} | "
              f"{100 * sum(x > 0 for x in v['pnl']) / S:.0f}% | {v['fills'] / S:.1f} | {v['notional'] / S:,.0f} | "
              f"{v['fees'] / S:.2f} | {pts[n]['A']:.1f} | {pts[n]['B']:.1f} | {pts[n]['C']:.1f} | {pts[n]['total']:.1f} |")
    if a.out:
        keys = [(st, sd) for st in parse_range(a.starts) for sd in parse_range(a.seeds)]
        sess = [{"_row": k[0], "_seed": k[1], **{n: {"pnl": v["pnl"], "cust": v["fills"], "notional": v["notional"],
                                                    "fees": v["fees"]} for n, v in r.items()}} for k, r in zip(keys, res)]
        Path(a.out).write_text(json.dumps({"args": vars(a), "agg": agg, "points": pts, "sessions": sess}, indent=1))


if __name__ == "__main__":
    main()
