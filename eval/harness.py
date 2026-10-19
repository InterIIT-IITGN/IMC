"""Fast multi-session evaluation on the SUPPLIED matching engine (rfq.engine.Engine).

No sockets or wall-clock waits; reproduces the runner's event order at standard timing:
9 within-interval price updates (quote -> hedge each), penalty check + match at the boundary,
one more price move, new market + quote() BEFORE old fills, fills -> results -> hedge() once,
then 3 final-window updates (hedge only) and settlement.  Verified against demo/run_demo.py by
eval/verify_parity.py.  Not modelled: network latency, skipped updates, in-flight acks.

Usage (from the kit folder):
  python eval/harness.py --bot iitcode_round1.py --field demo --data demo/demo_data.csv \
      --seeds 1-8 --starts 0-960:120 --dump eval/out/x.json
Fields (opponents): demo, tight, verytight, champion, clone, mixed, crowded, none
"""
import argparse, copy, csv, hashlib, importlib.util, json, math, os, random, statistics, sys, time
from dataclasses import asdict
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]
from rfq.engine import Engine, Reject                      # noqa: E402
from rfq.models import HostConfig, Product, RandomCustomers, ReplayPrices   # noqa: E402
from rfq.settlement import parse_settlement               # noqa: E402
from rfq.sdk import Exchange, trades_action                # noqa: E402
from rfq.store import Store                                # noqa: E402

DEMO_SPECS = {"A": dict(max_long=50, max_short=50, fee_per_unit=0.01, breach_penalty_per_unit=1.0),
              "B": dict(max_long=25, max_short=25, fee_per_unit=0.02, breach_penalty_per_unit=2.0)}
DEFAULT_SPEC = dict(max_long=50, max_short=50, fee_per_unit=0.01, breach_penalty_per_unit=1.0)
_CLASS_CACHE = {}


def load_class(path):
    path = str(path)
    if path not in _CLASS_CACHE:
        spec = importlib.util.spec_from_file_location("bot_" + hashlib.md5(path.encode()).hexdigest()[:8],
                                                      ROOT / path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _CLASS_CACHE[path] = mod.Dealer
    return _CLASS_CACHE[path]


def load_rows(path):
    with open(ROOT / path, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        prods = [c for c in rd.fieldnames if c not in ("time_s", "round", "price_version")]
        return [{p: float(r[p]) for p in prods} for r in rd]


def load_rules(path):
    rules = {}
    with open(ROOT / path, newline="", encoding="utf-8-sig") as f:
        rd = csv.reader(f)
        next(rd)
        for row in rd:
            if row and row[0].strip():
                rules[row[0].strip()] = parse_settlement(row[1])
    return rules


def field_spec(name, bot, params):
    """Opponent dealers: list of (file, params)."""
    ex = "examples/dealer.py"
    champ = "strategies/kalp_v2_round1.py"
    if name == "demo":
        return [(ex, {"edge_range": [0.03, 0.20]}), (ex, {"edge_range": [0.03, 0.20]})]
    if name == "tight":
        return [(ex, {"edge_range": [0.01, 0.06]}), (ex, {"edge_range": [0.01, 0.06]})]
    if name == "verytight":
        return [(ex, {"edge_range": [0.0, 0.03]}), (ex, {"edge_range": [0.0, 0.03]})]
    if name == "champion":
        return [(champ, {}), (champ, {})]
    if name == "clone":
        return [(bot, params), (bot, params)]
    if name == "mixed":
        return [(champ, {}), (ex, {"edge_range": [0.01, 0.06]})]
    if name == "crowded":
        return [(champ, {}), (champ, {"win_bonus": 0.10}), (ex, {"edge_range": [0.01, 0.06]}),
                (bot, params), (ex, {"edge_range": [0.0, 0.03]})]
    if name == "none":
        return []
    if name.startswith("rival:"):          # two copies of our bot with the given params
        prm = json.loads(name[len("rival:"):])
        return [("iitcode_round1.py", prm), ("iitcode_round1.py", prm)]
    if name.startswith("rivalmix:"):       # our strong config + the previous best + a tight dealer
        prm = json.loads(name[len("rivalmix:"):])
        return [("iitcode_round1.py", prm), (champ, {"win_bonus": 0.10}), (ex, {"edge_range": [0.01, 0.06]})]
    raise ValueError(name)


def run_session(job):
    (bot, params, field, data, rules_path, start, seed, rfqs, intervals, products, markout_k) = job
    rows = load_rows(data)
    rules = load_rules(rules_path)
    prices = ReplayPrices(rows, rules, start)
    prods = []
    for p, v in rows[start].items():
        spec = {**DEMO_SPECS.get(p, DEFAULT_SPEC), **(products or {}).get(p, {})}
        prods.append(Product(p, v, **spec))
    config = HostConfig(products=prods, price_model=prices,
                        customer_model=RandomCustomers(orders_per_interval=rfqs, quantities=(2, 4, 10),
                                                       limit_offset=(0.03, 0.30)),
                        seed=seed)
    store = Store(":memory:")
    engine = Engine(config, store)
    W = {}
    for prod in rows[start]:
        r = prices.settlements.get(prod, "LAST_PRICE")
        if r == "LAST_PRICE":
            W[prod] = {prod: 1.0}
        else:
            w = {}
            for ref_, c in r.items():
                if ref_ == "CONSTANT":
                    continue
                for b, x in (W.get(ref_) or {ref_: 1.0}).items():
                    w[b] = w.get(b, 0.0) + c * x
            W[prod] = w
    attr = {"intra": 0.0, "boundary": 0.0, "final": 0.0, "max_abs_expo_after_hedge": 0.0,
            "max_abs_expo_at_match": 0.0}

    def expo_now():
        e = {}
        for prod, q in engine.accounts["dealer_1"]["positions"].items():
            for b, c in W[prod].items():
                e[b] = e.get(b, 0.0) + q * c * specs[prod]["multiplier"]
        return e

    def step_risk(kind, e, before, after):
        attr[kind] += sum(e.get(b, 0.0) * (after[b] - before[b]) for b in e)
    bots = {"dealer_1": load_class(bot)(**params)}
    for i, (f, prm) in enumerate(field_spec(field, bot, params)):
        prm = dict(prm)
        if f.endswith("examples/dealer.py"):
            prm.setdefault("seed", seed + 2 + i)
        bots[f"dealer_{i + 2}"] = load_class(f)(**prm)
    for name in bots:
        engine.register(name)
    specs = {p.product_id: asdict(p) for p in config.products}
    stats = {"max_ms": 0.0, "calls": 0, "errors": [], "rejections": [], "slow_calls": 0}
    path = []           # focal positions per price version
    price_path = []     # prices per version

    def market():
        return {**engine.market(), "products": copy.deepcopy(specs)}

    def call(name, method, *args):
        t = time.perf_counter()
        try:
            out = getattr(bots[name], method)(*copy.deepcopy(args))
        except Exception as exc:          # a crash would disconnect the bot live
            if name == "dealer_1":
                stats["errors"].append(f"{method}: {exc!r}")
            out = None
        dt = time.perf_counter() - t
        if name == "dealer_1":
            stats["max_ms"] = max(stats["max_ms"], dt * 1000)
            stats["calls"] += 1
            if dt > 0.5:
                stats["slow_calls"] += 1
        return out

    def quote_all(old=None):
        m = market()
        for name in bots:
            q = call(name, "quote", m["active_orders"], m, old[name] if old else engine.portfolio(name))
            if q is not None and not isinstance(q, dict) and name == "dealer_1":
                stats["errors"].append("quote returned " + type(q).__name__)
                continue
            for oid, price in (q or {}).items():
                try:
                    engine.set_quote(name, oid, None if price is None else float(price))
                except Reject as exc:
                    if name == "dealer_1":
                        stats["rejections"].append(exc.code)

    def hedge_all():
        m = market()
        for name in bots:
            trades = call(name, "hedge", m, engine.portfolio(name))
            try:
                batches = trades_action(trades)
            except Exception as exc:
                if name == "dealer_1":
                    stats["errors"].append(f"hedge format: {exc!r}")
                continue
            for batch in batches:
                execs = []
                for i, tr in enumerate(batch["trades"]):
                    try:
                        execs.append(engine.trade(name, tr, f"x:{engine.price_version}:{i}"))
                    except Reject as exc:
                        if name == "dealer_1":
                            stats["rejections"].append(exc.code)
                if callable(getattr(bots[name], "on_fill", None)):
                    for fl in execs:
                        call(name, "on_fill", fl, engine.portfolio(name), None)

    def record():
        path.append(dict(engine.accounts["dealer_1"]["positions"]))
        price_path.append(dict(engine.prices))

    def notify_market(old=None):
        for name, b in bots.items():
            if callable(getattr(b, "on_market", None)):
                call(name, "on_market", market(), old[name] if old else engine.portfolio(name), Exchange([]))

    notify_market()
    quote_all()
    hedge_all()
    record()
    for it in range(intervals):
        for _ in range(config.price_ticks_per_interval - 1):
            e0, p0 = expo_now(), dict(engine.prices)
            attr["max_abs_expo_after_hedge"] = max([attr["max_abs_expo_after_hedge"]] + [abs(x) for x in e0.values()])
            engine.tick()
            step_risk("intra", e0, p0, engine.prices)
            quote_all()
            hedge_all()
            record()
        prev = {n: engine.portfolio(n) for n in bots}
        p0 = dict(engine.prices)
        events = engine.advance(final=it == intervals - 1)
        e1 = expo_now()      # after penalties + fills, before the post-match move is hedged
        attr["max_abs_expo_at_match"] = max([attr["max_abs_expo_at_match"]] + [abs(x) for x in e1.values()])
        step_risk("boundary", e1, p0, engine.prices)
        notify_market(prev)
        if not engine.closing:
            quote_all(prev)
        delivered = copy.deepcopy(prev)
        for rcp, ev in events:
            if ev["type"] == "fill" and rcp in bots:
                p = delivered[rcp]
                s = ev["quantity"] if ev["side"] == "BUY" else -ev["quantity"]
                p["positions"][ev["product_id"]] += s
                p["cash"] -= s * ev["price"] * specs[ev["product_id"]]["multiplier"]
                p["customer_trades"] += 1
                if callable(getattr(bots[rcp], "on_fill", None)):
                    call(rcp, "on_fill", ev, p, None)
            if ev["type"] == "customer_results":
                for name, b in bots.items():
                    cb = getattr(b, "on_customer_result", None)
                    if cb:
                        for r in ev["results"]:
                            call(name, "on_customer_result", {**r, "traded": r["winner"] == name})
        hedge_all()
        record()
    for _ in range(round(config.final_hedge_seconds / engine.tick_seconds) - 1):
        e0, p0 = expo_now(), dict(engine.prices)
        engine.tick()
        step_risk("final", e0, p0, engine.prices)
        hedge_all()
        record()
    settle_pos = dict(engine.accounts["dealer_1"]["positions"])
    engine.finish()
    accounts = {n: engine.portfolio(n) for n in bots}
    # markouts of focal customer fills: value change k versions after the match, per unit, signed
    vers = [None] * 0
    trades = [t for t in engine.trades if t["dealer_id"] == "dealer_1" and t["counterparty"] == "customer"]
    base_version = 1
    mk = {str(k): [] for k in markout_k}
    for t in trades:
        v = t["price_version"] - base_version
        sgn = 1.0 if t["side"] == "BUY" else -1.0
        for k in markout_k:
            j = min(v + k, len(price_path) - 1)
            if 0 <= j:
                mk[str(k)].append(sgn * (price_path[j][t["product_id"]] - t["reference_price"]))
    focal = accounts["dealer_1"]
    store.close()
    return {
        "start": start, "seed": seed, "field": field, "data": data,
        "pnl": focal["pnl"], "customer_trades": focal["customer_trades"],
        "customer_notional": focal["customer_notional"], "exchange_notional": focal["exchange_notional"],
        "fees": focal["fees_paid"], "penalties": focal["penalties_paid"],
        "settle_positions": settle_pos,
        "max_abs_pos": {p: max(abs(x[p]) for x in path) for p in path[0]},
        "markups": [ (1 if t["side"] == "SELL" else -1) * (t["price"] - t["reference_price"]) for t in trades],
        "markouts": mk,
        "fill_products": [t["product_id"] for t in trades],
        "others": {n: {"pnl": a["pnl"], "customer_trades": a["customer_trades"],
                       "customer_notional": a["customer_notional"]} for n, a in accounts.items() if n != "dealer_1"},
        "attr": attr, "max_ms": stats["max_ms"],
        "focal_trades": [(t["price_version"], t["counterparty"], t["product_id"], t["side"], t["quantity"])
                         for t in engine.trades if t["dealer_id"] == "dealer_1"], "slow_calls": stats["slow_calls"], "errors": stats["errors"][:5],
        "n_errors": len(stats["errors"]), "rejections": len(stats["rejections"]),
        "rejection_codes": sorted(set(stats["rejections"])),
    }


def parse_range(text):
    out = []
    for part in str(text).split(","):
        if "-" in part:
            a, rest = part.split("-", 1)
            b, step = (rest.split(":") + ["1"])[:2]
            out += list(range(int(a), int(b) + 1, int(step)))
        elif part:
            out.append(int(part))
    return out


def summarize(sessions, round_size=10, n_boot=4000, rng_seed=0):
    pnl = [s["pnl"] for s in sessions]
    n = len(pnl)
    srt = sorted(pnl)
    q = lambda a, f: a[min(len(a) - 1, max(0, int(f * (len(a) - 1) + 0.5)))]
    rng = random.Random(rng_seed)
    boots = sorted(statistics.mean(rng.choice(pnl) for _ in range(round_size)) for _ in range(n_boot))
    mko = {}
    for k in sessions[0]["markouts"]:
        allv = [x for s in sessions for x in s["markouts"][k]]
        mko[k] = statistics.mean(allv) if allv else 0.0
    others_pnl = [statistics.mean(o["pnl"] for o in s["others"].values()) for s in sessions if s["others"]]
    others_fills = [statistics.mean(o["customer_trades"] for o in s["others"].values()) for s in sessions if s["others"]]
    allm = [x for s in sessions for x in s["markups"]]
    return {
        "sessions": n, "mean": statistics.mean(pnl), "median": q(srt, 0.5),
        "std": statistics.stdev(pnl) if n > 1 else 0.0, "se": (statistics.stdev(pnl) / math.sqrt(n)) if n > 1 else 0.0,
        "p5": q(srt, 0.05), "min": srt[0], "pct_pos": 100.0 * sum(x > 0 for x in pnl) / n,
        f"round{round_size}_p5": q(boots, 0.05), f"round{round_size}_p_nonpos": 100.0 * sum(b <= 0 for b in boots) / n_boot,
        "fills": statistics.mean(s["customer_trades"] for s in sessions),
        "notional": statistics.mean(s["customer_notional"] for s in sessions),
        "fees": statistics.mean(s["fees"] for s in sessions),
        "penalties": statistics.mean(s["penalties"] for s in sessions),
        "markup_mean": statistics.mean(allm) if allm else 0.0,
        "markout": mko,
        "opp_pnl": statistics.mean(others_pnl) if others_pnl else None,
        "opp_fills": statistics.mean(others_fills) if others_fills else None,
        "max_ms": max(s["max_ms"] for s in sessions), "errors": sum(s["n_errors"] for s in sessions),
        "rejections": sum(s["rejections"] for s in sessions),
        "risk_intra": statistics.mean(s["attr"]["intra"] for s in sessions),
        "risk_boundary": statistics.mean(s["attr"]["boundary"] for s in sessions),
        "risk_boundary_std": statistics.pstdev([s["attr"]["boundary"] for s in sessions]),
        "risk_intra_std": statistics.pstdev([s["attr"]["intra"] for s in sessions]),
        "non_risk_pnl_std": statistics.pstdev([s["pnl"] - s["attr"]["intra"] - s["attr"]["boundary"] - s["attr"]["final"] for s in sessions]),
    }


def jobs_for(bot, params, field, data, rules, starts, seeds, rfqs, intervals, products, markout_k=(1, 2, 5, 10)):
    return [(bot, params, field, data, rules, st, sd, rfqs, intervals, products, tuple(markout_k))
            for st in starts for sd in seeds]


def run_jobs(jobs, procs=None):
    procs = procs or max(1, (os.cpu_count() or 2))
    if procs == 1 or len(jobs) == 1:
        return [run_session(j) for j in jobs]
    with Pool(procs) as pool:
        return pool.map(run_session, jobs, chunksize=1)


def fmt(s):
    keys = ["sessions", "mean", "median", "std", "p5", "pct_pos", "round10_p5", "round10_p_nonpos", "fills",
            "notional", "fees", "penalties", "markup_mean", "opp_pnl", "opp_fills", "max_ms", "errors", "rejections",
            "risk_intra_std", "risk_boundary_std", "non_risk_pnl_std"]
    return " ".join(f"{k}={s[k]:.3f}" if isinstance(s[k], float) else f"{k}={s[k]}" for k in keys if k in s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bot", default="iitcode_round1.py")
    ap.add_argument("--params", default="{}")
    ap.add_argument("--field", default="demo")
    ap.add_argument("--data", default="demo/demo_data.csv")
    ap.add_argument("--rules", default="demo/demo_settlement_rules.csv")
    ap.add_argument("--seeds", default="1-4")
    ap.add_argument("--starts", default="0-960:120")
    ap.add_argument("--rfqs", type=int, default=3)
    ap.add_argument("--intervals", type=int, default=12)
    ap.add_argument("--products", default="{}")
    ap.add_argument("--procs", type=int, default=None)
    ap.add_argument("--dump", default=None)
    a = ap.parse_args()
    jobs = jobs_for(a.bot, json.loads(a.params), a.field, a.data, a.rules, parse_range(a.starts),
                    parse_range(a.seeds), a.rfqs, a.intervals, json.loads(a.products))
    t = time.time()
    res = run_jobs(jobs, a.procs)
    s = summarize(res)
    print(fmt(s), f"wall={time.time() - t:.1f}s")
    if a.dump:
        Path(a.dump).parent.mkdir(parents=True, exist_ok=True)
        Path(a.dump).write_text(json.dumps({"args": vars(a), "summary": s, "sessions": res}, indent=1))


if __name__ == "__main__":
    main()
