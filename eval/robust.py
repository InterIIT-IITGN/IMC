"""Robust bot ranking with the problem statement's scoring.  Two modes:

  demo   each bot alone against the kit's two example dealers (markups U(0.03, 0.20), flatten every
         position), as in demo/run_demo.py.  Every bot plays the identical set of sessions, then the bots are
         ranked against each other as if those sessions were one round.
  arena  every bot in the SAME sessions (one crowded field, like the real event, where all teams' dealers
         receive the same RFQs), seats rotated each session.

    python eval/robust.py demo  --bots auto --suite standard --loads 3,36 --out eval/out/robust_demo
    python eval/robust.py arena --bots auto --suite standard --loads 3,36 --out eval/out/robust_arena
    python eval/robust.py arena --bots "v4=strategies/sayeed_r1_v4.py;k=strategies/round1/kalp_v4_round1.py|{\\"win_bonus\\": 0.06}"

Bots: "auto" = every strategies/**/*.py with a Dealer class, identical files (ignoring line endings)
counted once, preferring strategies/round1/.  Or "name=path[|json params];...".

Robustness:
  * price paths from several sources, scored separately and pooled:
      fresh   synthetic windows from the fitted demo model that nothing was tuned on (data/synth_final*.csv)
      stress  the same model with fat tails, 2x volatility, slower and faster gap reversion
      demo    the organisers' demo_data.csv and demo_data_holdout.csv
    one customer seed per (window, repeat), never shared between windows;
  * kit rules for bot failures: an exception, a call over 1 s or a wrong return type shuts the bot down for
    the rest of the session (its quotes are withdrawn, positions stay and are settled), as in PARTICIPANTS.md;
  * scoring exactly as IMC_TRADING.pdf: average-PnL rank (P), summed customer notional rank (P/2), summed
    customer orders rank (P/2), ((N - r)/N)^2, PnL/notional rounded to 0.01, ties share the points of the ranks
    they occupy, ineligible teams (average PnL <= 0; B/C also need >= 1 customer trade) removed and re-ranked;
  * uncertainty by block bootstrap over price windows: expected points, P(1st), and P(round average <= 0)
    for rounds of 10 and 20 sessions (the live session count is not published);
  * per-source ranks, to show whether a bot's position holds on every kind of path.
"""
import argparse
import copy
import hashlib
import json
import os
import random
import re
import statistics as st
import sys
import time
from collections import defaultdict
from dataclasses import asdict
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
from eval.harness import load_class, load_rows, load_rules, DEMO_SPECS, DEFAULT_SPEC   # noqa: E402
from round_score import round_points                                                  # noqa: E402
from rfq.engine import Engine, Reject                                                 # noqa: E402
from rfq.models import HostConfig, Product, RandomCustomers, ReplayPrices            # noqa: E402
from rfq.sdk import Exchange, trades_action                                           # noqa: E402
from rfq.store import Store                                                           # noqa: E402

EXAMPLE = "examples/dealer.py"
CALL_LIMIT_S = 1.0
RULES = "demo/demo_settlement_rules.csv"

SUITES = {
    # source -> list of (file, window starts, repeats)
    "quick": {"fresh": [("data/synth_final1.csv", "all", 1)],
              "demo": [("demo/demo_data.csv", "all", 1), ("demo/demo_data_holdout.csv", "all", 1)]},
    "standard": {"fresh": [(f"data/synth_final{i}.csv", "all", 1) for i in (1, 2, 3)],
                 "stress": [(f"data/synth_{v}.csv", "first10", 1) for v in ("fat", "vol2", "slow", "fast")],
                 "demo": [("demo/demo_data.csv", "all", 2), ("demo/demo_data_holdout.csv", "all", 2)]},
    "check": {"fresh": [(f"data/synth_check{i}.csv", "all", 1) for i in (1, 2, 3)],
              "stress": [(f"data/synth_{v}.csv", "first10", 1) for v in ("fat", "vol2", "slow", "fast")],
              "demo": [("demo/demo_data.csv", "all", 2), ("demo/demo_data_holdout.csv", "all", 2)]},
    "full": {"fresh": [(f"data/synth_final{i}.csv", "all", 2) for i in (1, 2, 3)],
             "stress": [(f"data/synth_{v}.csv", "all", 1) for v in ("fat", "vol2", "slow", "fast")],
             "demo": [("demo/demo_data.csv", "all", 4), ("demo/demo_data_holdout.csv", "all", 4)]},
}


# --------------------------------------------------------------------------- bots
def discover():
    files = sorted(Path(ROOT, "strategies").rglob("*.py"),
                   key=lambda p: (0 if p.parent.name == "round1" else 1 if p.parent.name == "strategies" else 2, str(p)))
    seen, out = {}, []
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace").replace("\r", "")
        if not re.search(r"^class Dealer\b", text, re.M):
            continue
        h = hashlib.md5(text.encode()).hexdigest()
        rel = str(f.relative_to(ROOT)).replace("\\", "/")
        if h in seen:
            continue
        seen[h] = rel
        name = rel[len("strategies/"):-3].replace("_round1", "")
        out.append((name, rel, {}))
    return out


def parse_bots(text):
    if text == "auto":
        return discover()
    out = []
    for part in filter(None, (text.split(";") if ";" in text else text.split(","))):
        name, path = part.split("=", 1)
        path, _, prm = path.partition("|")
        out.append((name.strip(), path.strip(), json.loads(prm) if prm else {}))
    return out


def preflight(bots):
    """Bots that cannot be loaded or constructed score nothing (as in the competition); report them."""
    ok, bad = [], []
    for name, path, prm in bots:
        try:
            load_class(path)(**prm)
            ok.append((name, path, prm))
        except Exception as exc:                       # noqa: BLE001
            bad.append((name, path, repr(exc)[:120]))
    return ok, bad


# --------------------------------------------------------------------------- one session
def run_session(job):
    """job: (participants, data, start, seed, rfqs, intervals, strict); participants = [(name, path, params, scored)]."""
    parts, data, start, seed, rfqs, intervals, strict = job
    rows = load_rows(data)
    prices = ReplayPrices(rows, load_rules(RULES), start)
    prods = [Product(p, v, **{**DEMO_SPECS.get(p, DEFAULT_SPEC)}) for p, v in rows[start].items()]
    config = HostConfig(products=prods, price_model=prices,
                        customer_model=RandomCustomers(orders_per_interval=rfqs, quantities=(2, 4, 10),
                                                       limit_offset=(0.03, 0.30)), seed=seed)
    store = Store(":memory:")
    engine = Engine(config, store)
    k = len(parts)
    seated = [parts[(i + seed) % k] for i in range(k)]                 # rotate seats every session
    bots, label, scored = {}, {}, set()
    for i, (name, path, prm, is_scored) in enumerate(seated):
        dn = f"dealer_{i + 1}"
        prm = dict(prm)
        if path.endswith(EXAMPLE):
            prm.setdefault("seed", seed * 7 + i)
        bots[dn] = load_class(path)(**prm)
        label[dn] = name
        if is_scored:
            scored.add(dn)
    for n in bots:
        engine.register(n)
    specs = {p.product_id: asdict(p) for p in config.products}
    stats = {n: {"errors": 0, "stopped": None, "max_ms": 0.0, "slow": 0} for n in bots}
    alive = set(bots)

    def market():
        return {**engine.market(), "products": copy.deepcopy(specs)}

    def stop(n, why):
        if n in alive:
            alive.discard(n)
            stats[n]["stopped"] = why
            for o in engine.market().get("active_orders", []):
                try:
                    engine.set_quote(n, o["order_id"], None)
                except Exception:                      # noqa: BLE001
                    pass

    def call(n, m, *a, kind=None):
        if n not in alive:
            return None
        t = time.perf_counter()
        try:
            r = getattr(bots[n], m)(*copy.deepcopy(a))
        except Exception as exc:                       # noqa: BLE001
            stats[n]["errors"] += 1
            if strict:
                stop(n, f"{m}: {type(exc).__name__}")
            return None
        dt = time.perf_counter() - t
        stats[n]["max_ms"] = max(stats[n]["max_ms"], dt * 1000)
        if dt > CALL_LIMIT_S:
            stats[n]["slow"] += 1
            if strict:
                stop(n, f"{m} took {dt:.2f} s")
                return None
        if kind == "quote" and r is not None and not isinstance(r, dict):
            if strict:
                stop(n, "quote returned " + type(r).__name__)
            return None
        return r

    def quote_all(old=None):
        m = market()
        for n in bots:
            q = call(n, "quote", m["active_orders"], m, old[n] if old else engine.portfolio(n), kind="quote")
            for oid, px in (q or {}).items():
                try:
                    engine.set_quote(n, oid, None if px is None else float(px))
                except (Reject, TypeError, ValueError):
                    pass

    def hedge_all():
        m = market()
        for n in bots:
            if n not in alive:
                continue
            tr = call(n, "hedge", m, engine.portfolio(n))
            try:
                batches = trades_action(tr)
            except Exception:                          # noqa: BLE001
                if strict and tr is not None:
                    stop(n, "hedge returned an invalid value")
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
                    if getattr(b, "on_customer_result", None):
                        for r in ev["results"]:
                            call(n, "on_customer_result", {**r, "traded": r["winner"] == n})
        hedge_all()
    for _ in range(round(config.final_hedge_seconds / engine.tick_seconds) - 1):
        engine.tick(); hedge_all()
    engine.finish()
    out = {}
    for dn in scored:
        a = engine.portfolio(dn)
        out[label[dn]] = {"pnl": a["pnl"], "cust": a["customer_trades"], "notional": a["customer_notional"],
                          "fees": a["fees_paid"], "pen": a["penalties_paid"], "errors": stats[dn]["errors"],
                          "stopped": stats[dn]["stopped"], "max_ms": round(stats[dn]["max_ms"], 1),
                          "slow": stats[dn]["slow"]}
    store.close()
    return out


# --------------------------------------------------------------------------- plan
def windows(data, which, length=124):
    n = sum(1 for _ in open(ROOT / data)) - 1
    w = list(range(0, n - length + 1, length))
    return w[:10] if which == "first10" else w


def plan(suite):
    """[(source, data, start, seed)], one customer seed per (file, window, repeat)."""
    out = []
    for si, (source, entries) in enumerate(SUITES[suite].items()):
        for fi, (data, which, reps) in enumerate(entries):
            if not (ROOT / data).is_file():
                print(f"  (skipping missing {data})")
                continue
            for wi, start in enumerate(windows(data, which)):
                for r in range(reps):
                    out.append((source, data, start, 100000 * (si + 1) + 1000 * fi + 10 * wi + r + 1))
    return out


# --------------------------------------------------------------------------- scoring
def block_boot(sessions, teams, n_boot, rng, P):
    groups = defaultdict(list)
    for s in sessions:
        groups[s["_win"]].append(s)
    keys = list(groups)
    first, pts = defaultdict(int), defaultdict(list)
    for _ in range(n_boot):
        samp = [s for k in (rng.choice(keys) for _ in keys) for s in groups[k]]
        r = round_points(samp, teams, P)
        top = max(r[t]["total"] for t in teams)
        winners = [t for t in teams if r[t]["total"] >= top - 1e-9]
        for t in winners:                          # a tie for first is shared
            first[t] += 1.0 / len(winners)
        for t in teams:
            pts[t].append(r[t]["total"])
    return first, pts


def gate_risk(sessions, team, k, rng, n=4000):
    """P(average PnL <= 0) for a round of k sessions drawn from k different windows."""
    groups = defaultdict(list)
    for s in sessions:
        groups[s["_win"]].append(s[team]["pnl"])
    keys = list(groups)
    bad = 0
    for _ in range(n):
        ks = rng.sample(keys, k) if len(keys) >= k else [rng.choice(keys) for _ in range(k)]
        bad += sum(rng.choice(groups[x]) for x in ks) <= 0
    return bad / n


def report(mode, sessions_by_load, teams, bad, args, wall):
    P = args.P
    rng = random.Random(0)
    L = [f"# Robust {mode} ranking\n"]
    desc = ("each bot alone vs the kit's 2 example dealers (U(0.03, 0.20) markups), identical sessions for every bot"
            if mode == "demo" else f"all {len(teams)} bots in the same sessions, seats rotated")
    L.append(f"{desc}. N = {len(teams)} ranked bots, P = {P:.0f}, suite `{args.suite}`, "
             f"{'strict kit failure rules' if not args.lenient else 'lenient (errors counted only)'}, "
             f"{wall / 60:.0f} min.\n")
    if bad:
        L.append("**Could not load (score nothing):** " + "; ".join(f"{n} ({p}): {e}" for n, p, e in bad) + "\n")
    summary = defaultdict(dict)
    for load, sessions in sessions_by_load.items():
        full = round_points(sessions, teams, P)
        first, pts = block_boot(sessions, teams, args.boot, rng, P)
        by_src = defaultdict(list)
        for s in sessions:
            by_src[s["_src"]].append(s)
        src_rank = {}
        for src, ss in by_src.items():
            r = round_points(ss, teams, P)
            order = sorted(teams, key=lambda t: -r[t]["total"])
            src_rank[src] = {t: order.index(t) + 1 for t in teams}
        srcs = list(by_src)
        L.append(f"\n## {load} RFQs per interval: {len(sessions)} sessions "
                 f"({', '.join(f'{s} {len(by_src[s])}' for s in srcs)})\n")
        L.append("| # | Bot | Points | A / B / C | avg PnL ± SE | % sessions > 0 | orders/session | notional/session | "
                 "fees | exp. points (5–95%) | P(1st) | P(avg ≤ 0): 10 / 20 sessions | rank by source ("
                 + " / ".join(srcs) + ") | stopped / errors / max ms |")
        L.append("|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|")
        order = sorted(teams, key=lambda t: -full[t]["total"])
        for i, t in enumerate(order, 1):
            f, q = full[t], sorted(pts[t])
            groups = defaultdict(list)
            for s in sessions:
                groups[s["_win"]].append(s[t]["pnl"])
            wm = [st.mean(v) for v in groups.values()]
            se = st.stdev(wm) / len(wm) ** 0.5 if len(wm) > 1 else 0.0
            pnl = [s[t]["pnl"] for s in sessions]
            g10, g20 = gate_risk(sessions, t, 10, rng), gate_risk(sessions, t, 20, rng)
            stopped = sum(1 for s in sessions if s[t]["stopped"])
            errs = sum(s[t]["errors"] for s in sessions)
            mx = max(s[t]["max_ms"] for s in sessions)
            L.append(f"| {i} | {t} | **{f['total']:.0f}** | {f['A']:.0f} / {f['B']:.0f} / {f['C']:.0f} | "
                     f"{f['avg_pnl']:+.2f} ± {se:.2f} | {100 * sum(x > 0 for x in pnl) / len(pnl):.0f} | "
                     f"{f['orders']:.1f} | {f['notional']:,.0f} | {st.mean(s[t]['fees'] for s in sessions):.2f} | "
                     f"{st.mean(q):.0f} ({q[int(.05 * len(q))]:.0f}–{q[int(.95 * len(q))]:.0f}) | "
                     f"{100 * first[t] / args.boot:.0f}% | {100 * g10:.0f}% / {100 * g20:.0f}% | "
                     + " / ".join(str(src_rank[s][t]) for s in srcs) + f" | {stopped} / {errs} / {mx:.0f} |")
            summary[t][load] = (st.mean(q), first[t] / args.boot, g10, f["total"])
    loads = list(sessions_by_load)
    L.append("\n## Overall (mean expected points across loads)\n")
    L.append("| # | Bot | " + " | ".join(f"exp. points @{l}" for l in loads) +
             " | **mean** | P(1st) " + " / ".join(f"@{l}" for l in loads) + " | worst P(avg ≤ 0), 10 sessions |")
    L.append("|---|---|" + "---:|" * (len(loads) + 3))
    for i, t in enumerate(sorted(teams, key=lambda t: -st.mean(summary[t][l][0] for l in loads)), 1):
        L.append(f"| {i} | {t} | " + " | ".join(f"{summary[t][l][0]:.0f}" for l in loads) +
                 f" | **{st.mean(summary[t][l][0] for l in loads):.0f}** | " +
                 " / ".join(f"{100 * summary[t][l][1]:.0f}%" for l in loads) +
                 f" | {100 * max(summary[t][l][2] for l in loads):.0f}% |")
    L.append("\nPoints: the official formula applied to all sessions of that load as one round. Expected points and "
             "P(1st): block bootstrap over price windows. P(avg ≤ 0): chance that a round of 10 / 20 sessions from "
             "different windows averages ≤ 0 (zero points). Rank by source: the same scoring on each source alone.")
    return "\n".join(L) + "\n"


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["demo", "arena"])
    ap.add_argument("--bots", default="auto")
    ap.add_argument("--exclude", default="", help="comma-separated bot names to leave out")
    ap.add_argument("--suite", default="standard", choices=list(SUITES))
    ap.add_argument("--loads", default="3,36")
    ap.add_argument("--intervals", type=int, default=12)
    ap.add_argument("--P", type=float, default=100.0)
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--lenient", action="store_true", help="count errors instead of shutting the bot down")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    out = Path(a.out or f"eval/out/robust_{a.mode}")
    out.parent.mkdir(parents=True, exist_ok=True)

    excl = set(filter(None, a.exclude.split(",")))
    bots, bad = preflight([b for b in parse_bots(a.bots) if b[0] not in excl])
    teams = [b[0] for b in bots]
    pl = plan(a.suite)
    loads = [int(x) for x in a.loads.split(",")]
    print(f"{a.mode}: {len(teams)} bots, {len(pl)} sessions per load, loads {loads}"
          + (f", {len(bad)} failed to load" if bad else ""), flush=True)
    t0 = time.time()
    sessions_by_load = {}
    for load in loads:
        if a.mode == "arena":
            parts = [(n, p, prm, True) for n, p, prm in bots]
            jobs = [(parts, d, s, sd, load, a.intervals, not a.lenient) for _, d, s, sd in pl]
            keys = [(src, d, s, sd, None) for src, d, s, sd in pl]
        else:
            jobs, keys = [], []
            for n, p, prm in bots:
                parts = [(n, p, prm, True), (EXAMPLE, EXAMPLE, {"edge_range": [0.03, 0.20]}, False),
                         (EXAMPLE + "#2", EXAMPLE, {"edge_range": [0.03, 0.20]}, False)]
                for src, d, s, sd in pl:
                    jobs.append((parts, d, s, sd, load, a.intervals, not a.lenient))
                    keys.append((src, d, s, sd, n))
        t1 = time.time()
        with Pool(a.jobs) as pool:
            res = []
            for i, r in enumerate(pool.imap(run_session, jobs, chunksize=2), 1):
                res.append(r)
                if i % max(1, len(jobs) // 10) == 0:
                    print(f"  {load} RFQs: {i}/{len(jobs)} sessions, {time.time() - t1:.0f} s", flush=True)
        merged = {}
        for (src, d, s, sd, n), r in zip(keys, res):
            k = (src, d, s, sd)
            m = merged.setdefault(k, {"_src": src, "_win": f"{d}:{s}", "_seed": sd})
            m.update(r)
        sessions_by_load[load] = list(merged.values())
        Path(f"{out}.rfq{load}.json").write_text(json.dumps({"teams": teams, "sessions": sessions_by_load[load]}))
    md = report(a.mode, sessions_by_load, teams, bad, a, time.time() - t0)
    Path(f"{out}.md").write_text(md)
    print(md)
    print(f"report: {out}.md")


if __name__ == "__main__":
    main()
