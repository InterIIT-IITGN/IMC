"""Real-time race through the organisers' own exchange and runner (rfq.exchange + rfq.runner, the processes r7/r7_demo.py starts),
four teammate bots in ONE session, seats balanced.

    python round7/perf/rt_race.py --blocks 24 --parallel 4 --out round7/results/rt_race        (96 sessions, ~4 h)
    python round7/perf/rt_race.py --report round7/results/rt_race
    python round7/perf/rt_race.py --blocks 1 --intervals 6 --interval 1.0 --out OUT              (smoke test)

Why a launcher of our own: rfq.exchange publishes every event to the dealers in CONNECTION order (`peers` dict), so the seat is
the connection order. r7_demo.py starts all dealers at once, which leaves the order to a start-up race. Here the dealers are
started one by one with a pause, so seat k = k-th to connect = dealer_k.

Design: a block = one (price window, RFQ seed). The block is played 4 times with the 4 bots in cyclic rotations of one random
order, so every bot sits in every seat once per block (a Latin square): differences between bots within a block are paired and
seat-balanced. Sessions of a block run at the same time (--parallel 4), so they see the same machine load.

Per session and bot: PnL, customer orders, customer notional, exchange notional, penalties, late messages, the share of
intervals in which the bot's first exchange trade was the earliest ("first to the exchange") and its median lag behind the
first, in ms (trades.csv time_utc).
"""
import argparse
import json
import os
import random
import sqlite3
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BOTS = {"kalp_fast": "round7/strategies/kalp_harsh_r7_fast.py",
        "bhavay": "round7/team_bots/bhavay_r7.py",
        "akshit": "round7/team_bots/akshit_claude_r7.py",
        "sayeed_new": "round7/team_bots/sayeed_r7_new.py"}
BOTS_ALL = {**BOTS, "kalp_r7": "round7/strategies/kalp_r7_final.py",             # Kalp's original R7 final (F1 flow budget)
            "kalp_sayeed": "round7/strategies/kalp_sayeed_r7.py"}                 # Sayeed's old bot + Kalp's live engineering
DATA_BLOCKS = None    # --data-blocks: which exported blockNN to use for logical blocks 0, 1, ...
WINDOWS = [0, 500, 1000, 1500, 1980]          # --start-row of the replayed price rows (1014 rows needed, 3001 in the history)
SEED0 = 5000
STAGGER_S = 2.0


def schedule(n_blocks):
    """Blocks of len(BOTS) sessions: cyclic rotations of one random order, so every bot sits in every seat once per block."""
    rng = random.Random(1)
    out = []
    for b in range(n_blocks):
        base = list(BOTS)
        rng.shuffle(base)
        db = DATA_BLOCKS[b] if DATA_BLOCKS else b
        for r in range(len(base)):
            out.append(dict(block=b, data_block=db, rot=r, order=base[r:] + base[:r], start_row=WINDOWS[b % len(WINDOWS)], seed=SEED0 + db))
    return out


DATA_ROOT = None      # --data-root: per-block exported sessions (export_synth400.py) instead of the real history


def run_session(i, s, out, intervals, interval_s):
    d = out / f"s{i:03d}"
    if (d / "metrics.json").is_file():
        return
    d.mkdir(parents=True, exist_ok=True)
    port = 9100 + i
    n = len(s["order"])
    data_file = str(ROOT / "r7" / "r7_data.csv")
    extra = {}
    if DATA_ROOT is not None:
        b = DATA_ROOT / f"block{s['data_block']:02d}"
        data_file = str(b / "r7_data.csv")
        extra = {"RFQ_DEMO_RFQ_HISTORY": str(b / "r7_rfqs.csv"), "RFQ_DEMO_EVENTS": str(b / "r7_events.csv")}
    env = {**os.environ, **extra, "RFQ_DEMO_DATA": data_file, "RFQ_DEMO_RULES": str(ROOT / "r7" / "r7_settlement_rules.csv"),
           "RFQ_DEMO_START": str(s["start_row"]), "RFQ_DEMO_SEED": str(s["seed"]), "RFQ_DEMO_PRODUCTS": "{}", "RFQ_DEMO_RFQS": "140",
           "RFQ_DEMO_EXCHANGE": "r7.r7_exchange", "RFQ_DEMO_INTERVALS": str(intervals), "RFQ_DEMO_DEALERS": str(n),
           "RFQ_DEMO_RFQ_MODE": "history", "RFQ_DEMO_RFQ_TEXT": "0-280 RFQs per interval (replayed from the history)",
           "PYTHONUNBUFFERED": "1"}
    cmd = [sys.executable, "-u", "-m", "rfq.exchange", "--config", "r7.r7_exchange", "--rounds", str(intervals), "--port", str(port),
           "--output", str(d), "--wait-for-dealers", str(n), "--start-timeout", "60", "--interval", str(interval_s)]
    procs, logs = [], []
    t0 = time.time()
    try:
        ex = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        procs.append(ex)
        for line in ex.stdout:
            if line.startswith("READY"):
                break
        else:
            raise RuntimeError("exchange did not start")
        exlog = []
        threading.Thread(target=lambda: exlog.extend(ex.stdout), daemon=True).start()
        for k, bot in enumerate(s["order"]):
            lf = open(d / f"dealer_{k + 1}.log", "w"); logs.append(lf)
            procs.append(subprocess.Popen([sys.executable, "-u", "-m", "rfq.runner", "--url", f"ws://127.0.0.1:{port}",
                                           "--file", str(ROOT / BOTS[bot]), "--id", f"dealer_{k + 1}", "--token", f"local-{k + 1}",
                                           "--params", "{}"], cwd=ROOT, env=env, stdout=lf, stderr=subprocess.STDOUT))
            time.sleep(STAGGER_S)
        ex.wait()
        for p in procs[1:]:
            try:
                p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.terminate()
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for lf in logs:
            lf.close()
        for p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
    m = metrics(d, i, s)
    m["wall_s"] = round(time.time() - t0, 1)
    (d / "metrics.json").write_text(json.dumps(m))
    print(f"session {i} done (block {s['block']}, rot {s['rot']}, rows {s['start_row']}, {m['wall_s']} s, status {m['status']})", flush=True)


def metrics(d, i, s):
    import pandas as pd
    res = json.loads((d / "results.json").read_text())
    m = dict(idx=i, block=s["block"], rot=s["rot"], start_row=s["start_row"], seed=s["seed"], status=res.get("status"), dealers={})
    t = pd.read_csv(d / "trades.csv")
    ex = t[t.counterparty == "exchange"].copy()
    ex["t"] = pd.to_datetime(ex.time_utc)
    first = ex.groupby(["interval_id", "dealer_id"]).t.min().unstack()
    share = first.idxmin(axis=1).value_counts(normalize=True) if len(first) else {}
    lag = first.sub(first.min(axis=1), axis=0).apply(lambda x: x.dt.total_seconds() * 1000).median() if len(first) else {}
    with sqlite3.connect(d / "audit.sqlite") as db:
        rows = db.execute("select dealer_id, response from actions where session_id=?", (res["session_id"],)).fetchall()
    late = {}
    for dealer, resp in rows:
        try:
            if json.loads(resp).get("code") in ("STALE_QUOTE", "STALE_PRICE"):
                late[dealer] = late.get(dealer, 0) + 1
        except Exception:
            pass
    for k, bot in enumerate(s["order"]):
        dn = f"dealer_{k + 1}"
        r = res["results"].get(dn, {})
        cu = t[(t.dealer_id == dn) & (t.counterparty == "customer")]
        xs = t[(t.dealer_id == dn) & (t.counterparty == "exchange")]
        notional = lambda x: float((x.quantity.abs() * x.price).sum()) if len(x) and "price" in x else 0.0
        m["dealers"][dn] = dict(bot=bot, seat=k + 1, pnl=r.get("pnl"), orders=r.get("customer_trades"), ex_trades=r.get("exchange_trades"),
                                fees=r.get("fees_paid"), pen=r.get("penalties_paid"), cust_notional=notional(cu), ex_notional=notional(xs),
                                first=float(share.get(dn, 0.0)), lag_ms=float(lag.get(dn, float("nan"))), late=late.get(dn, 0))
    return m


def report(out):
    import numpy as np
    import pandas as pd
    recs = []
    for p in sorted(out.glob("s*/metrics.json")):
        m = json.loads(p.read_text())
        if m["status"] != "completed":
            continue
        for dn, v in m["dealers"].items():
            recs.append(dict(session=m["idx"], block=m["block"], rows=m["start_row"], **v))
    df = pd.DataFrame(recs)
    if df.empty:
        print("no completed sessions"); return
    k = lambda x: f"{x / 1e3:+.1f}k"
    n_sess = df.session.nunique()
    print(f"# Real-time race through the organisers' exchange and runner: {n_sess} sessions, {df.block.nunique()} blocks, "
          f"{df.bot.nunique()} bots per session, seats balanced\n")
    print("## Per bot (all seats)\n")
    print("| bot | sessions | mean PnL | se | worst | losing | customer orders | customer notional | exchange notional | penalties | late msgs | first to exchange | median lag |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for b, g in df.groupby("bot"):
        print(f"| **{b}** | {len(g)} | {k(g.pnl.mean())} | {k(g.pnl.std(ddof=1) / np.sqrt(len(g)))} | {k(g.pnl.min())} | {np.mean(g.pnl < 0):.0%} | "
              f"{g.orders.mean():,.0f} | {g.cust_notional.mean() / 1e6:.2f}M | {g.ex_notional.mean() / 1e6:.1f}M | {g.pen.sum():,.0f} | "
              f"{g.late.sum()} | {g['first'].mean():.0%} | {g.lag_ms.median():.0f} ms |")
    print("\n## Mean PnL by seat (seat 1 = first to connect, published to first)\n")
    pv = df.pivot_table(index="bot", columns="seat", values="pnl", aggfunc="mean")
    print("| bot | " + " | ".join(f"seat {c}" for c in pv.columns) + " |"); print("|---|" + "---:|" * len(pv.columns))
    for b, r in pv.iterrows():
        print(f"| {b} | " + " | ".join(k(x) for x in r) + " |")
    print("\nSeat averages over all bots: " + ", ".join(f"seat {c} {k(v)}" for c, v in df.groupby('seat').pnl.mean().items()) +
          "; first to exchange: " + ", ".join(f"seat {c} {v:.0%}" for c, v in df.groupby('seat')['first'].mean().items()))
    print("\n## Seat-adjusted PnL (bot mean minus the seat mean within each session block; removes the seat effect)\n")
    df["adj"] = df.pnl - df.groupby(["session"]).pnl.transform("mean")
    print("| bot | adjusted PnL vs session mean | se | t |"); print("|---|---:|---:|---:|")
    for b, g in df.groupby("bot"):
        x = g.groupby("block").adj.mean()                       # one number per block (each bot sits in every seat)
        se = x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else float("nan")
        print(f"| {b} | {k(x.mean())} | {k(se)} | {x.mean() / se:+.1f} |")
    print("\n## Per bot and seat: orders / customer notional / first-to-exchange share\n")
    print("| bot | seat | sessions | PnL | orders | customer notional | first | lag |"); print("|---|---:|---:|---:|---:|---:|---:|---:|")
    for (b, s), g in df.groupby(["bot", "seat"]):
        print(f"| {b} | {s} | {len(g)} | {k(g.pnl.mean())} | {g.orders.mean():,.0f} | {g.cust_notional.mean() / 1e6:.2f}M | "
              f"{g['first'].mean():.0%} | {g.lag_ms.median():.0f} ms |")
    print("\n## By price window (mean PnL per bot)\n")
    pw = df.pivot_table(index="bot", columns="rows", values="pnl", aggfunc="mean")
    print("| bot | " + " | ".join(f"rows {c}+" for c in pw.columns) + " |"); print("|---|" + "---:|" * len(pw.columns))
    for b, r in pw.iterrows():
        print(f"| {b} | " + " | ".join(k(x) for x in r) + " |")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocks", type=int, default=24); ap.add_argument("--parallel", type=int, default=4)
    ap.add_argument("--intervals", type=int, default=100); ap.add_argument("--interval", type=float, default=5.0)
    ap.add_argument("--out", default=None); ap.add_argument("--report", default=None)
    ap.add_argument("--bots", default=None, help="comma list from: " + ", ".join(BOTS_ALL) + " (default: the first four)")
    ap.add_argument("--data-blocks", default=None, help="comma list of exported blockNN to use for blocks 0, 1, ... (default 0, 1, ...)")
    ap.add_argument("--data-root", default=None, help="folder of blockNN/ dirs from export_synth400.py (default: the real r7 history)")
    a = ap.parse_args()
    if a.report:
        report(Path(a.report)); sys.exit()
    if a.bots:
        BOTS = {n: BOTS_ALL[n] for n in a.bots.split(",")}
    if a.data_blocks:
        DATA_BLOCKS = [int(x) for x in a.data_blocks.split(",")]
    if a.data_root:
        DATA_ROOT = Path(a.data_root).resolve()
        WINDOWS[:] = [0]                       # exported sessions start at row 0
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    try:    # ask Windows not to sleep while the race runs (ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    except Exception:
        pass
    sched = schedule(a.blocks)
    print(f"{len(sched)} sessions, {a.parallel} at a time", flush=True)
    with ThreadPoolExecutor(a.parallel) as ex:
        futs = [ex.submit(run_session, i, s, out, a.intervals, a.interval) for i, s in enumerate(sched)]
        for f in futs:
            try:
                f.result()
            except Exception as e:
                print("session failed:", repr(e), flush=True)
