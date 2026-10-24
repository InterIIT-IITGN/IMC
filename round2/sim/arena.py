"""Round 2 tournament arena: many bots, scenario sweeps, leaderboards, head-to-head.

    # everything in a directory plus two bots, 8-bot heats, two rival fields x two customer mixes
    python round2/sim/arena.py round2/strategies/kalp_r2_v4.py --dir round2/candidates --mode heats \\
        --heat-size 8 --field medium,tight --toxic "clean;heavy" --sessions 60

    # all bots in one pit (same session, same RFQs), no rival field
    python round2/sim/arena.py botA.py botB.py 'botC.py:{"edge": 0.05}' --field none --mode pit

    # keep two recorded sessions per scenario and dump everything for the website
    python round2/sim/arena.py --dir round2/candidates --record 2 --dump out/arena.json

Modes
  pit    every bot plays every session together (plus the rival field unless the field is "none"), so
         they compete for the same RFQs. Practical up to ~12 bots.
  heats  each round the bots are shuffled (seeded) and split into balanced heats of about heat_size;
         every heat of a round plays the SAME prices and RFQs, and every bot plays exactly once per
         round. `sessions` is the number of rounds, i.e. sessions per bot. Use this for 20-40 bots.

Ranking: score = mean - 0.5 x sd. mean_rank is the average rank (1 = best, ties share the average
rank) among the bots in the same session; win_pct is the share of sessions a bot had the top PnL
(ties split). Percent columns are 0-100. Bots that raise or time out are stopped for that session
(positions stay open, as live) and counted in `stopped`; the arena carries on.

Python API: run_arena(...) below; the result is plain JSON (no NaN/inf, None instead).
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
import math
import os
from pathlib import Path
import random
import statistics as st
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from round2.sim.r2sim import FIELDS, run_session  # noqa: E402
from round2.sim.run import TOXIC  # noqa: E402
from round2.sim.points import score_round  # noqa: E402

REPLAY_ROWS = 1201 - 205
RISK = 0.5


# ----------------------------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------------------------
def clean(obj, nd=4):
    """JSON-safe copy: NaN/inf -> None, floats rounded, tuples -> lists, numpy-ish -> plain."""
    if isinstance(obj, float):
        return round(obj, nd) if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {str(k): clean(v, nd) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v, nd) for v in obj]
    if isinstance(obj, (str, int, bool)) or obj is None:
        return obj
    try:
        return clean(float(obj), nd)
    except (TypeError, ValueError):
        return str(obj)


def _src_name(src):
    return str(src) if isinstance(src, (str, Path)) else getattr(src, "__name__", repr(src))


def plan_heats(n_bots, seed0, rnd, heat_size, n_heats=None):
    """Balanced random partition of range(n_bots) for round `rnd` (deterministic in seed0 and rnd)."""
    idx = list(range(n_bots))
    k = n_heats or max(1, math.ceil(n_bots / max(2, heat_size)))
    k = min(k, n_bots)
    random.Random(f"heats-{seed0}-{rnd}").shuffle(idx)
    base, extra = divmod(n_bots, k)
    out, pos = [], 0
    for h in range(k):
        size = base + (1 if h < extra else 0)
        out.append(sorted(idx[pos:pos + size]))
        pos += size
    return out


def _percentile(sorted_vals, q):
    return sorted_vals[min(len(sorted_vals) - 1, int(q * len(sorted_vals)))]


def _row(label, recs):
    """One leaderboard row from a bot's per-session records."""
    n = len(recs)
    pnl = [r["pnl"] for r in recs]
    sp = sorted(pnl)
    mean = st.mean(pnl)
    sd = st.pstdev(pnl) if n > 1 else 0.0
    units = sum(r["units"] for r in recs)
    edge = sum(r["edge"] for r in recs)

    def m(key):
        return st.mean(r[key] for r in recs)
    return {"label": label, "mean": mean, "se": sd / math.sqrt(n) if n > 1 else 0.0, "sd": sd,
            "p5": _percentile(sp, 0.05), "losing_pct": 100.0 * sum(p < 0 for p in pnl) / n,
            "win_pct": 100.0 * m("win"), "mean_rank": m("rank"), "edge": m("edge"),
            "inventory": m("inv"), "exch": m("exch"), "penalties": m("pen"), "fees": m("fees"),
            "units": m("units"), "fills": m("fills"), "edge_per_unit": edge / units if units else None,
            "toxic_units": m("toxic_units"), "toxic_pnl": m("toxic_pnl"),
            "stopped": sum(1 for r in recs if r["stopped"]), "sessions": n, "score": mean - RISK * sd}


def _points(by_label, round_sessions):
    """Competition points per bot (problem statement, "Scoring mechanism"; round2/sim/points.py score_round).

    The bots are the N teams. A bot's sessions are cut into rounds of `round_sessions` (the live round has 100;
    fewer sessions = one round). Per round: average PnL, summed customer notional and summed orders filled are
    ranked, and the bot's points are averaged over the rounds. Returns {label: dict}."""
    labels = [l for l, recs in by_label.items() if recs]
    n_ses = min(len(by_label[l]) for l in labels)
    n_rounds = max(1, n_ses // max(1, round_sessions))
    size = n_ses // n_rounds
    acc = {l: {"points": [], "pts_pnl": [], "pts_vol": [], "pts_ord": [], "eligible": []} for l in labels}
    for k in range(n_rounds):
        table = {}
        for l in labels:
            chunk = by_label[l][k * size:(k + 1) * size]
            table[l] = (st.mean(r["pnl"] for r in chunk), sum(r["notional"] for r in chunk), sum(r["fills"] for r in chunk))
        res = score_round(table, len(labels))
        for l in labels:
            a = acc[l]
            a["points"].append(res[l]["total"]); a["pts_pnl"].append(res[l]["pnl"])
            a["pts_vol"].append(res[l]["vol"]); a["pts_ord"].append(res[l]["ord"])
            a["eligible"].append(100.0 if res[l]["eligible"] else 0.0)
    return {l: {k: st.mean(v) for k, v in a.items()} | {"rounds": n_rounds} for l, a in acc.items()}


def _leaderboard(by_label, pts=None):
    rows = [_row(label, recs) for label, recs in by_label.items() if recs]
    for r in rows:
        recs = by_label[r["label"]]
        r["orders"] = sum(x["fills"] for x in recs) / len(recs)
        r["notional"] = sum(x["notional"] for x in recs) / len(recs)
        if pts and r["label"] in pts:
            r.update(pts[r["label"]])
    rows.sort(key=lambda r: (-r.get("points", 0.0), -r["score"]))
    return clean(rows)


# ----------------------------------------------------------------------------------------------
# worker
# ----------------------------------------------------------------------------------------------
def _run_one(task):
    """Play one session. Returns per-bot stats (and a light recording when asked)."""
    idx, si, bots, kw, record = task
    try:
        res = run_session(bots, record=record, **kw)
    except Exception as exc:  # noqa: BLE001
        return {"idx": idx, "si": si, "error": repr(exc)}
    out = {"idx": idx, "si": si, "seed": kw["seed"], "labels": [b[0] for b in bots], "stats": {}}
    for label, d in res["dealers"].items():
        out["stats"][label] = {
            "pnl": d["pnl"], "edge": d["edge_fair"], "inv": d["inventory"], "exch": d["exch_pnl"],
            "pen": d["penalties"], "fees": d["fees"], "units": d["cust_units"], "fills": d["cust_trades"],
            "notional": d["cust_notional"],
            "toxic_units": d.get("toxic_units", 0.0), "toxic_pnl": d.get("toxic_pnl", 0.0),
            "stopped": bool(d["stopped"])}
    if record:
        ids = {f"dealer_{i + 1}": b[0] for i, b in enumerate(bots)}
        ids["field"] = "field"
        keep = ("interval_id", "price_version", "product_id", "side", "quantity", "price",
                "reference_price", "position_after", "order_id", "customer_id", "counterparty")
        trades = [{"label": ids.get(t["dealer_id"], t["dealer_id"]), **{k: t[k] for k in keep}}
                  for t in res["trades"]]
        out["recorded"] = {"trace": res["trace"], "trades": trades, "settle": res["meta"]["settle"]}
    return out


# ----------------------------------------------------------------------------------------------
# the arena
# ----------------------------------------------------------------------------------------------
def run_arena(bots, scenarios, sessions=60, seed0=1, source="synth", mode="pit", heat_size=8, heats=None,
              intervals=20, rfqs=50, limit_offset=(0.03, 0.30), field_mult=1.0, jobs=0, record=0,
              progress=None, round_sessions=100):
    """Run a tournament and return the leaderboard dict (see the module docstring and README).

    bots       [(label, path_or_class, params)]; labels must be unique. Classes only work with jobs=1.
    scenarios  [(field_name, toxic_name)]; field in r2sim.FIELDS, toxic_name in run.TOXIC.
    mode       "pit" or "heats"; for "heats", `heats` (int) overrides the number of heats per round,
               otherwise it is ceil(len(bots) / heat_size).
    sessions   sessions per bot (in pit mode, sessions per scenario).
    record     keep a light recording (prices, positions, pnl by tick, trades) of the first `record`
               sessions of each scenario (the first heat only, in heats mode).
    round_sessions  sessions per scored round for the points columns (default 100, as live)
    progress   callable(done, total), called in the calling process as sessions finish.
    """
    bots = [(str(l), s, dict(p or {})) for l, s, p in bots]
    labels = [b[0] for b in bots]
    if len(set(labels)) != len(labels):
        raise ValueError("bot labels must be unique")
    if len(bots) < 1:
        raise ValueError("no bots")
    if mode not in ("pit", "heats"):
        raise ValueError("mode must be 'pit' or 'heats'")
    scenarios = [(str(f), str(t)) for f, t in scenarios]
    for f, t in scenarios:
        if f not in FIELDS:
            raise ValueError(f"unknown field {f!r}; choose from {', '.join(FIELDS)}")
        if t not in TOXIC:
            raise ValueError(f"unknown customer mix {t!r}; choose from {', '.join(TOXIC)}")

    tasks = []
    idx = 0
    for si, (field, tname) in enumerate(scenarios):
        recorded_here = 0
        for rnd in range(sessions):
            seed = seed0 + rnd
            kw = dict(seed=seed, source=source, start_row=(seed * 97) % REPLAY_ROWS if source == "replay" else 0,
                      field=field, field_mult=field_mult, intervals=intervals, rfqs=rfqs,
                      limit_offset=tuple(limit_offset), toxic=TOXIC[tname])
            groups = [list(range(len(bots)))] if mode == "pit" else \
                plan_heats(len(bots), seed0, rnd, heat_size, heats)
            for gi, grp in enumerate(groups):
                rec = bool(record) and recorded_here < record and gi == 0
                recorded_here += 1 if rec else 0
                tasks.append((idx, si, [bots[i] for i in grp], kw, rec))
                idx += 1

    jobs = jobs or max(1, (os.cpu_count() or 2) - 1)
    results = [None] * len(tasks)
    if jobs <= 1 or len(tasks) <= 1:
        for n, t in enumerate(tasks, 1):
            results[t[0]] = _run_one(t)
            if progress:
                progress(n, len(tasks))
    else:
        with ProcessPoolExecutor(max_workers=jobs) as ex:
            futs = [ex.submit(_run_one, t) for t in tasks]
            for n, f in enumerate(as_completed(futs), 1):
                r = f.result()
                results[r["idx"]] = r
                if progress:
                    progress(n, len(tasks))

    errors = [r for r in results if "error" in r]
    ok = [r for r in results if "error" not in r]

    # per-session ranks, wins, per-scenario and overall collections
    per_scen = [{lab: [] for lab in labels} for _ in scenarios]
    overall = {lab: [] for lab in labels}
    pnl_lists = [{lab: [] for lab in labels} for _ in scenarios]
    h2h = {}                                           # (a, b) -> [wins, total]
    recorded = []
    for r in ok:
        stats = r["stats"]
        order = sorted(stats, key=lambda lab: -stats[lab]["pnl"])
        pn = {lab: stats[lab]["pnl"] for lab in stats}
        top = max(pn.values())
        n_top = sum(1 for v in pn.values() if v == top)
        for lab in stats:
            better = sum(1 for o in stats if pn[o] > pn[lab])
            ties = sum(1 for o in stats if pn[o] == pn[lab])        # includes itself
            rank = better + (ties + 1) / 2.0
            rec = {**stats[lab], "rank": rank, "win": (1.0 / n_top) if pn[lab] == top else 0.0}
            per_scen[r["si"]][lab].append(rec)
            overall[lab].append(rec)
            pnl_lists[r["si"]][lab].append(pn[lab])
        labs = list(stats)
        for a in labs:
            for b in labs:
                if a != b:
                    cell = h2h.setdefault((a, b), [0.0, 0])
                    cell[0] += 1.0 if pn[a] > pn[b] else (0.5 if pn[a] == pn[b] else 0.0)
                    cell[1] += 1
        if "recorded" in r:
            recorded.append({"scenario": list(scenarios[r["si"]]), "seed": r["seed"], "bots": r["labels"],
                             **r["recorded"]})

    head = {}
    for (a, b), (w, n) in h2h.items():
        head.setdefault(a, {})[b] = w / n

    pts_scen = [_points(per_scen[i], round_sessions) for i in range(len(scenarios))]
    pts_all = {l: {k: st.mean(p[l][k] for p in pts_scen if l in p) for k in pts_scen[0][l]}
               for l in labels if all(l in p for p in pts_scen)} if pts_scen and all(pts_scen) else None
    out = {
        "config": {"round_sessions": round_sessions, "bots": [{"label": l, "source": _src_name(s), "params": p} for l, s, p in bots],
                   "scenarios": [list(s) for s in scenarios], "sessions": sessions, "seed0": seed0,
                   "source": source, "mode": mode, "heat_size": heat_size, "heats": heats,
                   "intervals": intervals, "rfqs": rfqs, "limit_offset": list(limit_offset),
                   "field_mult": field_mult, "record": record, "tasks": len(tasks),
                   "failed_sessions": len(errors), "errors": [e["error"] for e in errors[:5]]},
        "scenarios": [{"field": f, "toxic": t, "leaderboard": _leaderboard(per_scen[i], pts_scen[i]),
                       "pnl": clean(pnl_lists[i], 3)} for i, (f, t) in enumerate(scenarios)],
        "overall": _leaderboard(overall, pts_all),
        "head_to_head": clean(head, 3),
        "recorded": clean(recorded, 4),
    }
    return out


# ----------------------------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------------------------
def parse_bot(spec):
    path, _, params = spec.partition(":{")
    params = json.loads("{" + params) if params else {}
    p = Path(path)
    if not p.is_file():
        raise SystemExit(f"bot file not found: {path}")
    label = p.stem + ("" if not params else " " + json.dumps(params, separators=(",", ":")))
    return label, str(p.resolve()), params


def dir_bots(folder):
    p = Path(folder)
    if not p.is_dir():
        raise SystemExit(f"not a directory: {folder}")
    return [(f.stem, str(f.resolve()), {}) for f in sorted(p.glob("*.py")) if not f.name.startswith("_")]


def _f(v, nd=1, w=8):
    return f"{'-':>{w}}" if v is None else f"{v:>{w}.{nd}f}"


def print_board(rows, top, title):
    print(f"\n{title}")
    print(f"{'#':>3} {'bot':<34}{'points':>7}{'elig%':>6}{'score':>8}{'mean':>8}{'+-se':>6}{'sd':>7}{'p5':>8}{'lose%':>6}{'win%':>6}"
          f"{'rank':>6}{'edge':>8}{'inv':>8}{'exch':>7}{'pen':>6}{'units':>7}{'e/u':>7}{'stop':>5}")
    for i, r in enumerate(rows[:top], 1):
        print(f"{i:>3} {r['label'][:33]:<34}{_f(r.get('points'), 1, 7)}{_f(r.get('eligible'), 0, 6)}{_f(r['score'])}{_f(r['mean'])}{_f(r['se'], 1, 6)}{_f(r['sd'], 1, 7)}"
              f"{_f(r['p5'])}{_f(r['losing_pct'], 0, 6)}{_f(r['win_pct'], 0, 6)}{_f(r['mean_rank'], 1, 6)}"
              f"{_f(r['edge'])}{_f(r['inventory'])}{_f(r['exch'], 1, 7)}{_f(r['penalties'], 1, 6)}"
              f"{_f(r['units'], 0, 7)}{_f(r['edge_per_unit'], 3, 7)}{r['stopped']:>5}")
    if len(rows) > top:
        print(f"    ... {len(rows) - top} more")


def print_h2h(res, n=6):
    rows = res["overall"][:n]
    if len(rows) < 2:
        return
    labs = [r["label"] for r in rows]
    print(f"\nhead-to-head, share of shared sessions where ROW beats COLUMN (top {len(labs)} by score)")
    print(f"{'':<26}" + "".join(f"{l[:9]:>10}" for l in labs))
    for a in labs:
        cells = "".join(f"{'-':>10}" if a == b or res['head_to_head'].get(a, {}).get(b) is None
                        else f"{res['head_to_head'][a][b]:>10.2f}" for b in labs)
        print(f"{a[:25]:<26}{cells}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bots", nargs="*", help="bot files, 'path:{json params}' allowed")
    ap.add_argument("--dir", action="append", default=[], help="add every *.py bot in a directory")
    ap.add_argument("--field", default="medium", help="rival field(s), comma list; 'none' = bots only")
    ap.add_argument("--toxic", default="clean", help="customer mix(es), separated by ';' (see run.TOXIC)")
    ap.add_argument("--mode", choices=["pit", "heats"], default="pit")
    ap.add_argument("--heat-size", type=int, default=8)
    ap.add_argument("--heats", type=int, default=None, help="heats per round (default: from heat size)")
    ap.add_argument("--sessions", type=int, default=60)
    ap.add_argument("--seed0", type=int, default=1)
    ap.add_argument("--source", default="synth", help="synth, replay or synth:<scenario> (uncertain, stress, calm, base)")
    ap.add_argument("--intervals", type=int, default=20)
    ap.add_argument("--rfqs", type=int, default=50)
    ap.add_argument("--field-mult", type=float, default=1.0)
    ap.add_argument("--record", type=int, default=0, help="record the first N sessions per scenario")
    ap.add_argument("--round-sessions", type=int, default=100, help="sessions per scored round (points columns)")
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--dump", default="", help="write the full result as JSON")
    ap.add_argument("--top", type=int, default=15)
    a = ap.parse_args()

    bots = [parse_bot(b) for b in a.bots]
    for d in a.dir:
        bots += dir_bots(d)
    seen, uniq = set(), []
    for b in bots:
        if b[0] not in seen:
            seen.add(b[0])
            uniq.append(b)
    bots = uniq
    if not bots:
        raise SystemExit("no bots given")
    scenarios = [(f, t) for f in a.field.split(",") for t in a.toxic.split(";")]

    def progress(done, total):
        if done == total or done % max(1, total // 20) == 0:
            print(f"\r  {done}/{total} sessions", end="", file=sys.stderr, flush=True)

    import time
    t0 = time.perf_counter()
    res = run_arena(bots, scenarios, sessions=a.sessions, seed0=a.seed0, source=a.source, mode=a.mode,
                    heat_size=a.heat_size, heats=a.heats, intervals=a.intervals, rfqs=a.rfqs,
                    field_mult=a.field_mult, jobs=a.jobs, round_sessions=a.round_sessions, record=a.record, progress=progress)
    dt = time.perf_counter() - t0
    print(file=sys.stderr)
    c = res["config"]
    print(f"{len(bots)} bots, {len(scenarios)} scenario(s), mode={a.mode}"
          + (f" (heat size ~{a.heat_size})" if a.mode == "heats" else "")
          + f", {a.sessions} sessions per bot, source={a.source}; {c['tasks']} sessions in {dt:.1f} s")
    if c["failed_sessions"]:
        print(f"! {c['failed_sessions']} sessions failed, e.g. {c['errors'][0]}")
    print_board(res["overall"], a.top, "OVERALL (all scenarios)  sorted by competition points; score = mean - 0.5 x sd")
    if len(scenarios) > 1:
        for s in res["scenarios"]:
            print_board(s["leaderboard"], a.top, f"[field {s['field']} | customers {s['toxic']}]")
    print_h2h(res)
    if a.dump:
        Path(a.dump).parent.mkdir(parents=True, exist_ok=True)
        with open(a.dump, "w") as f:
            json.dump(res, f)
        print(f"\nsaved {a.dump}")


if __name__ == "__main__":
    main()
