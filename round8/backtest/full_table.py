"""Full per-bot table of a real-time backtest folder: PnL, flow, exchange use, costs, health, latency, races, points.

    python round8/backtest/full_table.py round8/results/bt_final10 [--us harsh]

Per-session means over the completed sessions (summary.json), points / P(1st) from backtest.py report, exchange races
(first to trade at the interval open, lag behind the first trader) from race_stats.py. Run where numpy is installed.
"""
import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def mean(x):
    return sum(x) / len(x) if x else float("nan")


def med(x):
    x = sorted(x)
    return x[len(x) // 2] if x else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--us", default="harsh")
    a = ap.parse_args()
    out = Path(a.out)
    S = [json.loads(p.read_text()) for p in sorted(out.glob("s*/summary.json"))]
    n = len(S)
    names = list(S[0]["dealers"])
    # points and P(1st) from the backtester's own report
    rep = subprocess.run([sys.executable, str(ROOT / "round8/backtest/backtest.py"), "report", "--out", str(out), "--us", a.us],
                         capture_output=True, text=True).stdout
    pts = {}
    for line in rep.splitlines():
        m = re.match(r"\s*(\d+)\s+(\S+)\s+(-?[\d,]+)\s+([\d,]+)\s+([\d,.]+)\s+([\d,]+)\s+([\d.]+)\s+(\S+)\s+([\d.]+)", line)
        if m and m.group(2) in names:
            pts[m.group(2)] = (int(m.group(1)), float(m.group(7)), m.group(8), float(m.group(9)))
    races = {}
    rs = subprocess.run([sys.executable, str(ROOT / "round8/backtest/race_stats.py"), str(out)], capture_output=True, text=True).stdout
    for line in rs.splitlines():
        m = re.match(r"(\S+)\s+(\d+)\s+([\d.]+)%\s+(\d+)ms\s+(\d+)ms\s+([\d,]+)\s+(\d+)", line)
        if m and m.group(1) in names:
            races[m.group(1)] = (float(m.group(3)), int(m.group(4)), int(m.group(6).replace(",", "")) / n, int(m.group(7)))

    rows = []
    for nm in names:
        D = [s["dealers"][nm] for s in S]
        pnl = [d["pnl"] for d in D]
        sd = math.sqrt(sum((x - mean(pnl)) ** 2 for x in pnl) / (n - 1)) if n > 1 else float("nan")
        r = [d.get("reaction") or {} for d in D]
        rows.append({
            "bot": nm, "rank": pts.get(nm, (99,))[0], "points": pts.get(nm, (0, 0.0))[1], "band": pts.get(nm, (0, 0, ""))[2],
            "p1": pts.get(nm, (0, 0, "", 0.0))[3],
            "pnl": mean(pnl), "se": sd / math.sqrt(n), "p_pos": sum(x > 0 for x in pnl) / n, "worst": min(pnl),
            "orders": mean([d["customer_trades"] for d in D]), "cnot": mean([d["customer_notional"] for d in D]),
            "ex_tr": mean([d["exchange_trades"] for d in D]), "ex_not": mean([d["exchange_notional"] for d in D]),
            "fees": mean([d["fees_paid"] for d in D]), "pen": mean([d["penalties_paid"] for d in D]),
            "breach": sum(d["breach_count"] for d in D), "halt": sum(bool(d["halted"]) for d in D),
            "rej": mean([d.get("reject_lines", 0) for d in D]), "skip": mean([d.get("skipped_updates", 0) for d in D]),
            "slow": sum(d.get("slow_warnings", 0) for d in D), "stops": sum(d.get("stopped") is not None for d in D),
            "reconn": sum(d.get("reconnects", 0) for d in D),
            "re50": med([x.get("p50_ms", float("nan")) for x in r]), "re99": max([x.get("p99_ms", 0) for x in r]),
            "first": races.get(nm, (float("nan"),))[0], "lag": races.get(nm, (0, float("nan")))[1],
            "units": races.get(nm, (0, 0, float("nan")))[2], "cpu": races.get(nm, (0, 0, 0, float("nan")))[3],
        })
    rows.sort(key=lambda x: x["rank"])
    print(f"{n} completed sessions ({S[0]['intervals']} intervals each); per-session means unless noted. "
          f"Points: PS rule, N = 23, P = 2,500, with the 5-95 % bootstrap band.\n")
    print("Ranking, PnL and customer flow")
    print("| # | bot | points | 5-95 % | P(1st) | mean PnL | se | P(PnL > 0) | worst session | orders filled | customer notional | notional / order |")
    print("|---:|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for x in rows:
        print(f"| {x['rank']} | {x['bot']} | {x['points']:,.0f} | {x['band']} | {x['p1']:.2f} | {x['pnl']:,.0f} | {x['se']:,.0f} | "
              f"{x['p_pos']:.2f} | {x['worst']:,.0f} | {x['orders']:,.0f} | {x['cnot'] / 1e6:,.2f}M | {x['cnot'] / max(x['orders'], 1):,.0f} |")
    print("\nExchange use, costs and races")
    print("| bot | exchange trades | exchange notional | exchange units | fees | penalties | breaches (total) | halts | first at open | lag p50 behind 1st | worker CPU s |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for x in rows:
        print(f"| {x['bot']} | {x['ex_tr']:,.0f} | {x['ex_not'] / 1e6:,.1f}M | {x['units']:,.0f} | {x['fees']:,.0f} | {x['pen']:,.0f} | "
              f"{x['breach']} | {x['halt']} | {x['first']:.1f} % | {x['lag']} ms | {x['cpu']} |")
    print("\nHealth and latency (reaction = price broadcast -> trade arrival; median of session p50, worst p99)")
    print("| bot | reaction p50 | reaction p99 | rejected / session | skipped updates / session | slow warnings | stops | reconnects |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    for x in rows:
        print(f"| {x['bot']} | {x['re50']:.0f} ms | {x['re99']:.0f} ms | {x['rej']:,.0f} | {x['skip']:,.0f} | {x['slow']} | {x['stops']} | {x['reconn']} |")
    tl = [s.get("tick_lateness") or {} for s in S]
    busy = [s["cpu"]["usage_usec"] / 1e6 / s["wall_s"] for s in S if s.get("cpu") and s.get("wall_s")]
    thr = [s["cpu"]["nr_throttled"] / max(s["cpu"]["nr_periods"], 1) for s in S if s.get("cpu")]
    print(f"\nMachine: exchange tick lateness p50 (median over sessions) {med([t.get('p50_ms', float('nan')) for t in tl]):.1f} ms, "
          f"worst p99 {max([t.get('p99_ms', 0) for t in tl]):.1f} ms; CPU busy {mean(busy):.2f} of 6, throttled {mean(thr) * 100:.1f} % of periods")

if __name__ == "__main__":
    main()
