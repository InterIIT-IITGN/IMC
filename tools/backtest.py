"""Run many demo sessions in parallel and summarise `dealer_1`'s results.

Each session is one `demo/run_demo.py` run (so numbers match the command line and the dashboard); this just
runs a grid of (seed x start row) sessions at once. Save the per-session results with --dump, then compare
two versions on identical sessions with `tools/compare.py`.

    python tools/backtest.py strategies/round1/kalp_v2_round1.py
    python tools/backtest.py strategies/round1/kalp_v2_round1.py --data demo/demo_data_holdout.csv --seeds 1-8 --rows 0-960:80
    python tools/backtest.py strategies/round1/kalp_v2_round1.py --opp-edges 0.01,0.06 --rfqs 10 --dump out/v2_tight.json
"""
import argparse
import json
import os
import shutil
import socket
import statistics as st
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def parse_ints(text, what):
    """'1,2,5' / '1-8' / '0-960:80' (start-stop inclusive, optional :step) -> list of ints."""
    out = []
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        try:
            if "-" in part:
                span, _, step = part.partition(":")
                lo, hi = span.split("-")
                out += list(range(int(lo), int(hi) + 1, int(step or 1)))
            else:
                out.append(int(part))
        except ValueError:
            raise SystemExit(f"--{what}: cannot read {part!r}; use e.g. 1,2,5 or 1-8 or 0-960:80")
    if not out:
        raise SystemExit(f"--{what} is empty")
    return out


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def one(a, seed, row):
    out = Path(tempfile.mkdtemp(prefix="bt_"))
    cmd = [sys.executable, str(ROOT / "demo" / "run_demo.py"), "--bot", str(a.bot), "--params", a.params,
           "--skip-check", "--data", str(a.data), "--rules", str(a.rules), "--seed", str(seed),
           "--start-row", str(row), "--interval", str(a.interval), "--rfqs", str(a.rfqs),
           "--intervals", str(a.intervals), "--opponents", str(a.opponents),
           "--opponent-edges", a.opp_edges, "--port", str(free_port()), "--output", str(out)]
    if a.opp_bot:
        cmd += ["--opponent-bot", str(a.opp_bot)]
    if a.products:
        cmd += ["--products", a.products]
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env={**os.environ, "PYTHONUTF8": "1"}, timeout=a.timeout)
        text = p.stdout
    except subprocess.TimeoutExpired:
        shutil.rmtree(out, ignore_errors=True)
        return {"data": Path(a.data).name, "seed": seed, "row": row, "error": f"timed out after {a.timeout} s"}
    base = {"data": Path(a.data).name, "seed": seed, "row": row}
    try:
        results = json.loads((out / "results.json").read_text())["results"]
        me = results["dealer_1"]
    except Exception:
        return {**base, "error": text[-1500:]}
    finally:
        shutil.rmtree(out, ignore_errors=True)
    others = [v for k, v in results.items() if k != "dealer_1"]
    best_other = max((v["pnl"] for v in others), default=None)
    errors = [line.strip() for line in text.splitlines() if "REJECT" in line or "error" in line.lower()
              or "BOT STOPPED" in line]
    return {**base, "pnl": me["pnl"], "cust": me["customer_trades"], "exch": me["exchange_trades"],
            "fees": me["fees_paid"], "pen": me["penalties_paid"], "notional": me["customer_notional"],
            "win": best_other is None or me["pnl"] > best_other, "best_other": best_other,
            "total_cust": sum(v["customer_trades"] for v in results.values()), "errs": errors[:3]}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("bot", help="dealer file, e.g. strategies/round1/kalp_v2_round1.py")
    p.add_argument("--params", default="{}", help="JSON for Dealer(**params)")
    p.add_argument("--data", default=str(ROOT / "demo" / "demo_data.csv"))
    p.add_argument("--rules", default=str(ROOT / "demo" / "demo_settlement_rules.csv"))
    p.add_argument("--seeds", default="1-8", help="e.g. 1-8 or 1,2,5")
    p.add_argument("--rows", default="0,300,600,900", help="start rows; e.g. 0-960:80 for 13 windows")
    p.add_argument("--interval", default="1", help="seconds per interval (5 is real timing, but slow)")
    p.add_argument("--intervals", default="12")
    p.add_argument("--rfqs", default="3")
    p.add_argument("--opponents", default="2")
    p.add_argument("--opp-edges", default="0.03,0.20", help="example opponents' markup range LOW,HIGH")
    p.add_argument("--opp-bot", default="", help="dealer file to use as the opponents")
    p.add_argument("--products", default="", help="per-product settings JSON, e.g. limits")
    p.add_argument("--jobs", type=int, default=max(2, (os.cpu_count() or 4) - 1), help="sessions at once")
    p.add_argument("--timeout", type=int, default=900, help="seconds before one session is abandoned")
    p.add_argument("--dump", default="", help="write per-session results here (JSON) for tools/compare.py")
    a = p.parse_args()
    a.bot, a.data, a.rules = Path(a.bot).resolve(), Path(a.data).resolve(), Path(a.rules).resolve()
    for label, path in (("bot", a.bot), ("data", a.data), ("rules", a.rules)):
        if not path.is_file():
            raise SystemExit(f"{label} file not found: {path}")
    seeds, rows = parse_ints(a.seeds, "seeds"), parse_ints(a.rows, "rows")
    tasks = [(s, r) for s in seeds for r in rows]
    print(f"{len(tasks)} sessions ({len(seeds)} seeds x {len(rows)} start rows), {a.jobs} at a time ...", flush=True)
    with ThreadPoolExecutor(a.jobs) as pool:
        res = list(pool.map(lambda t: one(a, *t), tasks))
    if a.dump:
        Path(a.dump).parent.mkdir(parents=True, exist_ok=True)
        Path(a.dump).write_text(json.dumps(res))
    ok = [r for r in res if "error" not in r]
    for r in [r for r in res if "error" in r][:2]:
        print(f"FAILED seed {r['seed']} row {r['row']}:\n{r['error']}")
    if not ok:
        raise SystemExit("no session finished; see the failures above")
    pnl = [r["pnl"] for r in ok]
    sd = st.pstdev(pnl)
    print(f"{a.bot.name} {a.params} data={a.data.name} opp-edges={a.opp_edges} rfqs={a.rfqs} interval={a.interval}s")
    print(f"  sessions {len(ok)}/{len(res)}   mean PnL {st.mean(pnl):+.3f}  (se {sd / len(pnl) ** .5:.3f}, sd {sd:.2f}, "
          f"median {st.median(pnl):+.2f}, min {min(pnl):+.1f}, max {max(pnl):+.1f})")
    print(f"  customer orders {st.mean(r['cust'] for r in ok):.1f}   notional {st.mean(r['notional'] for r in ok):.0f}"
          f"   fees {st.mean(r['fees'] for r in ok):.2f}   penalties {st.mean(r['pen'] for r in ok):.2f}"
          f"   first place {sum(r['win'] for r in ok)}/{len(ok)}")
    errs = sorted({e for r in ok for e in r["errs"] if "UNKNOWN_ORDER" not in e})
    if errs:
        print("  messages seen:", *errs[:5], sep="\n    ")


if __name__ == "__main__":
    main()
