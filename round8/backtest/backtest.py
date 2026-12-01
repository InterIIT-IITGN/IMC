"""Round 8-9 backtester (default --round r9): every session is one Linux container with the live job's machine, running the kit's exchange and runner.

    python round8/backtest/backtest.py build                                   # docker image (once)
    python round8/backtest/backtest.py run --field FIELD.json --sessions 20 --out round8/results/bt1
    python round8/backtest/backtest.py run --field FIELD.json --sessions 1 --intervals 6 --out OUT      # smoke test (~1 min)
    python round8/backtest/backtest.py report --out round8/results/bt1 [--us 3089]

FIELD.json: a list of 23 {"name": "3089", "file": "round8/strategies/my_bot.py", "params": {}} (files inside the repository,
which is mounted read-only; a bot may import only the standard library, numpy, rfq.sdk and its own folder, as live).

Per session (round8/backtest/session.py): a fresh 400-interval session generated from the round's history fit (--round, default r9; gen_session.py, hidden
settings in hidden_live.py), the kit's exchange with broadcast updates in random order, all bots connected through
rfq.runner --isolate. Container: --cpus 6 (quota, no pinning) --memory 16g, Python 3.12.13, numpy 2.3.5, websockets 16.0, BLAS 1
thread. A session takes ~35 min of wall time (400 x 5 s): it runs in real time, because timing is what is being tested.

--parallel k runs k containers at once. This machine has 8 cores / 12 threads, so k > 1 makes the sessions compete for CPU
and they no longer match a dedicated 6-CPU job; use k = 1 for results you will trust, k = 2 only for quick screening.
`run` resumes: sessions with a summary.json are skipped. Seeds are seed0 + i, so two runs with the same seeds see the same sessions.

Report: mean PnL per dealer (se), customer notional and orders summed over sessions, the PS points (quadratic, dense rank,
r = 0 for 1st, N = the field size, P = 2,500), a bootstrap over sessions for points and place, and the health counters
(slow calls, skipped updates, late messages, rejects, stops, halts, CPU throttling).
"""
import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IMAGE = "imc-r8-backtest"
P_ROUND = 2500.0


def docker_path(p):
    """A Windows path as docker run -v accepts it."""
    return str(Path(p).resolve()).replace("\\", "/")


def build(_):
    subprocess.run(["docker", "build", "-t", IMAGE, "-f", str(ROOT / "round8" / "backtest" / "Dockerfile"),
                    str(ROOT / "round8" / "backtest")], check=True)
    out = subprocess.run(["docker", "run", "--rm", IMAGE, "python", "-c",
                          "import sys, numpy, websockets; print(sys.version.split()[0], numpy.__version__, websockets.__version__)"],
                         capture_output=True, text=True, check=True)
    print("image", IMAGE, "->", out.stdout.strip())


def check_field(field):
    names = [b["name"] for b in field]
    if len(set(names)) != len(names):
        sys.exit("dealer names must be unique")
    for b in field:
        f = (ROOT / b["file"]).resolve()
        if not f.is_file() or not f.is_relative_to(ROOT):
            sys.exit(f"{b['file']}: not a file inside the repository (the container sees only the repository)")


SLOTS = None      # --cpuset: queue of free CPU lists, one per concurrent session


def cpu_slots(spec, parallel, cpus):
    """CPU lists for concurrent sessions. 'auto': `cpus` logical CPUs on distinct physical cores per slot (lscpu), slots of
    consecutive cores; otherwise an explicit 'LIST;LIST;...' of taskset lists."""
    import queue
    if spec == "auto":
        rows = [l.split(",") for l in subprocess.run(["lscpu", "-p=CPU,CORE"], capture_output=True, text=True).stdout.splitlines()
                if l and not l.startswith("#")]
        first = {}
        for cpu, core in rows:
            first.setdefault(int(core), int(cpu))
        phys = [first[c] for c in sorted(first)]
        n = int(cpus)
        lists = [",".join(map(str, phys[i:i + n])) for i in range(0, len(phys) - n + 1, n)]
    else:
        lists = spec.split(";")
    if len(lists) < parallel:
        sys.exit(f"--cpuset gives {len(lists)} slot(s) of {cpus:g} CPUs, fewer than --parallel {parallel}")
    q = queue.Queue()
    for l in lists[:parallel]:
        q.put(l)
    print("CPU slots:", " | ".join(lists[:parallel]), flush=True)
    return q


def one(a, out, seed, idx):
    sdir = out / f"s{seed}"
    if (sdir / "summary.json").is_file():
        return seed, "skipped (done)"
    if sdir.exists():
        shutil.rmtree(sdir)
    sdir.mkdir(parents=True)
    args = ["--seed", str(seed), "--intervals", str(a.intervals), "--hidden", a.hidden, "--mode", a.mode, "--round", a.round,
            "--port", str(8765 + idx if a.native else 8765)]
    if a.r9_training_only:
        args.append("--r9-training-only")
    if a.native:
        # Linux without Docker: the same session driver, under a systemd scope with the job's CPU quota and memory cap
        # (the quota is CPU time, not pinning, as docker --cpus). Without systemd-run it runs unconfined (warned once).
        py = a.python or sys.executable
        cmd = [py, "-u", "-m", "round8.backtest.session", "--field", str(out / "field.json"), "--out", str(sdir), *args]
        if a.cpuset:
            slot = SLOTS.get()
            cmd = ["taskset", "-c", slot, *cmd]
        elif shutil.which("systemd-run"):
            cmd = ["systemd-run", "--user", "--scope", "--quiet", "-p", f"CPUQuota={int(a.cpus * 100)}%",
                   "-p", f"MemoryMax={a.memory.upper().rstrip('B')}", *cmd]
    else:
        cmd = ["docker", "run", "--rm", "--name", f"bt_{out.name}_{seed}", "--cpus", str(a.cpus), "--memory", a.memory,
               "--memory-swap", a.memory, "--pids-limit", "4096",
               "-v", f"{docker_path(ROOT)}:/work:ro", "-v", f"{docker_path(out)}:/out", "-w", "/work", IMAGE,
               "python", "-u", "-m", "round8.backtest.session", "--field", "/out/field.json", "--out", f"/out/s{seed}", *args]
    if a.interval:
        cmd += ["--interval", str(a.interval)]
    if a.keep_audit:
        cmd += ["--keep-audit"]
    if a.profile_exchange:
        cmd += ["--profile-exchange"]
    t = time.time()
    try:
        with open(sdir / "docker.log", "w") as log:
            rc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=ROOT,
                                env={**os.environ, "PYTHONPATH": str(ROOT)}).returncode
    finally:
        if a.native and a.cpuset:
            SLOTS.put(slot)
    return seed, f"rc {rc} in {time.time() - t:.0f} s" + (f" on CPUs {slot}" if a.native and a.cpuset else "")


def run(a):
    field = json.loads(Path(a.field).read_text())
    check_field(field)
    if len(field) != a.teams:
        print(f"! the field has {len(field)} bots; live sessions have {a.teams}", flush=True)
    out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
    (out / "field.json").write_text(json.dumps(field, indent=1))
    (out / "run.json").write_text(json.dumps(vars(a), indent=1))
    global SLOTS
    if a.native and a.cpuset:
        SLOTS = cpu_slots(a.cpuset, a.parallel, a.cpus)
    elif a.native and not shutil.which("systemd-run"):
        print("! systemd-run not found: sessions run WITHOUT the 6-CPU quota and memory cap", flush=True)
    if a.native and a.parallel * a.cpus > (os.cpu_count() or 1):
        print(f"! {a.parallel} x {a.cpus:g} CPUs > {os.cpu_count()} on this machine: parallel sessions will compete", flush=True)
    seeds = [a.seed0 + i for i in range(a.sessions)]
    print(f"{len(seeds)} session(s), {a.parallel} at a time, {a.intervals} intervals each -> {out}", flush=True)
    with ThreadPoolExecutor(a.parallel) as pool:
        for k, (seed, msg) in enumerate(pool.map(lambda s: one(a, out, s[1], s[0]), enumerate(seeds)), 1):
            print(f"[{k}/{len(seeds)}] seed {seed}: {msg}", flush=True)
    report(a)


def points_for(table, n_teams):
    """PS rule: teams with positive mean PnL are ranked (dense, 1st = r 0) on mean PnL (P), customer notional (P/2) and
    customer orders (P/2); points ((N - r) / N)^2 x weight. Notional / orders only for teams with >= 1 customer trade."""
    pts = {n: 0.0 for n in table}
    elig = [n for n, t in table.items() if t["mean_pnl"] > 0]
    for key, w, who in (("mean_pnl", P_ROUND, elig),
                        ("notional", P_ROUND / 2, [n for n in elig if table[n]["orders"] > 0]),
                        ("orders", P_ROUND / 2, [n for n in elig if table[n]["orders"] > 0])):
        values = sorted({table[n][key] for n in who}, reverse=True)
        rank = {v: i for i, v in enumerate(values)}
        for n in who:
            pts[n] += ((n_teams - rank[table[n][key]]) / n_teams) ** 2 * w
    return pts


def aggregate(sessions, names):
    table = {}
    for n in names:
        rows = [s["dealers"][n] for s in sessions if n in s["dealers"]]
        pnl = [r.get("pnl", 0.0) for r in rows]        # a bot that did not connect scores 0 for that session
        table[n] = {"mean_pnl": sum(pnl) / max(len(pnl), 1), "notional": sum(r.get("customer_notional", 0.0) for r in rows),
                    "orders": sum(r.get("customer_trades", 0) for r in rows), "pnl": pnl}
    return table


def report(a):
    out = Path(a.out).resolve()
    field = json.loads((out / "field.json").read_text())
    names = [b["name"] for b in field]
    sessions = [json.loads(p.read_text()) for p in sorted(out.glob("s*/summary.json"))]
    sessions = [s for s in sessions if s.get("status") == "completed"]
    if not sessions:
        sys.exit("no completed sessions yet")
    n_teams = a.teams
    table = aggregate(sessions, names)
    pts = points_for(table, n_teams)
    rng = random.Random(0)
    boot = {n: [] for n in names}
    place = {n: [] for n in names}
    for _ in range(a.boot if len(sessions) > 1 else 0):
        pick = [rng.randrange(len(sessions)) for _ in sessions]
        bt = aggregate([sessions[i] for i in pick], names)
        bp = points_for(bt, n_teams)
        order = sorted(names, key=lambda n: -bp[n])
        for n in names:
            boot[n].append(bp[n]); place[n].append(order.index(n) + 1)
    print(f"\n{len(sessions)} completed session(s), {sessions[0]['intervals']} intervals; PS points with N = {n_teams}, P = {P_ROUND:g}")
    hdr = f"{'#':>2} {'dealer':14} {'mean PnL':>11} {'se':>9} {'notional':>15} {'orders':>9} {'points':>8} {'p5-p95':>13} {'P(1st)':>7}"
    print(hdr); print("-" * len(hdr))
    for i, n in enumerate(sorted(names, key=lambda n: -pts[n]), 1):
        t = table[n]; k = len(t["pnl"])
        mu = t["mean_pnl"]; se = (sum((x - mu) ** 2 for x in t["pnl"]) / (k - 1) / k) ** 0.5 if k > 1 else float("nan")
        b = sorted(boot[n]); band = f"{b[len(b) // 20]:.0f}-{b[-len(b) // 20 - 1]:.0f}" if b else ""
        p1 = f"{sum(1 for x in place[n] if x == 1) / len(place[n]):.2f}" if place[n] else ""
        mark = " <" if n == a.us else ""
        print(f"{i:>2} {n[:14]:14} {mu:>11,.0f} {se:>9,.0f} {t['notional']:>15,.0f} {t['orders']:>9,} {pts[n]:>8.1f} {band:>13} {p1:>7}{mark}")
    print("\nhealth (counts summed over sessions; reaction = price broadcast -> trade arrival, median of session p50 / worst p99):")
    keys = ("slow_warnings", "late", "rejected", "reconnects", "breach_count", "skipped_updates")
    print(f"  {'dealer':14} {'react p50':>10} {'p99':>8} " + " ".join(f"{k[:12]:>12}" for k in keys) + "  stops / halts / not conn.")
    for n in names:
        rows = [s["dealers"][n] for s in sessions]
        c = {k: sum((r.get(k) or r.get("audit", {}).get(k) or 0) for r in rows) for k in keys}
        stops = sum(1 for r in rows if r.get("stopped")); halts = sum(1 for r in rows if r.get("halted"))
        nc = sum(1 for r in rows if not r.get("connected"))
        rx = [r["reaction"] for r in rows if r.get("reaction") and r["reaction"].get("n")]
        p50 = sorted(x["p50_ms"] for x in rx)[len(rx) // 2] if rx else float("nan")
        p99 = max((x["p99_ms"] for x in rx), default=float("nan"))
        print(f"  {n[:14]:14} {p50:>8.1f}ms {p99:>6.0f}ms " + " ".join(f"{int(c[k]):>12}" for k in keys)
              + f"  {stops} / {halts} / {nc}")
    tl = [s["tick_lateness"] for s in sessions if (s.get("tick_lateness") or {}).get("n")]
    if tl:
        print(f"\nexchange tick lateness: median of session p50 {sorted(t['p50_ms'] for t in tl)[len(tl) // 2]} ms, "
              f"worst p99 {max(t['p99_ms'] for t in tl)} ms, worst {max(t['max_ms'] for t in tl)} ms")
    cpu = [s["cpu"] for s in sessions if s.get("cpu")]
    if cpu:
        use = sum(c["usage_usec"] for c in cpu) / 1e6; wall = sum(s["wall_s"] for s in sessions if s.get("cpu"))
        thr = sum(c["nr_throttled"] for c in cpu) / max(sum(c["nr_periods"] for c in cpu), 1)
        print(f"\nCPU: {use / wall:.2f} CPUs busy on average (of {a.cpus}); throttled in {thr:.1%} of scheduler periods; "
              f"python {sessions[0].get('python')}, numpy {sessions[0].get('numpy')}, websockets {sessions[0].get('websockets')}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    for name in ("run", "report"):
        q = sub.add_parser(name)
        q.add_argument("--out", required=True)
        q.add_argument("--teams", type=int, default=23, help="N in the points formula (live: 23)")
        q.add_argument("--us", default="3089")
        q.add_argument("--boot", type=int, default=2000)
        q.add_argument("--cpus", type=float, default=6)
        if name == "run":
            q.add_argument("--field", required=True)
            q.add_argument("--sessions", type=int, default=1)
            q.add_argument("--seed0", type=int, default=800000)
            q.add_argument("--intervals", type=int, default=400)
            q.add_argument("--interval", type=float, default=None, help="seconds per interval; leave unset (5 s, live)")
            q.add_argument("--hidden", default="{}", help="JSON overrides of hidden_live.py")
            q.add_argument("--round", default="r9", help="kit folder: r8 or r9 (products, history fit, hidden defaults)")
            q.add_argument("--mode", default="live", choices=("live", "history"))
            q.add_argument("--r9-training-only", action="store_true",
                           help="fit only the R9 training rows and use the training-half roster")
            q.add_argument("--parallel", type=int, default=1)
            q.add_argument("--memory", default="16g")
            q.add_argument("--keep-audit", action="store_true")
            q.add_argument("--profile-exchange", action="store_true")
            q.add_argument("--native", action="store_true", help="Linux without Docker: run sessions directly (systemd-run quota)")
            q.add_argument("--python", default=None, help="--native: the Python 3.12.13 interpreter to use (default: this one)")
            q.add_argument("--cpuset", default=None, help="--native: confine each session to its own CPUs with taskset: 'auto' "
                           "(--cpus logical CPUs on distinct physical cores per concurrent session) or 'LIST;LIST;...'. Use it "
                           "where systemd --user scopes do not survive logout (no linger)")
    a = p.parse_args()
    {"build": build, "run": run, "report": report}[a.cmd](a)


if __name__ == "__main__":
    main()
