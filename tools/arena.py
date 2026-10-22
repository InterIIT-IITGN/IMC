"""Arena: pit multiple dealer bots against each other and compare their statistics.

All bots play in the same sessions (same prices, same RFQs, same seed) so the comparison is fair.
The demo exchange supports up to 3 simultaneous dealers; pass 2-3 bot files.

Usage:
    python tools/arena.py round1/strategies/kalp_v3_round1.py round1/round1/strategies/kalp_v6_round1.py
    python tools/arena.py round1/strategies/bot_a.py round1/strategies/bot_b.py round1/strategies/bot_c.py
    python tools/arena.py round1/strategies/bot_a.py round1/strategies/bot_b.py --seeds 1-8 --rows 0,300,600,900
    python tools/arena.py round1/strategies/bot_a.py round1/strategies/bot_b.py --dump out/arena.json --html out/arena.html
    python tools/arena.py round1/strategies/bot_a.py round1/strategies/bot_b.py --opp-edges 0.01,0.05 --rfqs 5
"""
import argparse
import csv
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
MAX_BOTS = 3  # demo exchange has dealer_1 / dealer_2 / dealer_3 pre-registered


def parse_ints(text, what):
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


def customer_edge_all(trades_path):
    """Return {dealer_id: total markup earned} from trades.csv."""
    edges = {}
    try:
        with open(trades_path, newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("counterparty") != "customer":
                    continue
                did = row["dealer_id"]
                sign = 1 if row["side"] == "SELL" else -1
                try:
                    edge = sign * (float(row["price"]) - float(row["reference_price"])) * float(row["quantity"])
                except (KeyError, ValueError):
                    continue
                edges[did] = edges.get(did, 0.0) + edge
    except (FileNotFoundError, OSError):
        pass
    return edges


def one_session(bots, params_list, seed, row, a):
    """Run one session with all bots as dealers.

    Returns a dict {bot_index: result_dict} on success, or {"error": msg} on failure.
    """
    out = Path(tempfile.mkdtemp(prefix="arena_"))
    port = free_port()
    env = {
        **os.environ,
        "PYTHONUTF8": "1",
        "PYTHONUNBUFFERED": "1",
        "RFQ_DEMO_DATA": str(a.data),
        "RFQ_DEMO_RULES": str(a.rules),
        "RFQ_DEMO_START": str(row),
        "RFQ_DEMO_SEED": str(seed),
        "RFQ_DEMO_RFQS": str(a.rfqs),
    }

    exchange_cmd = [
        sys.executable, "-u", "-m", "rfq.exchange",
        "--config", "demo.demo_exchange",
        "--rounds", str(a.intervals),
        "--port", str(port),
        "--output", str(out),
        "--wait-for-dealers", str(len(bots)),
        "--start-timeout", "60",
        "--interval", str(a.interval),
    ]
    runner_base = [sys.executable, "-u", "-m", "rfq.runner", "--url", f"ws://127.0.0.1:{port}"]

    processes = []
    error = None
    try:
        exchange = subprocess.Popen(
            exchange_cmd, cwd=ROOT, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        processes.append(exchange)

        # Wait for READY line before spawning runners.
        ready = False
        for line in exchange.stdout:
            if line.startswith("READY"):
                ready = True
                break
        if not ready:
            error = "exchange never printed READY"
        else:
            for i, (bot, params) in enumerate(zip(bots, params_list)):
                dealer_id = f"dealer_{i + 1}"
                token = f"local-{i + 1}"
                cmd = runner_base + [
                    "--file", str(bot),
                    "--id", dealer_id,
                    "--token", token,
                    "--params", json.dumps(params),
                ]
                processes.append(
                    subprocess.Popen(cmd, cwd=ROOT, env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                )
            # Drain the exchange's remaining output, then wait for it to exit.
            for _ in exchange.stdout:
                pass
            exchange.wait(timeout=a.timeout)
            for p in processes[1:]:
                try:
                    p.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    p.terminate()
    except subprocess.TimeoutExpired:
        error = f"session timed out after {a.timeout} s"
    except Exception as exc:
        error = str(exc)
    finally:
        for p in processes:
            if p.poll() is None:
                p.terminate()
        for p in processes:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()

    if error:
        shutil.rmtree(out, ignore_errors=True)
        return {"error": error, "seed": seed, "row": row}

    try:
        results_raw = json.loads((out / "results.json").read_text())
        if results_raw.get("status") != "completed":
            shutil.rmtree(out, ignore_errors=True)
            return {"error": f"session status={results_raw.get('status')}", "seed": seed, "row": row}
        all_results = results_raw["results"]
        edges = customer_edge_all(out / "trades.csv")
        ranking = sorted(all_results, key=lambda k: -all_results[k]["pnl"])
    except Exception as exc:
        shutil.rmtree(out, ignore_errors=True)
        return {"error": str(exc), "seed": seed, "row": row}
    finally:
        shutil.rmtree(out, ignore_errors=True)

    session_results = {}
    for i in range(len(bots)):
        dealer_id = f"dealer_{i + 1}"
        r = all_results.get(dealer_id)
        if r is None:
            continue
        rank = ranking.index(dealer_id) + 1
        session_results[i] = {
            "pnl": r["pnl"],
            "rank": rank,
            "first": rank == 1,
            "cust": r["customer_trades"],
            "exch": r["exchange_trades"],
            "fees": r["fees_paid"],
            "pen": r["penalties_paid"],
            "notional": r["customer_notional"],
            "edge": edges.get(dealer_id, 0.0),
            "seed": seed,
            "row": row,
        }
    return session_results


# ---------------------------------------------------------------------------
# Statistics helpers
# ---------------------------------------------------------------------------

def _col(values, fmt):
    return fmt.format(values)


def _mean_sd(vals):
    if not vals:
        return float("nan"), float("nan")
    return st.mean(vals), (st.pstdev(vals) if len(vals) > 1 else 0.0)


def aggregate(bot_sessions):
    """Given a list of per-session result dicts for one bot, return summary stats."""
    pnl = [r["pnl"] for r in bot_sessions]
    m, sd = _mean_sd(pnl)
    se = sd / len(pnl) ** 0.5 if pnl else float("nan")
    return {
        "n": len(pnl),
        "mean_pnl": m,
        "sd_pnl": sd,
        "se_pnl": se,
        "median_pnl": st.median(pnl) if pnl else float("nan"),
        "min_pnl": min(pnl) if pnl else float("nan"),
        "max_pnl": max(pnl) if pnl else float("nan"),
        "win_rate": sum(r["first"] for r in bot_sessions) / len(bot_sessions) if bot_sessions else 0.0,
        "mean_rank": st.mean(r["rank"] for r in bot_sessions) if bot_sessions else float("nan"),
        "mean_cust": st.mean(r["cust"] for r in bot_sessions) if bot_sessions else float("nan"),
        "mean_edge": st.mean(r["edge"] for r in bot_sessions) if bot_sessions else float("nan"),
        "mean_fees": st.mean(r["fees"] for r in bot_sessions) if bot_sessions else float("nan"),
        "mean_pen": st.mean(r["pen"] for r in bot_sessions) if bot_sessions else float("nan"),
        "mean_notional": st.mean(r["notional"] for r in bot_sessions) if bot_sessions else float("nan"),
    }


# ---------------------------------------------------------------------------
# Table rendering
# ---------------------------------------------------------------------------

def _bar(ratio, width=20, fill="█", empty="░"):
    filled = round(ratio * width)
    return fill * filled + empty * (width - filled)


def print_table(bots, stats_list, n_sessions):
    names = [b.name for b in bots]
    max_name = max(len(n) for n in names)
    col_w = max(max_name, 24)

    header = (
        f"{'Bot':<{col_w}}  {'N':>4}  {'Mean PnL':>10}  {'±SE':>6}  {'Median':>8}"
        f"  {'Min':>7}  {'Max':>7}  {'Win%':>5}  {'Rank':>5}"
        f"  {'Cust':>5}  {'Edge':>7}  {'Fees':>6}  {'Pen':>5}"
    )
    sep = "-" * len(header)

    print()
    print("Arena Results")
    print(f"  {n_sessions} sessions total, {len(bots)} bots per session")
    print()
    print(header)
    print(sep)

    # Sort by mean PnL descending
    order = sorted(range(len(bots)), key=lambda i: -(stats_list[i]["mean_pnl"] if stats_list[i]["n"] else float("-inf")))
    for rank, i in enumerate(order, 1):
        s = stats_list[i]
        name = names[i]
        prefix = ">" if rank == 1 else " "
        print(
            f"{prefix}{name:<{col_w - 1}}  {s['n']:>4}"
            f"  {s['mean_pnl']:>+10.3f}  {s['se_pnl']:>6.3f}"
            f"  {s['median_pnl']:>+8.2f}  {s['min_pnl']:>+7.1f}  {s['max_pnl']:>+7.1f}"
            f"  {s['win_rate']:>4.0%}"
            f"  {s['mean_rank']:>5.2f}"
            f"  {s['mean_cust']:>5.1f}"
            f"  {s['mean_edge']:>+7.3f}"
            f"  {s['mean_fees']:>6.3f}"
            f"  {s['mean_pen']:>5.3f}"
        )
    print(sep)
    print("  > marks the best bot.  Win% = fraction of sessions where this bot had the highest PnL.")
    print()


def print_pnl_distributions(bots, per_bot_sessions):
    """Print a compact per-bot PnL histogram using ASCII characters."""
    print("PnL distributions (each row = one bot)")
    print()
    for i, bot in enumerate(bots):
        sessions = per_bot_sessions[i]
        if not sessions:
            continue
        pnl_vals = sorted(r["pnl"] for r in sessions)
        lo, hi = pnl_vals[0], pnl_vals[-1]
        span = hi - lo or 1.0
        bins = [0] * 40
        for v in pnl_vals:
            b = min(int((v - lo) / span * 40), 39)
            bins[b] += 1
        bar_max = max(bins) or 1
        bar_height = 4
        lines = []
        for row_idx in range(bar_height, 0, -1):
            threshold = row_idx / bar_height * bar_max
            lines.append("".join("#" if b >= threshold else " " for b in bins))
        name = bot.name[:30]
        print(f"  {name:<30}  {lo:>+7.1f} [{lines[0]}]  {hi:>+7.1f}")
        for line in lines[1:]:
            print(f"  {' ' * 30}         [{line}]")
        print()


# ---------------------------------------------------------------------------
# HTML report
# ---------------------------------------------------------------------------

def generate_html(bots, stats_list, per_bot_sessions, n_sessions, path):
    names = [b.name for b in bots]
    order = sorted(range(len(bots)), key=lambda i: -(stats_list[i]["mean_pnl"] if stats_list[i]["n"] else float("-inf")))

    # Per-bot PnL series for chart (JSON arrays)
    series_js = []
    colors = ["#2196F3", "#F44336", "#4CAF50", "#FF9800", "#9C27B0"]
    for i in range(len(bots)):
        sessions = per_bot_sessions[i]
        pnl_vals = [r["pnl"] for r in sorted(sessions, key=lambda r: (r.get("seed", 0), r.get("row", 0)))]
        color = colors[i % len(colors)]
        series_js.append(f"{{name: {json.dumps(names[i])}, data: {json.dumps(pnl_vals)}, color: {json.dumps(color)}}}")
    series_json = "[" + ", ".join(series_js) + "]"

    rows_html = ""
    for rank, i in enumerate(order, 1):
        s = stats_list[i]
        highlight = ' class="best"' if rank == 1 else ""
        rows_html += f"""
        <tr{highlight}>
            <td>{"★ " if rank == 1 else ""}{names[i]}</td>
            <td>{s["n"]}</td>
            <td class="num {"pos" if s["mean_pnl"] >= 0 else "neg"}">{s["mean_pnl"]:+.3f}</td>
            <td class="num">{s["se_pnl"]:.3f}</td>
            <td class="num {"pos" if s["median_pnl"] >= 0 else "neg"}">{s["median_pnl"]:+.2f}</td>
            <td class="num {"pos" if s["min_pnl"] >= 0 else "neg"}">{s["min_pnl"]:+.1f}</td>
            <td class="num {"pos" if s["max_pnl"] >= 0 else "neg"}">{s["max_pnl"]:+.1f}</td>
            <td class="num">{s["win_rate"]:.0%}</td>
            <td class="num">{s["mean_rank"]:.2f}</td>
            <td class="num">{s["mean_cust"]:.1f}</td>
            <td class="num {"pos" if s["mean_edge"] >= 0 else "neg"}">{s["mean_edge"]:+.3f}</td>
            <td class="num">{s["mean_fees"]:.3f}</td>
            <td class="num {"neg" if s["mean_pen"] > 0 else ""}">{s["mean_pen"]:.3f}</td>
        </tr>"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Arena Results</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: #0f1117; color: #e0e0e0; margin: 0; padding: 24px; }}
  h1 {{ color: #fff; font-size: 1.4em; margin-bottom: 4px; }}
  .subtitle {{ color: #888; font-size: 0.9em; margin-bottom: 24px; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 0.88em; }}
  th {{ background: #1e2130; color: #aaa; text-align: left; padding: 8px 12px; font-weight: 600; border-bottom: 2px solid #333; }}
  td {{ padding: 7px 12px; border-bottom: 1px solid #222; }}
  tr:hover td {{ background: #1a1d2e; }}
  tr.best td {{ background: #1a2a1a; }}
  tr.best:hover td {{ background: #1e301e; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .pos {{ color: #4ade80; }}
  .neg {{ color: #f87171; }}
  #chart-container {{ margin: 24px 0; background: #1e2130; border-radius: 8px; padding: 16px; }}
  canvas {{ display: block; }}
  .legend {{ display: flex; gap: 20px; margin-top: 12px; flex-wrap: wrap; }}
  .legend-item {{ display: flex; align-items: center; gap: 6px; font-size: 0.85em; }}
  .legend-dot {{ width: 12px; height: 12px; border-radius: 50%; flex-shrink: 0; }}
</style>
</head>
<body>
<h1>Arena Results</h1>
<p class="subtitle">{n_sessions} sessions &nbsp;·&nbsp; {len(bots)} bots per session</p>

<div id="chart-container">
  <canvas id="chart" width="900" height="280"></canvas>
  <div class="legend" id="legend"></div>
</div>

<table>
<thead>
<tr>
  <th>Bot</th><th>N</th><th>Mean PnL</th><th>±SE</th><th>Median</th>
  <th>Min</th><th>Max</th><th>Win%</th><th>Avg Rank</th>
  <th>Cust</th><th>Edge</th><th>Fees</th><th>Penalties</th>
</tr>
</thead>
<tbody>
{rows_html}
</tbody>
</table>

<script>
const series = {series_json};

// Draw a simple line chart on the canvas
const canvas = document.getElementById('chart');
const ctx = canvas.getContext('2d');
const W = canvas.width, H = canvas.height;
const PAD = {{ top: 20, right: 20, bottom: 30, left: 60 }};

const allVals = series.flatMap(s => s.data);
const lo = Math.min(...allVals), hi = Math.max(...allVals);
const span = hi - lo || 1;
const maxN = Math.max(...series.map(s => s.data.length));

function px(xi, yi) {{
  const x = PAD.left + (xi / (maxN - 1)) * (W - PAD.left - PAD.right);
  const y = PAD.top + (1 - (yi - lo) / span) * (H - PAD.top - PAD.bottom);
  return [x, y];
}}

// Background
ctx.fillStyle = '#1e2130';
ctx.fillRect(0, 0, W, H);

// Zero line
if (lo < 0 && hi > 0) {{
  const [, zy] = px(0, 0);
  ctx.strokeStyle = '#444';
  ctx.setLineDash([4, 4]);
  ctx.beginPath();
  ctx.moveTo(PAD.left, zy);
  ctx.lineTo(W - PAD.right, zy);
  ctx.stroke();
  ctx.setLineDash([]);
}}

// Y axis labels
ctx.fillStyle = '#666';
ctx.font = '11px monospace';
ctx.textAlign = 'right';
for (let t = 0; t <= 4; t++) {{
  const v = lo + (t / 4) * span;
  const [, y] = px(0, v);
  ctx.fillText((v >= 0 ? '+' : '') + v.toFixed(1), PAD.left - 6, y + 4);
}}

// Lines
series.forEach(s => {{
  if (!s.data.length) return;
  ctx.strokeStyle = s.color;
  ctx.lineWidth = 2;
  ctx.beginPath();
  s.data.forEach((v, i) => {{
    const [x, y] = px(i, v);
    i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
  }});
  ctx.stroke();
  // Dots
  ctx.fillStyle = s.color;
  s.data.forEach((v, i) => {{
    const [x, y] = px(i, v);
    ctx.beginPath();
    ctx.arc(x, y, 3, 0, Math.PI * 2);
    ctx.fill();
  }});
}});

// X axis label
ctx.fillStyle = '#666';
ctx.font = '11px monospace';
ctx.textAlign = 'center';
ctx.fillText('Session', W / 2, H - 4);

// Legend
const legend = document.getElementById('legend');
series.forEach(s => {{
  const item = document.createElement('div');
  item.className = 'legend-item';
  const dot = document.createElement('div');
  dot.className = 'legend-dot';
  dot.style.background = s.color;
  const label = document.createElement('span');
  label.textContent = s.name;
  item.appendChild(dot);
  item.appendChild(label);
  legend.appendChild(item);
}});
</script>
</body>
</html>"""

    Path(path).write_text(html, encoding="utf-8")
    print(f"HTML report written to {path}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("bots", nargs="+", help="2-3 dealer .py files to pit against each other")
    p.add_argument("--params", default="{}", help="JSON params for all bots (same for each), e.g. '{\"base_edge\": 0.08}'")
    p.add_argument("--data", default=str(ROOT / "demo" / "demo_data.csv"))
    p.add_argument("--rules", default=str(ROOT / "demo" / "demo_settlement_rules.csv"))
    p.add_argument("--seeds", default="1-8", help="e.g. 1-8 or 1,2,5")
    p.add_argument("--rows", default="0,300,600,900", help="start rows; e.g. 0-960:80 for 13 windows")
    p.add_argument("--rand-seeds", type=int, default=0, help="generate N random seeds (overrides --seeds)")
    p.add_argument("--rand-rows", type=int, default=0, help="generate N random start rows (overrides --rows)")
    p.add_argument("--interval", default="1", help="seconds per interval (1 = fast; 5 = real timing)")
    p.add_argument("--intervals", default="12", help="RFQ intervals per session")
    p.add_argument("--rfqs", default="3", help="customer RFQs per interval")
    p.add_argument("--opp-edges", default="", metavar="LOW,HIGH",
                   help="if fewer bots than slots, fill remaining slots with example opponents of this edge range")
    p.add_argument("--jobs", type=int, default=max(2, (os.cpu_count() or 4) - 1),
                   help="sessions to run in parallel")
    p.add_argument("--timeout", type=int, default=600, help="seconds before one session is abandoned")
    p.add_argument("--dump", default="", help="write per-session raw results to this JSON file")
    p.add_argument("--html", default="", help="write an HTML report to this file")
    a = p.parse_args()

    bots = [Path(b).resolve() for b in a.bots]
    for b in bots:
        if not b.is_file():
            raise SystemExit(f"bot file not found: {b}")
    if len(bots) < 2:
        raise SystemExit("arena needs at least 2 bot files")
    if len(bots) > MAX_BOTS:
        raise SystemExit(
            f"arena supports at most {MAX_BOTS} bots (the demo exchange has dealer_1 / dealer_2 / dealer_3). "
            f"You passed {len(bots)}."
        )
    a.data = Path(a.data).resolve()
    a.rules = Path(a.rules).resolve()
    for label, path in (("data", a.data), ("rules", a.rules)):
        if not path.is_file():
            raise SystemExit(f"{label} file not found: {path}")

    try:
        params = json.loads(a.params)
        assert isinstance(params, dict)
    except (ValueError, AssertionError):
        raise SystemExit(f"--params must be a JSON object, got {a.params!r}")
    params_list = [params] * len(bots)

    if a.rand_seeds > 0:
        import random
        seeds = sorted(random.sample(range(10, 999), min(a.rand_seeds, 50)))
    else:
        seeds = parse_ints(a.seeds, "seeds")

    if a.rand_rows > 0:
        import random
        possible_rows = list(range(0, 961, 20))
        rows = sorted(random.sample(possible_rows, min(a.rand_rows, len(possible_rows))))
    else:
        rows = parse_ints(a.rows, "rows")

    tasks = [(seed, row) for seed in seeds for row in rows]
    n_tasks = len(tasks)

    names = [b.name for b in bots]
    print(f"\nArena: {' vs '.join(names)}")
    print(f"  {n_tasks} sessions ({len(seeds)} seeds × {len(rows)} start rows), {a.jobs} at a time")
    print(f"  data={a.data.name}  rfqs={a.rfqs}  interval={a.interval}s  intervals={a.intervals}")
    print()

    def run_task(task):
        seed, row = task
        return one_session(bots, params_list, seed, row, a)

    with ThreadPoolExecutor(max_workers=a.jobs) as pool:
        results = list(pool.map(run_task, tasks))

    # Separate errors from successful sessions
    errors = [r for r in results if isinstance(r, dict) and "error" in r and len(r) <= 3]
    ok_sessions = [r for r in results if isinstance(r, dict) and "error" not in r]

    for e in errors[:3]:
        print(f"FAILED seed={e.get('seed')} row={e.get('row')}: {e.get('error')}")
    if errors:
        print(f"  {len(errors)} session(s) failed out of {n_tasks}")

    if not ok_sessions:
        raise SystemExit("no session completed successfully; see failures above")

    # Collect per-bot session results
    per_bot = {i: [] for i in range(len(bots))}
    for session in ok_sessions:
        for bot_idx, res in session.items():
            per_bot[bot_idx].append(res)

    stats_list = [aggregate(per_bot[i]) for i in range(len(bots))]
    print_table(bots, stats_list, len(ok_sessions))
    print_pnl_distributions(bots, per_bot)

    if a.dump:
        dump_path = Path(a.dump)
        dump_path.parent.mkdir(parents=True, exist_ok=True)
        dump_data = {
            "bots": [str(b) for b in bots],
            "sessions": ok_sessions,
            "errors": errors,
            "stats": stats_list,
        }
        dump_path.write_text(json.dumps(dump_data, indent=2))
        print(f"Per-session data written to {a.dump}")

    if a.html:
        generate_html(bots, stats_list, per_bot, len(ok_sessions), a.html)


if __name__ == "__main__":
    main()
