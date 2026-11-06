"""Run one bot alone in synthetic sessions and report stop reasons and callback times.

    python round5/hem/sim/timing.py BOT [--sessions 3] [--intervals 100]
"""
import argparse
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from round5.hem.sim import r5sim as S  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("bot")
ap.add_argument("--sessions", type=int, default=3)
ap.add_argument("--intervals", type=int, default=100)
ap.add_argument("--seed0", type=int, default=1)
ap.add_argument("--params", default="{}")
a = ap.parse_args()
import json
for s in range(a.seed0, a.seed0 + a.sessions):
    t = time.time()
    r = S.run_session([("bot", a.bot, json.loads(a.params))], seed=s, intervals=a.intervals)
    row = r["dealers"]["bot"] if "dealers" in r else r
    keys = ("pnl", "stopped", "slow", "orders", "notional", "fees", "penalties", "exch_trades")
    print(f"seed {s} ({time.time() - t:.0f}s):", {k: row.get(k) for k in keys if k in row} if isinstance(row, dict) else str(row)[:500])
