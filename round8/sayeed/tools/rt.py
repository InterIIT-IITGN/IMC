"""Real-time demos side by side: python rt.py INTERVALS name=bot|opp[|bot params json] ...   then prints per-dealer results.
bot / opp are short names in BOTS. Outputs: round8/sayeed/tools/out/rt_{name}/
"""
import collections
import csv
import json
import os
import subprocess
import sys
from pathlib import Path

SP = Path(__file__).parent / "out"
SP.mkdir(exist_ok=True)
ROOT = str(Path(__file__).resolve().parents[3])
BOTS = {"v3": "round8/final_submission/3089_round8.py", "fade": "round8/sayeed/sayeed_r8.py"}
n_int = sys.argv[1]
env = dict(os.environ, OPENBLAS_NUM_THREADS="1", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
procs = []
for j, a in enumerate(sys.argv[2:]):
    name, spec = a.split("=", 1)
    parts = spec.split("|")
    out = SP / f"rt_{name}"
    cmd = [sys.executable, "r8/r8_demo.py", "--bot", BOTS.get(parts[0], parts[0]), "--opponent", BOTS.get(parts[1], parts[1]),
           "--intervals", n_int, "--skip-check", "--port", str(8950 + 7 * j), "--output", str(out)]
    PRE = {"t1k5": '{"gap_ticks": [1, 1], "gap_k": 0.5}', "t1_3": '{"gap_ticks": [1, 3]}', "t1": '{"gap_ticks": [1, 1]}',
           "t1_6": '{"gap_ticks": [1, 6]}', "t2k5": '{"gap_ticks": [2, 2], "gap_k": 0.5}'}
    if len(parts) > 2 and parts[2]:
        cmd += ["--params", PRE[parts[2]]]
    if len(parts) > 4 and parts[4]:
        cmd += ["--seed", parts[4], "--start-row", str(300 * int(parts[4]))]
    if len(parts) > 3 and parts[3]:
        cmd += ["--opponent-params", PRE[parts[3]]]
    procs.append((name, parts, out, subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=open(SP / f"rt_{name}.log", "w"), stderr=subprocess.STDOUT)))
for name, parts, out, p in procs:
    p.wait()
    try:
        r = json.loads((out / "results.json").read_text())["results"]
    except Exception as e:
        print(name, "no results", e); continue
    first = collections.Counter(); seen = set()
    for t in csv.DictReader(open(out / "trades.csv")):
        if not t["customer_id"] and t["interval_id"] not in seen:
            seen.add(t["interval_id"]); first[t["dealer_id"]] += 1
    lab = {"dealer_1": parts[0] + " (bot)", "dealer_4": parts[1] + " (opp)"}
    print(f"== {name}")
    for d in ("dealer_1", "dealer_4"):
        x = r[d]
        print(f"  {lab[d]:12s} pnl {x['pnl']:9.0f} cust {x['customer_trades']:5d} notl {x['customer_notional'] / 1e6:5.2f}M exch {x['exchange_trades']:6d} "
              f"exnotl {x['exchange_notional'] / 1e6:6.2f}M fees {x['fees_paid']:6.0f} pen {x['penalties_paid']:5.0f} brch {x['breach_count']} first-in-interval {first[d]}")
    tail = (SP / f"rt_{name}.log").read_text(errors="replace").splitlines()
    for line in tail:
        if "rejected" in line or "late" in line:
            print("   ", line.strip())
