"""Fast multi-session evaluation on simulated rounds, using the kit's matching engine.

Event order is the runner's (as in eval/harness.py): 9 in-interval updates with quote -> hedge,
penalty check + match, one more move, new market + quote() before old fills, fills -> results ->
hedge(), then the final window (hedge only) and settlement.

Usage (from the kit folder):
  python -m sim.runner --bot strategies/sayeed_r1_v2.py --preset moderate --world-seed 1 \
      --sessions 1-8 --field pro:10
Fields: "examples" (kit example dealers), "pro:N" (N parametric rivals), "bot:<file>" (a copy of a
bot file), combined with "+", e.g. "pro:8+bot:strategies/sayeed_r1_v1.py".
Reported per session: PnL, fills, notional, fees, penalties, impact cost, and PnL/markouts split by
customer type (liquidity / informed / momentum), so adverse selection is visible directly.
"""
import argparse, copy, hashlib, importlib.util, inspect, json, math, os, random, statistics, sys, time
from dataclasses import asdict
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]
from rfq.engine import Reject                                    # noqa: E402
from rfq.models import HostConfig, Product                       # noqa: E402
from rfq.sdk import trades_action                                # noqa: E402
from rfq.store import Store                                      # noqa: E402
from sim import presets                                          # noqa: E402
from sim.customers import SimCustomers                           # noqa: E402
from sim.market import ImpactEngine, SimPrices                   # noqa: E402
from sim.world import World                                      # noqa: E402

_CLS = {}
_WORLDS = {}


def load_class(path):
    if path not in _CLS:
        spec = importlib.util.spec_from_file_location("simbot_" + hashlib.md5(path.encode()).hexdigest()[:8],
                                                      ROOT / path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _CLS[path] = mod.Dealer
    return _CLS[path]


def make_bot(path, params, rules):
    cls = load_class(path)
    prm = dict(params)
    try:
        if "settlement_rules" in inspect.signature(cls.__init__).parameters and "settlement_rules" not in prm:
            prm["settlement_rules"] = rules
    except (TypeError, ValueError):
        pass
    return cls(**prm)


def field_from_spec(spec, seed, rules):
    """Rival dealers for a field spec string."""
    out = []
    rng = random.Random(seed * 7919 + 13)
    for part in [s for s in spec.split("+") if s]:
        if part == "examples":
            for i in range(2):
                out.append(("examples/dealer.py", {"edge_range": [0.03, 0.20], "seed": seed + 2 + i}))
        elif part.startswith("pro:"):
            for i in range(int(part[4:])):
                out.append(("sim/opponents.py", {
                    "edge_vol": rng.uniform(0.15, 1.2), "skew": rng.uniform(0.0, 1.0),
                    "hedge_frac": rng.uniform(0.5, 1.0), "hedge_min": rng.choice([1.0, 1.0, 5.0]),
                    "use_formula": rng.random() < 0.7, "decline_prob": rng.uniform(0.0, 0.2),
                    "seed": seed * 100 + i}))
        elif part.startswith("bot:"):
            out.append((part[4:], {}))
        elif part == "none":
            pass
        else:
            raise ValueError(f"unknown field part {part!r}")
    return out


def world_for(preset, world_seed, overrides):
    key = (preset, world_seed, json.dumps(overrides, sort_keys=True))
    if key not in _WORLDS:
        sc, cc, sess = presets.get(preset, world_seed, **overrides)
        _WORLDS[key] = (World(sc), cc, sess)
    return _WORLDS[key]


def run_session(job):
    bot, params, preset, world_seed, path_seed, field, intervals, overrides, markout_k = job
    world, ccfg, sess = world_for(preset, world_seed, overrides or {})
    intervals = intervals or sess["intervals"]
    field = field or sess["field"]
    T = intervals * 10 + 12
    pm = SimPrices(world, T, path_seed)
    customers = SimCustomers(world, pm, ccfg, seed=path_seed)
    p0 = pm.P[0]
    products = [Product(pid, float(p0[k]), **world.products[k].spec) for k, pid in enumerate(world.ids)]
    config = HostConfig(products=products, price_model=pm, customer_model=customers, seed=path_seed)
    store = Store(":memory:")
    engine = ImpactEngine(config, store, world, pm)
    rules = world.settlement_rules()
    bots = {"dealer_1": make_bot(bot, params, rules)}
    for i, (f, prm) in enumerate(field_from_spec(field, path_seed, rules)):
        bots[f"dealer_{i + 2}"] = make_bot(f, prm, rules)
    for name in bots:
        engine.register(name)
    specs = {p.product_id: asdict(p) for p in products}
    st = {"max_ms": 0.0, "errors": [], "rejections": 0, "slow": 0}
    price_rows = []

    def market():
        m = engine.market()
        m["products"] = specs
        return m

    def call(name, method, *args):
        t = time.perf_counter()
        try:
            out = getattr(bots[name], method)(*args)
        except Exception as exc:
            if name == "dealer_1":
                st["errors"].append(f"{method}: {exc!r}")
            out = None
        if name == "dealer_1":
            dt = (time.perf_counter() - t) * 1000
            st["max_ms"] = max(st["max_ms"], dt)
            st["slow"] += dt > 500
        return out

    def quote_all(old=None):
        m = market()
        for name in bots:
            q = call(name, "quote", m["active_orders"], m, copy.deepcopy(old[name] if old else engine.portfolio(name)))
            if not isinstance(q, dict):
                continue
            for oid, price in q.items():
                try:
                    engine.set_quote(name, oid, None if price is None else float(price))
                except (Reject, TypeError, ValueError):
                    if name == "dealer_1":
                        st["rejections"] += 1

    def hedge_all():
        m = market()
        for name in bots:
            tr = call(name, "hedge", m, engine.portfolio(name))
            try:
                batches = trades_action(tr)
            except Exception:
                continue
            for b in batches:
                for i, t in enumerate(b["trades"]):
                    try:
                        fl = engine.trade(name, t, f"x:{engine.price_version}:{i}")
                        cb = getattr(bots[name], "on_fill", None)
                        if callable(cb):
                            call(name, "on_fill", fl, engine.portfolio(name), None)
                    except Reject:
                        if name == "dealer_1":
                            st["rejections"] += 1

    def notify(old=None):
        for name, b in bots.items():
            if callable(getattr(b, "on_market", None)):
                call(name, "on_market", market(), old[name] if old else engine.portfolio(name), None)

    def record():
        price_rows.append([engine.prices[p] for p in world.ids])

    notify(); quote_all(); hedge_all(); record()
    for it in range(intervals):
        for _ in range(config.price_ticks_per_interval - 1):
            engine.tick(); quote_all(); hedge_all(); record()
        prev = {n: engine.portfolio(n) for n in bots}
        events = engine.advance(final=it == intervals - 1)
        notify(prev)
        if not engine.closing:
            quote_all(prev)
        for rcp, ev in events:
            if ev["type"] == "fill" and rcp in bots and callable(getattr(bots[rcp], "on_fill", None)):
                call(rcp, "on_fill", ev, engine.portfolio(rcp), None)
            if ev["type"] == "customer_results":
                for name, b in bots.items():
                    cb = getattr(b, "on_customer_result", None)
                    if cb:
                        for r in ev["results"]:
                            call(name, "on_customer_result", {**r, "traded": r["winner"] == name})
        hedge_all(); record()
    for _ in range(round(config.final_hedge_seconds / engine.tick_seconds) - 1):
        engine.tick(); hedge_all(); record()
    engine.finish()
    acc = {n: engine.portfolio(n) for n in bots}
    # customer-type attribution of the focal dealer's fills
    idx = world.index
    by_type = {}
    trades = [t for t in engine.trades if t["dealer_id"] == "dealer_1" and t["counterparty"] == "customer"]
    for t in trades:
        kind = customers.labels.get(t["order_id"], "?")
        sgn = 1.0 if t["side"] == "BUY" else -1.0
        mult = specs[t["product_id"]]["multiplier"]
        v = t["price_version"] - 1
        j = min(v + markout_k, len(price_rows) - 1)
        later = price_rows[j][idx[t["product_id"]]]
        d = by_type.setdefault(kind, {"fills": 0, "notional": 0.0, "markout_pnl": 0.0, "edge_pnl": 0.0})
        d["fills"] += 1
        d["notional"] += t["notional"]
        d["markout_pnl"] += sgn * (later - t["price"]) * t["quantity"] * mult
        d["edge_pnl"] += sgn * (t["reference_price"] - t["price"]) * t["quantity"] * mult
    labels = list(customers.labels.values())
    f = acc["dealer_1"]
    store.close()
    return {"preset": preset, "world_seed": world_seed, "path_seed": path_seed, "field": field,
            "pnl": f["pnl"], "fills": f["customer_trades"], "notional": f["customer_notional"],
            "fees": f["fees_paid"], "penalties": f["penalties_paid"], "exchange_trades": f["exchange_trades"],
            "impact_cost": engine.impact_cost.get("dealer_1", 0.0), "by_type": by_type,
            "rfq_mix": {k: labels.count(k) for k in set(labels)},
            "regime_share": [float((pm.regime == r).mean()) for r in range(3)], "breaks": len(pm.breaks),
            "others": {n: {"pnl": a["pnl"], "fills": a["customer_trades"], "notional": a["customer_notional"]}
                       for n, a in acc.items() if n != "dealer_1"},
            "max_ms": st["max_ms"], "slow_calls": st["slow"], "errors": st["errors"][:3],
            "n_errors": len(st["errors"]), "rejections": st["rejections"]}


def parse_range(text):
    out = []
    for part in str(text).split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return out


def summarize(rs):
    pnl = [r["pnl"] for r in rs]
    n = len(pnl)
    srt = sorted(pnl)
    rng = random.Random(0)
    boots = sorted(statistics.mean(rng.choice(pnl) for _ in range(10)) for _ in range(2000))
    types = {}
    for r in rs:
        for k, d in r["by_type"].items():
            t = types.setdefault(k, {"fills": 0, "notional": 0.0, "markout_pnl": 0.0, "edge_pnl": 0.0})
            for kk in t:
                t[kk] += d[kk]
    for t in types.values():
        for kk in t:
            t[kk] /= n
    opp = [statistics.mean(o["pnl"] for o in r["others"].values()) for r in rs if r["others"]]
    oppf = [max(o["fills"] for o in r["others"].values()) for r in rs if r["others"]]
    return {"sessions": n, "mean": statistics.mean(pnl), "std": statistics.stdev(pnl) if n > 1 else 0.0,
            "p5": srt[int(0.05 * (n - 1))], "pct_pos": 100.0 * sum(x > 0 for x in pnl) / n,
            "round10_p5": boots[int(0.05 * len(boots))],
            "fills": statistics.mean(r["fills"] for r in rs), "notional": statistics.mean(r["notional"] for r in rs),
            "fees": statistics.mean(r["fees"] for r in rs), "penalties": statistics.mean(r["penalties"] for r in rs),
            "impact_cost": statistics.mean(r["impact_cost"] for r in rs),
            "exchange_trades": statistics.mean(r.get("exchange_trades", 0) for r in rs),
            "by_type": types, "opp_mean_pnl": statistics.mean(opp) if opp else None,
            "opp_best_fills": statistics.mean(oppf) if oppf else None,
            "max_ms": max(r["max_ms"] for r in rs), "slow_calls": sum(r["slow_calls"] for r in rs),
            "errors": sum(r["n_errors"] for r in rs), "rejections": sum(r["rejections"] for r in rs),
            "first_errors": next((r["errors"] for r in rs if r["errors"]), [])}


def run(bot, params, preset, world_seed, sessions, field=None, intervals=None, overrides=None, procs=None,
        markout_k=10):
    jobs = [(bot, params, preset, world_seed, s, field, intervals, overrides or {}, markout_k) for s in sessions]
    procs = procs or os.cpu_count() or 1
    if procs == 1 or len(jobs) == 1:
        return [run_session(j) for j in jobs]
    with Pool(min(procs, len(jobs))) as pool:
        return pool.map(run_session, jobs, chunksize=1)


def fmt(s):
    head = (f"sessions={s['sessions']} mean={s['mean']:.2f} std={s['std']:.2f} p5={s['p5']:.2f} "
            f"pos={s['pct_pos']:.0f}% round10_p5={s['round10_p5']:.2f} fills={s['fills']:.1f} "
            f"notional={s['notional']:,.0f} fees={s['fees']:.2f} pen={s['penalties']:.2f} "
            f"impact={s['impact_cost']:.2f} exch_trades={s['exchange_trades']:.0f} opp_pnl={s['opp_mean_pnl'] if s['opp_mean_pnl'] is None else round(s['opp_mean_pnl'], 2)} "
            f"opp_best_fills={s['opp_best_fills'] if s['opp_best_fills'] is None else round(s['opp_best_fills'], 1)} "
            f"max_ms={s['max_ms']:.0f} errors={s['errors']} rej={s['rejections']}")
    types = " | ".join(f"{k}: fills={v['fills']:.1f} edge={v['edge_pnl']:+.2f} markout10={v['markout_pnl']:+.2f}"
                       for k, v in sorted(s["by_type"].items()))
    return head + "\n    by customer type: " + types


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bot", default="strategies/sayeed_r1_v2.py")
    ap.add_argument("--params", default="{}")
    ap.add_argument("--preset", default="beginner", choices=sorted(presets.PRESETS))
    ap.add_argument("--world-seed", type=int, default=1)
    ap.add_argument("--sessions", default="1-8")
    ap.add_argument("--field", default=None)
    ap.add_argument("--intervals", type=int, default=None)
    ap.add_argument("--override", default="{}", help='e.g. {"cc.mix_informed": 0.3, "sc.impact_vol_per_limit": 0}')
    ap.add_argument("--procs", type=int, default=None)
    ap.add_argument("--dump", default=None)
    a = ap.parse_args()
    t = time.time()
    rs = run(a.bot, json.loads(a.params), a.preset, a.world_seed, parse_range(a.sessions), a.field, a.intervals,
             json.loads(a.override), a.procs)
    s = summarize(rs)
    print(fmt(s), f"\n    wall={time.time() - t:.1f}s")
    if s["first_errors"]:
        print("    first errors:", s["first_errors"])
    if a.dump:
        Path(a.dump).parent.mkdir(parents=True, exist_ok=True)
        Path(a.dump).write_text(json.dumps({"args": vars(a), "summary": s, "sessions": rs}, indent=1, default=float))


if __name__ == "__main__":
    main()
