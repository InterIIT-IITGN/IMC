"""Round evaluation: the one test to decide which bot to submit.

It mirrors how a round is run and scored (IMC_TRADING.pdf):
  * every candidate trades in the SAME sessions, together with stand-ins for other teams (one crowded field,
    seats rotated each session), because all teams' dealers receive the same RFQs simultaneously;
  * several RFQ loads (the live count per interval is not announced: 3 in small rounds, 50+ in large ones);
  * price paths nobody tuned on: fresh windows from the fitted model (data/synth_*.csv, 40 windows per file,
    a different customer seed for every window and repeat);
  * the official score: average PnL rank (P), summed customer notional rank (P/2), summed orders rank (P/2),
    ((N - r)/N)^2 with ties sharing, zero points if average PnL <= 0; bootstrapped to P(1st) and P(avg <= 0).
It uses the kit's own engine without the clock (the same matching code as the live exchange, ~100x faster).
Spot-check the winner live with eval/web_arena.py --interval 5 for crashes and timeouts.

    python eval/round_eval.py --bots "mine=strategies/x.py;other=strategies/y.py" --loads 3,36 \
        --data data/synth_base.csv --repeats 3 --out eval/out/round_eval.md
Field stand-ins default to the team's other bots in eval/real_field.txt; pass --field "" for none.
"""
import argparse
import json
import os
import random
import statistics as st
import sys
import time
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
from eval.league import session            # noqa: E402
from round_score import round_points       # noqa: E402


def parse_bots(text):
    out = []
    for part in filter(None, (text.split(";") if ";" in text else text.split(","))):
        name, path = part.split("=", 1)
        path, _, prm = path.partition("|")
        out.append((name.strip(), path.strip(), json.loads(prm) if prm else {}))
    return out


def windows(data, length=124):
    rows = sum(1 for _ in open(data)) - 1
    return list(range(0, rows - length + 1, length))


def bootstrap(sessions, teams, P, n_boot, rng):
    """Block bootstrap: resample price windows (all repeats of a window together), since the path drives PnL."""
    first, neg, pts = defaultdict(int), defaultdict(int), defaultdict(list)
    groups = defaultdict(list)
    for s in sessions:
        groups[s["_win"]].append(s)
    keys = list(groups)
    for _ in range(n_boot):
        samp = [s for k in (rng.choice(keys) for _ in keys) for s in groups[k]]
        r = round_points(samp, teams, P)
        first[max(teams, key=lambda t: r[t]["total"])] += 1
        for t in teams:
            pts[t].append(r[t]["total"])
            neg[t] += r[t]["avg_pnl"] <= 0
    return first, neg, pts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bots", required=True, help='candidates: "name=path[|json params];..."')
    ap.add_argument("--field", default=str(ROOT / "eval" / "real_field.txt"),
                    help="file (or inline list) of stand-in dealers; candidates with the same name are skipped")
    ap.add_argument("--loads", default="3,36")
    ap.add_argument("--data", default="data/synth_base.csv", help="comma-separated price files (fresh paths)")
    ap.add_argument("--rules", default="demo/demo_settlement_rules.csv")
    ap.add_argument("--repeats", type=int, default=3, help="customer seeds per price window")
    ap.add_argument("--intervals", type=int, default=12)
    ap.add_argument("--P", type=float, default=100.0)
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--out", default="eval/out/round_eval.md")
    a = ap.parse_args()

    cands = parse_bots(a.bots)
    field = []
    if a.field:
        text = Path(a.field).read_text().strip() if Path(a.field).is_file() else a.field
        names = {c[0] for c in cands}
        paths = {c[1] for c in cands}
        field = [f for f in parse_bots(text) if f[0] not in names and f[1] not in paths]
        missing = [f[1] for f in field if not (ROOT / f[1]).is_file()]
        if missing:
            print("  (field files not found, skipped: " + ", ".join(missing) + ")")
        field = [f for f in field if (ROOT / f[1]).is_file()]
    bots = cands + field
    teams = [b[0] for b in bots]
    lines = [f"# Round evaluation\n",
             f"{len(cands)} candidates + {len(field)} stand-ins = N {len(teams)} dealers in every session; "
             f"P = {a.P:.0f}; data {a.data}; {a.repeats} customer seeds per window; {a.intervals} intervals.\n"]
    summary = defaultdict(dict)
    rng = random.Random(0)
    for load in [int(x) for x in a.loads.split(",")]:
        jobs, wins = [], []
        for fi, data in enumerate(a.data.split(",")):
            for wi, start in enumerate(windows(data)):
                for r in range(a.repeats):
                    seed = 1000 * (fi + 1) + 10 * wi + r + 1
                    jobs.append((bots, data, a.rules, start, seed, load, a.intervals, []))
                    wins.append(f"{fi}:{start}")
        t0 = time.time()
        with Pool(os.cpu_count() or 2) as pool:
            res = pool.map(session, jobs, chunksize=1)
        sessions = [{n: {"pnl": v["pnl"], "cust": v["fills"], "notional": v["notional"], "fees": v["fees"],
                         "errors": v["errors"]} for n, v in r.items()} for r in res]
        for s_, w in zip(sessions, wins):
            s_["_win"] = w
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).with_suffix(f".rfq{load}.json").write_text(json.dumps({"sessions": sessions}))
        full = round_points(sessions, teams, a.P)
        first, neg, pts = bootstrap(sessions, teams, a.P, a.boot, rng)
        lines.append(f"\n## {load} RFQs per interval ({len(sessions)} sessions, {time.time() - t0:.0f} s)\n")
        lines.append("| # | Bot | Points | A / B / C | avg PnL ± SE | % sessions > 0 | orders | notional | fees | "
                     "expected pts (5–95%) | P(1st) | P(avg ≤ 0) | errors |")
        lines.append("|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for i, t in enumerate(sorted(teams, key=lambda t: -full[t]["total"]), 1):
            f, q = full[t], sorted(pts[t])
            pnl = [s[t]["pnl"] for s in sessions]
            se = st.pstdev(pnl) / len(pnl) ** 0.5
            mark = "**" if t in {c[0] for c in cands} else ""
            lines.append(
                f"| {i} | {mark}{t}{mark} | {f['total']:.0f} | {f['A']:.0f} / {f['B']:.0f} / {f['C']:.0f} | "
                f"{f['avg_pnl']:+.2f} ± {se:.2f} | {100 * sum(x > 0 for x in pnl) / len(pnl):.0f} | "
                f"{f['orders']:.1f} | {f['notional']:,.0f} | {st.mean(s[t]['fees'] for s in sessions):.2f} | "
                f"{st.mean(q):.0f} ({q[int(.05 * len(q))]:.0f}–{q[int(.95 * len(q))]:.0f}) | "
                f"{100 * first[t] / a.boot:.0f}% | {100 * neg[t] / a.boot:.0f}% | "
                f"{sum(s[t]['errors'] for s in sessions)} |")
            summary[t][load] = (st.mean(q), first[t] / a.boot, neg[t] / a.boot)
        print("\n".join(lines[-len(teams) - 3:]), flush=True)
    loads = [int(x) for x in a.loads.split(",")]
    lines.append("\n## Across loads (decide here)\n")
    lines.append("| Bot | " + " | ".join(f"exp. pts @{l}" for l in loads) + " | mean exp. pts | worst P(avg ≤ 0) |")
    lines.append("|---|" + "---:|" * (len(loads) + 2))
    for t in sorted(teams, key=lambda t: -st.mean(summary[t][l][0] for l in loads)):
        lines.append(f"| {t} | " + " | ".join(f"{summary[t][l][0]:.0f}" for l in loads) +
                     f" | **{st.mean(summary[t][l][0] for l in loads):.0f}** | "
                     f"{100 * max(summary[t][l][2] for l in loads):.0f}% |")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(lines) + "\n")
    print("\n".join(lines[-len(teams) - 3:]))
    print(f"\nreport: {a.out}")


if __name__ == "__main__":
    main()
