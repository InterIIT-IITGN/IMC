"""Arena on the OFFICIAL demo engine (r6/r6_demo.py): all bots trade the same real-time session (real impact, limits,
customers judging against fair, the history's own events), over several history windows and seeds in parallel.

    python -m round6.sim.demo_arena --bots round6/strategies/a.py,round6/strategies/b.py --starts 0,1000,1900 \
        --seeds 42 --intervals 100 --out round6/results/demo_arena/run1

Per bot: PnL to settlement, customer orders and notional, and markouts of every fill to the replayed fair price
1 and 5 intervals after the fill's interval (customer flow by customer type, exchange trades), which do not depend on
where the session happens to end. The bot listed first is dealer_1; the rest are --opponent files.
"""
import argparse
import collections
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SMART = {"UU9Y", "FR3J", "CJ2K"}
DUMB = {"CE3M", "TJ3G", "TN8B"}


def load_history(path=None):
    rows = list(csv.DictReader(open(path or ROOT / "r6" / "r6_data.csv", newline="")))
    cols = [c for c in rows[0] if c.startswith("A")]
    return {c: j for j, c in enumerate(cols)}, np.array([[float(r[c]) for c in cols] for r in rows])


def launch(bots, start, seed, intervals, port, outdir, interval_s=5.0, synth=None):
    out = Path(outdir) / f"s{start}_seed{seed}"
    out.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(ROOT / "r6" / "r6_demo.py"), "--bot", bots[0], "--opponents", "0", "--intervals",
           str(intervals), "--interval", str(interval_s), "--start-row", str(start), "--seed", str(seed), "--port", str(port), "--skip-check",
           "--output", str(out / "run")]
    for b in bots[1:]:
        cmd += ["--opponent", b]
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "OPENBLAS_NUM_THREADS": "1",
           "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
    if synth:
        env.update({"RFQ_DEMO_DATA": str(Path(synth) / "data.csv"), "RFQ_DEMO_RFQ_HISTORY": str(Path(synth) / "rfqs.csv"),
                    "RFQ_DEMO_EVENTS": str(Path(synth) / "events.csv")})
    log = open(out / "demo.txt", "w", encoding="utf-8")
    return subprocess.Popen(cmd, cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT, env=env), out


def labels(out, bots):
    """dealer id -> bot file name, from the demo's 'All dealers' table."""
    txt = (out / "demo.txt").read_text(encoding="utf-8", errors="replace")
    lab = {"dealer_1": Path(bots[0]).name}
    for line in txt.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].startswith("dealer_") and parts[1].endswith(".py"):
            lab[parts[0]] = parts[1]
    return lab, txt


def score(out, bots, start, ix, P):
    res = json.load(open(out / "run" / "results.json"))
    S = res["prices"]
    lab, txt = labels(out, bots)
    late = {}
    stats = collections.defaultdict(lambda: collections.defaultdict(float))
    for t in csv.DictReader(open(out / "run" / "trades.csv", newline="")):
        d = t["dealer_id"]
        sg = 1 if t["side"] == "BUY" else -1
        q = float(t["quantity"]); p = float(t["price"]); fee = float(t["fee"] or 0.0)
        k = int(t["interval_id"]); j = ix[t["product_id"]]
        a = stats[d]
        a["pnl_settle"] += sg * q * (S[t["product_id"]] - p) - fee
        if t["counterparty"] == "customer":
            c = t["customer_id"]
            typ = "smart" if c in SMART else "dumb" if c in DUMB else "neutral"
            a["orders"] += 1; a["notional"] += q * p
            for H in (1, 5):
                r = min(start + 10 * k + 10 * H - 1, len(P) - 1)
                a[f"m{H}_{typ}"] += sg * q * (P[r, j] - p)
                a[f"m{H}_cust"] += sg * q * (P[r, j] - p)
        else:
            for H in (1, 5):
                r = min(start + 10 * k + 10 * H - 1, len(P) - 1)
                a[f"m{H}_exch"] += sg * q * (P[r, j] - p) - fee
            a["fees"] += fee
    final = {}
    for d, r in res["results"].items():
        final[d] = float(r.get("pnl", float("nan")))
    for line in txt.splitlines():
        if "late messages" in line:
            late["dealer_1"] = line.strip()
    return {lab.get(d, d): {**dict(stats[d]), "pnl": final.get(d, float("nan"))} for d in set(stats) | set(final)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bots", required=True, help="comma-separated bot files (first = dealer_1)")
    ap.add_argument("--starts", default="0,1000,1900")
    ap.add_argument("--seeds", default="42")
    ap.add_argument("--intervals", type=int, default=100)
    ap.add_argument("--interval-s", type=float, default=3.0)
    ap.add_argument("--synth-dirs", default="", help="comma-separated synthetic data dirs (export_synth); default = real history")
    ap.add_argument("--batch", type=int, default=3, help="sessions run in parallel")
    ap.add_argument("--port0", type=int, default=8800)
    ap.add_argument("--out", default="round6/results/demo_arena/run")
    a = ap.parse_args()
    bots = a.bots.split(",")
    sources = [d for d in a.synth_dirs.split(",") if d] or [None]
    tasks = [(src, s, seed) for src in sources for s in [int(x) for x in a.starts.split(",")]
             for seed in [int(x) for x in a.seeds.split(",")]]
    t0 = time.time()
    allres = []
    port = a.port0
    for i in range(0, len(tasks), a.batch):
        jobs = []
        for src, s, seed in tasks[i:i + a.batch]:
            tag = Path(src).name if src else "real"
            pr, out = launch(bots, s, seed, a.intervals, port, ROOT / a.out / tag, a.interval_s, src)
            jobs.append((src, s, seed, pr, out)); port += 1
        for src, s, seed, pr, out in jobs:
            pr.wait()
            try:
                ix, P = load_history(Path(src) / "data.csv" if src else None)
                allres.append((f"{Path(src).name if src else 'real'}:{s}", seed, score(out, bots, s, ix, P)))
            except Exception as exc:
                print(f"{src} start {s} seed {seed}: no results ({exc!r}); see {out / 'demo.txt'}")
        print(f"  batch {i // a.batch + 1}/{-(-len(tasks) // a.batch)} done ({time.time() - t0:.0f}s)", flush=True)
    print(f"\n{len(allres)} official demo sessions x {a.intervals} intervals ({time.time() - t0:.0f}s)")
    names = sorted({n for _, _, r in allres for n in r})
    keys = ["pnl", "orders", "notional", "m5_cust", "m5_smart", "m5_dumb", "m5_neutral", "m5_exch", "m1_cust", "m1_exch", "fees"]
    print(f"{'bot':<28}" + "".join(f"{k:>11}" for k in keys))
    summary = {}
    for n in names:
        rows = [r[n] for _, _, r in allres if n in r]
        m = {k: float(np.mean([x.get(k, 0.0) for x in rows])) for k in keys}
        summary[n] = {"mean": m, "per_session": [{k: x.get(k, 0.0) for k in keys} for x in rows]}
        print(f"{n:<28}" + "".join(f"{m[k]:>11,.0f}" for k in keys))
    print("\nper session PnL:")
    for s, seed, r in allres:
        print(f"  {s:>14} seed {seed}: " + "  ".join(f"{n[:18]}={r[n]['pnl']:,.0f}" for n in names if n in r))
    json.dump(summary, open(ROOT / a.out / "summary.json", "w"), indent=1)


if __name__ == "__main__":
    main()
