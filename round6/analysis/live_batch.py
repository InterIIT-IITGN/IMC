"""Batch of organisers' demo sessions (real runner + real engine) under live-like CPU contention.

Each job runs `r6/r6_demo.py` with our candidate as dealer_1 against a fixed set of opponents, the whole process tree
pinned to its own pair of logical CPUs (7 bots + the exchange on 2 CPUs is ~0.25 CPU per process, close to the live
~23 bots on 6 vCPUs), numpy single-threaded as live. Jobs run in parallel, one per CPU pair.

    python round6/analysis/live_batch.py --python VENV_PY --out DIR --intervals 40 \
        --cand A=round6/strategies/kalp_r6_balanced_hf.py --cand 'B=round6/strategies/kalp_r6_alpha_hf.py:{"share_target":0.15}' \
        --starts 0 1200

Prints per job: our PnL and rank, and every dealer's (PnL, customer fills).
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OPP = ["round6/strategies/kalp_r6_alpha_hf.py", "round6/strategies/kalp_r6_alpha.py", "round6/strategies/kalp_r6_volume.py",
       "round6/strategies/kalp_r6_flow.py", "round6/strategies/kalp_r6_core.py", "r6/r6_participant.py"]


def launch(py, cand, params, start, out, port, mask, intervals, seed, opp=None):
    env = dict(os.environ, PYTHONUTF8="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
               NUMEXPR_NUM_THREADS="1", VECLIB_MAXIMUM_THREADS="1")
    args = [py, "r6/r6_demo.py", "--bot", cand, "--params", params, "--skip-check", "--opponents", "0",
            "--intervals", str(intervals), "--start-row", str(start), "--seed", str(seed), "--port", str(port),
            "--output", str(out)]
    for o in (opp or OPP):
        args += ["--opponent", o]
    log = open(str(out) + ".log", "w", encoding="utf-8")
    if os.name == "nt":
        cmd = ["cmd", "/c", "start", "", "/affinity", format(mask, "X"), "/wait", "/b"] + args
    else:
        cmd = ["taskset", format(mask, "x")] + args
    return subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT), log


def summary(out):
    res = json.loads((Path(out) / "results.json").read_text(encoding="utf-8"))
    r = res["results"]
    rank = sorted(r, key=lambda d: -r[d]["pnl"])
    me = r.get("dealer_1", {})
    return {"pnl": me.get("pnl"), "rank": rank.index("dealer_1") + 1 if "dealer_1" in rank else None,
            "fills": me.get("customer_trades"), "notional": me.get("customer_notional"),
            "field": {d: (round(r[d]["pnl"]), r[d]["customer_trades"]) for d in rank}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cand", action="append", required=True, help="NAME=path[:json params]")
    ap.add_argument("--starts", type=int, nargs="+", default=[0])
    ap.add_argument("--intervals", type=int, default=40)
    ap.add_argument("--parallel", type=int, default=6)
    ap.add_argument("--opp", action="append", help="opponent file (repeat; default: the fixed six)")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    jobs = []
    for c in a.cand:
        name, rest = c.split("=", 1)
        path, _, params = rest.partition(":")
        for s in a.starts:
            jobs.append((name, path, params or "{}", s))
    running, k = [], 0
    while jobs or running:
        while jobs and len(running) < a.parallel:
            name, path, params, s = jobs.pop(0)
            busy = {item[5] for item in running}
            slot = next(j for j in range(a.parallel) if j not in busy); k += 1
            o = out / f"{name}_s{s}"
            p, log = launch(a.python, path, params, s, o, 9100 + k, 0x3 << (2 * slot), a.intervals, 7, a.opp)
            running.append((p, log, name, s, o, slot))
        time.sleep(5)
        for item in list(running):
            if item[0].poll() is not None:
                item[1].close(); running.remove(item)
                try:
                    sm = summary(item[4])
                    print(f"{item[2]:10s} start {item[3]:5d}: pnl {sm['pnl']:+10.0f} rank {sm['rank']} fills {sm['fills']} "
                          f"notional {sm['notional']:,.0f} | {sm['field']}", flush=True)
                except Exception as exc:
                    print(f"{item[2]} start {item[3]}: FAILED ({exc}); see {item[4]}.log", flush=True)


if __name__ == "__main__":
    main()
