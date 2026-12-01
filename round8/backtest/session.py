"""One live-like session: generated data, the kit's exchange (serve.py), and every bot of the field through the kit's runner
(rfq.runner --isolate, as live: 1 s per call, 0.5 s timer, stale price updates skipped, 200 actions per call, 500 messages/s).

    python -m round8.backtest.session --field FIELD.json --seed 7 --out OUT [--intervals 400] [--hidden JSON] [--mode live|history]

Runs where it is started (backtest.py starts it in a Linux container with 6 CPUs; on a Linux box it can run as it is). The
session's work files stay in a local temporary folder (the exchange's audit database is written on every message) and only
the outputs are copied to OUT:
    summary.json   per dealer: PnL, customer orders / notional, exchange notional, fees, penalties, breaches, halt, late
                   messages, rejects, slow-call warnings, skipped price updates, stops; plus session facts and CPU throttling
    results.json, trades.csv, events.csv, breaches.csv (the exchange's own outputs), logs/<dealer>.log, exchange.log, truth.json
"""
import argparse
import collections
import json
import os
import random
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round8.backtest.gen_session import write_session  # noqa: E402
from round8.backtest.hidden_live import settings  # noqa: E402

THREAD_ENV = {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
              "NUMEXPR_NUM_THREADS": "1", "VECLIB_MAXIMUM_THREADS": "1"}


def cpu_stat():
    """CPU accounting of this container (usage, throttling) from cgroup v2 or v1, in v2's units (usec); {} elsewhere."""
    def kv(path):
        return {k: int(v) for k, v in (line.split() for line in Path(path).read_text().splitlines())}
    try:
        return kv("/sys/fs/cgroup/cpu.stat")
    except (OSError, ValueError):
        pass
    try:
        s = kv("/sys/fs/cgroup/cpu/cpu.stat")
        return {"usage_usec": int(Path("/sys/fs/cgroup/cpuacct/cpuacct.usage").read_text()) // 1000,
                "nr_periods": s["nr_periods"], "nr_throttled": s["nr_throttled"], "throttled_usec": s["throttled_time"] // 1000}
    except (OSError, ValueError, KeyError):
        return {}


class ProcSampler:
    """Linux only: CPU seconds per process of this session (exchange, each runner, each bot's worker), read from /proc
    every second (the last reading before a process exits is kept)."""
    def __init__(self):
        import threading
        self.cpu, self.role, self.stop = {}, {}, threading.Event()
        self.tick = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
        self.thread = threading.Thread(target=self.loop, daemon=True)

    def loop(self):
        while not self.stop.wait(1.0):
            self.sample()

    def sample(self):
        for d in Path("/proc").glob("[0-9]*"):
            try:
                stat = (d / "stat").read_text()
                fields = stat[stat.rindex(")") + 2:].split()
                ppid, cpu = int(fields[1]), (int(fields[11]) + int(fields[12])) / self.tick
                pid = int(d.name)
                if pid not in self.role:
                    cmd = (d / "cmdline").read_bytes().split(b"\0")
                    cmd = [c.decode(errors="replace") for c in cmd]
                    if "round8.backtest.serve" in cmd:
                        self.role[pid] = "exchange"
                    elif "rfq.runner" in cmd:
                        self.role[pid] = "runner:" + cmd[cmd.index("--id") + 1]
                    elif any("multiprocessing" in c for c in cmd) and self.role.get(ppid, "").startswith("runner:"):
                        self.role[pid] = "worker:" + self.role[ppid][7:]
                    else:
                        continue
                self.cpu[pid] = cpu
            except (OSError, ValueError, IndexError):
                continue

    def totals(self):
        out = collections.Counter()
        for pid, c in self.cpu.items():
            out[self.role[pid]] += c
        return dict(out)


def log_facts(text):
    m = re.search(r"skipped (\d+) stale", text)
    return {"slow_warnings": text.count("SLOW:"), "skipped_updates": int(m.group(1)) if m else 0,
            "stopped": next((l.strip() for l in text.splitlines() if "BOT STOPPED" in l or "SESSION PROBLEM" in l), None),
            "finished": "FINAL PnL" in text, "reconnects": text.count("connection lost"),
            "reject_lines": text.count("REJECT "), "partial_rejects": text.count("PARTIAL REJECT"),
            "halted_msg": "TRADING HALTED" in text}


def audit_facts(path, session_id):
    out = collections.defaultdict(lambda: collections.Counter())
    with sqlite3.connect(path) as db:
        for dealer, response in db.execute("select dealer_id, response from actions where session_id=?", (session_id,)):
            r = json.loads(response) if response else {}
            c = out[dealer]
            c["actions"] += 1
            code = r.get("code")
            if r.get("status") == "rejected":
                c["rejected"] += 1
                c["code_" + str(code)] += 1
            if code in ("STALE_QUOTE", "STALE_PRICE"):
                c["late"] += 1
            for e in r.get("errors") or []:
                c["item_" + str(e.get("code") if isinstance(e, dict) else e)] += 1
    return {d: dict(c) for d, c in out.items()}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--field", required=True, help="JSON list of {name, file, params}; file relative to the repository root")
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--intervals", type=int, default=400)
    p.add_argument("--interval", type=float, default=None, help="seconds per interval (live: 5; only change it for smoke tests)")
    p.add_argument("--hidden", default="{}")
    p.add_argument("--mode", default="live", choices=("live", "history"))
    p.add_argument("--r9-training-only", action="store_true",
                   help="fit only the first 1500 R9 price rows and use the training-half roster")
    p.add_argument("--round", default="r9")
    p.add_argument("--start-timeout", type=float, default=180.0)
    p.add_argument("--keep-audit", action="store_true")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--profile-exchange", action="store_true", help="run the exchange under cProfile (exchange.prof in OUT)")
    a = p.parse_args()

    field = json.loads(Path(a.field).read_text())
    names = [b["name"] for b in field]
    assert len(set(names)) == len(names), "dealer names must be unique"
    out = Path(a.out); (out / "logs").mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="bt_session_"))
    hidden = settings(json.loads(a.hidden), a.round)
    if a.r9_training_only:
        if a.round != "r9" or a.mode != "live":
            p.error("--r9-training-only requires --round r9 and --mode live")
        # The baseline embeds the team's training-half roster. Do not read
        # the all-history roster or the reserved historical RFQs.
        import ast
        source = (ROOT / "round9/strategies/raj_r9_v3.py").read_text(encoding="utf-8")
        assigns = (n for n in ast.parse(source).body if isinstance(n, ast.Assign))
        roster = next(n.value for n in assigns if any(isinstance(t, ast.Name) and t.id == "ROSTER" for t in n.targets))
        hidden["ROSTER"] = ast.literal_eval(roster)
    t0 = time.time()
    n_int = a.intervals
    if a.mode == "live":
        truth = write_session(work / "data", a.seed, n_int, hidden, a.round,
                              max_history_rows=1500 if a.r9_training_only else None)
        truth["training_only"] = a.r9_training_only
    else:
        n_int = min(n_int, 297)        # the history has 3,001 rows: 297 intervals + close window + settlement delay
        truth = {"mode": "history", "intervals": n_int}
    (out / "truth.json").write_text(json.dumps({**truth, "hidden": hidden, "field": field}, indent=1))
    tokens = {n: secrets.token_hex(8) for n in names}
    (work / "dealers.json").write_text(json.dumps(tokens))
    env = {**os.environ, **THREAD_ENV, "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1",
           "BT_ROUND": a.round, "BT_MODE": a.mode, "BT_DATA_DIR": str(work / "data"),
           "BT_HIDDEN": json.dumps(hidden) if a.r9_training_only else a.hidden,
           "BT_DEALERS": str(work / "dealers.json"), "PYTHONPATH": str(ROOT)}
    exout = work / "exchange"
    prof = ["-m", "cProfile", "-o", str(work / "exchange.prof")] if a.profile_exchange else []
    cmd = [sys.executable, "-u", *prof, "-m", "round8.backtest.serve", "--rounds", str(n_int), "--output", str(exout),
           "--wait-for-dealers", str(len(names)), "--start-timeout", str(a.start_timeout), "--seed", str(a.seed),
           "--order-seed", str(a.seed * 7919 + 1), "--port", str(a.port)]
    if a.interval:
        cmd += ["--interval", str(a.interval)]
    cpu0 = cpu_stat()
    sampler = ProcSampler() if Path("/proc/self/stat").exists() else None
    if sampler:
        sampler.thread.start()
    procs, logs = [], []
    exlog = open(out / "exchange.log", "w")
    ex = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        for line in ex.stdout:
            exlog.write(line)
            if line.startswith("READY"):
                break
        else:
            raise SystemExit(f"exchange did not start; see {out / 'exchange.log'}")
        order = list(field)
        random.Random(a.seed).shuffle(order)            # all bots start together; who connects first is a race, as live
        for b in order:
            log = open(out / "logs" / f"{b['name']}.log", "w")
            logs.append(log)
            pr = subprocess.Popen([sys.executable, "-u", "-m", "rfq.runner", "--file", str((ROOT / b["file"]).resolve()),
                                   "--id", b["name"], "--token", "-", "--url", f"ws://127.0.0.1:{a.port}",
                                   "--params", json.dumps(b.get("params", {})), "--isolate"],
                                  cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT, text=True)
            pr.stdin.write(tokens[b["name"]] + "\n"); pr.stdin.close()
            procs.append(pr)
        seconds = n_int * (a.interval or 5.0) + a.start_timeout + 120
        deadline = time.time() + seconds
        for line in ex.stdout:
            exlog.write(line)
            if line.startswith("RESULTS") and sampler:
                sampler.sample()                  # the session is over: last CPU reading while every process is alive
            if time.time() > deadline:
                break
        ex.wait(timeout=60)
        for pr in procs:
            try:
                pr.wait(timeout=20)
            except subprocess.TimeoutExpired:
                pr.terminate()
    finally:
        for pr in [ex] + procs:
            if pr.poll() is None:
                pr.terminate()
        for pr in [ex] + procs:
            try:
                pr.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pr.kill()
        exlog.close()
        for log in logs:
            log.close()
    cpu1 = cpu_stat()

    summary = {"seed": a.seed, "mode": a.mode, "intervals": n_int, "wall_s": round(time.time() - t0, 1),
               "cpus_visible": os.cpu_count(), "python": sys.version.split()[0]}
    try:
        import numpy
        import websockets
        summary["numpy"], summary["websockets"] = numpy.__version__, websockets.__version__
    except ImportError:
        pass
    if cpu0 and cpu1:
        summary["cpu"] = {k: cpu1.get(k, 0) - cpu0.get(k, 0) for k in ("usage_usec", "nr_periods", "nr_throttled", "throttled_usec")}
    for path in ("/sys/fs/cgroup/memory.peak", "/sys/fs/cgroup/memory/memory.max_usage_in_bytes"):
        try:
            summary["memory_peak_mb"] = round(int(Path(path).read_text()) / 2 ** 20)
            break
        except (OSError, ValueError):
            pass
    if sampler:
        sampler.stop.set()
        summary["proc_cpu_s"] = {k: round(v, 2) for k, v in sorted(sampler.totals().items())}
    for f in ("results.json", "trades.csv", "events.csv", "events_public.csv", "breaches.csv", "latency.json"):
        if (exout / f).is_file():
            shutil.copyfile(exout / f, out / f)
    res_path = exout / "results.json"
    if not res_path.is_file():
        summary["status"] = "no results"
        (out / "summary.json").write_text(json.dumps(summary, indent=1))
        raise SystemExit("the session produced no results.json; see exchange.log")
    res = json.loads(res_path.read_text())
    summary["status"] = res["status"]
    audit = audit_facts(exout / "audit.sqlite", res["session_id"]) if (exout / "audit.sqlite").is_file() else {}
    breaches = {}
    if (exout / "breaches.csv").is_file():
        import csv
        with open(exout / "breaches.csv") as f:
            breaches = {r["dealer_id"]: r for r in csv.DictReader(f)}
    lat = json.loads((exout / "latency.json").read_text()) if (exout / "latency.json").is_file() else {}
    summary["tick_lateness"] = lat.get("tick_lateness")
    dealers = {}
    for b in field:
        n = b["name"]
        r = res["results"].get(n)
        text = (out / "logs" / f"{n}.log").read_text(errors="replace")
        d = {"file": b["file"], "connected": r is not None, **log_facts(text), "audit": audit.get(n, {}),
             "reaction": lat.get("reaction", {}).get(n)}
        if r:
            d.update({k: r[k] for k in ("pnl", "customer_trades", "customer_notional", "exchange_trades", "exchange_notional",
                                         "fees_paid", "penalties_paid") if k in r})
        if n in breaches:
            d["breach_count"] = int(breaches[n]["breach_count"]); d["halted"] = breaches[n]["halted"] == "True"
        dealers[n] = d
    summary["dealers"] = dealers
    if (work / "exchange.prof").is_file():
        shutil.copyfile(work / "exchange.prof", out / "exchange.prof")
    if a.keep_audit and (exout / "audit.sqlite").is_file():
        shutil.copyfile(exout / "audit.sqlite", out / "audit.sqlite")
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    shutil.rmtree(work, ignore_errors=True)
    print(f"session {a.seed} {res['status']} in {summary['wall_s']} s")


if __name__ == "__main__":
    main()
