"""Run the web app's arena headless, with every bot in the same sessions.

Uses web/server.py's own `_arena_session` (real exchange + websocket runners via demo/arena_exchange.py),
so each session is exactly what the dashboard's Arena tab runs. Two additions:
  * seats are rotated each session (bot order -> dealer_1..dealer_N), since the dashboard always puts
    the same bot in the same seat;
  * a competition-points table (PnL rank 100, notional rank 50, orders rank 50; zero if mean PnL <= 0).

    python eval/web_arena.py --bots v2=strategies/sayeed_r1_v2.py,v3=strategies/sayeed_v3.py,... \
        --data demo/demo_data_holdout.csv --seeds 1-4 --rows 0-960:80 --out eval/out/arena_holdout.json
"""
import argparse
import json
import statistics as st
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "web"))
sys.path.insert(0, str(ROOT))
import server  # noqa: E402  (web/server.py)


def ints(text):
    out = []
    for part in text.split(","):
        if "-" in part:
            span, _, step = part.partition(":")
            lo, hi = span.split("-")
            out += list(range(int(lo), int(hi) + 1, int(step or 1)))
        elif part:
            out.append(int(part))
    return out


def points(means, values_by_bot, p=100.0):
    """Rank-based points: ((N - r)/N)^2 * P with r = 0 for first; gated on positive mean PnL."""
    names = list(means)
    n = len(names)

    def rank_pts(metric, weight):
        order = sorted(names, key=lambda b: -metric[b])
        return {b: weight * ((n - order.index(b)) / n) ** 2 for b in names}

    a = rank_pts(means, p)
    b = rank_pts(values_by_bot["notional"], p / 2)
    c = rank_pts(values_by_bot["cust"], p / 2)
    return {k: ((a[k] + b[k] + c[k]) if means[k] > 0 else 0.0, a[k], b[k], c[k]) for k in names}


def summarise(names, sessions):
    rows = {}
    for name in names:
        rs = [s[name] for s in sessions if name in s]
        pnl = [r["pnl"] for r in rs]
        sd = st.pstdev(pnl) if len(pnl) > 1 else 0.0
        rows[name] = {
            "n": len(rs), "pnl": st.mean(pnl), "se": sd / len(pnl) ** 0.5, "sd": sd,
            "pos": sum(x > 0 for x in pnl) / len(pnl), "min": min(pnl),
            "first": sum(r["first"] for r in rs) / len(rs), "rank": st.mean(r["rank"] for r in rs),
            "cust": st.mean(r["cust"] for r in rs), "notional": st.mean(r["notional"] for r in rs),
            "edge": st.mean(r["edge"] for r in rs), "fees": st.mean(r["fees"] for r in rs),
            "pen": st.mean(r["pen"] for r in rs),
        }
    pts = points({k: v["pnl"] for k, v in rows.items()},
                 {"notional": {k: v["notional"] for k, v in rows.items()},
                  "cust": {k: v["cust"] for k, v in rows.items()}})
    for k in rows:
        rows[k]["points"], rows[k]["A"], rows[k]["B"], rows[k]["C"] = pts[k]
    return rows


def table(rows):
    lines = ["| # | Bot | Points | PnL ± SE | % sessions > 0 | worst | 1st-place % | avg rank | orders | notional | edge | fees | penalties |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    order = sorted(rows, key=lambda k: (-rows[k]["points"], -rows[k]["pnl"]))
    for i, k in enumerate(order, 1):
        r = rows[k]
        lines.append(f"| {i} | {k} | {r['points']:.0f} | {r['pnl']:+.2f} ± {r['se']:.2f} | {100 * r['pos']:.0f} | "
                     f"{r['min']:+.1f} | {100 * r['first']:.0f} | {r['rank']:.1f} | {r['cust']:.1f} | "
                     f"{r['notional']:.0f} | {r['edge']:+.2f} | {r['fees']:.2f} | {r['pen']:.2f} |")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bots", required=True, help="name=path,name=path,...")
    ap.add_argument("--data", default="demo/demo_data_holdout.csv")
    ap.add_argument("--rules", default="demo/demo_settlement_rules.csv")
    ap.add_argument("--seeds", default="1-4")
    ap.add_argument("--rows", default="0-960:80")
    ap.add_argument("--rfqs", default="3")
    ap.add_argument("--intervals", default="12")
    ap.add_argument("--interval", default="1")
    ap.add_argument("--no-rotate", action="store_true", help="fixed seats, exactly like the dashboard")
    ap.add_argument("--zip", action="store_true", help="pair seeds with rows one-to-one instead of all combinations")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    bots = [tuple(x.split("=", 1)) for x in a.bots.split(",")]
    names = [n for n, _ in bots]
    cfg = {"data": str((ROOT / a.data).resolve()), "rules": str((ROOT / a.rules).resolve()),
           "rfqs": a.rfqs, "intervals": a.intervals, "interval": a.interval}
    tasks = (list(zip(ints(a.seeds), ints(a.rows))) if a.zip
             else [(s, r) for s in ints(a.seeds) for r in ints(a.rows)])
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = json.loads(out.read_text()) if out.is_file() else {"sessions": [], "errors": []}
    have = {(s["_seed"], s["_row"]) for s in done["sessions"]}
    k = len(bots)
    for j, (seed, row) in enumerate(tasks):
        if (seed, row) in have:
            continue
        shift = 0 if a.no_rotate else (j % k)
        seated = bots[shift:] + bots[:shift]
        t0 = time.time()
        res = server._arena_session([str((ROOT / p).resolve()) for _, p in seated], [{}] * k, seed, row, cfg)
        if "error" in res:
            done["errors"].append({"seed": seed, "row": row, "error": res["error"]})
            print(f"[{j + 1}/{len(tasks)}] seed={seed} row={row} ERROR {res['error']}", flush=True)
        else:
            sess = {"_seed": seed, "_row": row, "_shift": shift}
            for i, (name, _) in enumerate(seated):
                if i in res:
                    sess[name] = res[i]
            if len(sess) - 3 < k:
                done["errors"].append({"seed": seed, "row": row, "error": f"only {len(sess) - 3} of {k} dealers"})
            done["sessions"].append(sess)
            best = max(names, key=lambda n: sess.get(n, {}).get("pnl", -1e9))
            print(f"[{j + 1}/{len(tasks)}] seed={seed} row={row} {time.time() - t0:.0f}s  best={best} "
                  f"{sess[best]['pnl']:+.2f}", flush=True)
        out.write_text(json.dumps(done))
    rows = summarise(names, done["sessions"])
    done["summary"] = rows
    out.write_text(json.dumps(done, indent=1))
    print(f"\n{len(done['sessions'])} sessions, {len(done['errors'])} errors, data={Path(a.data).name}, rfqs={a.rfqs}\n")
    print(table(rows))


if __name__ == "__main__":
    main()
