"""Paired per-session table of the `ours` slot from an arena8 bench checkpoint (OUT.partial.json) or final file, with
our seat per session, PnL decomposition and the paired difference to the first (base) variant.

    python round8/agents/book/peek.py round8/agents/book/b1.json [--base BASE] [--seats '{"61000": 5, ...}']
"""
import argparse
import json
from pathlib import Path

import numpy as np


def load(path):
    p = Path(path)
    if p.exists() and not str(p).endswith(".partial.json"):
        d = json.loads(p.read_text())
        if "per_session" in d:
            return {v: {int(s): x for s, x in r.items()} for v, r in d["per_session"].items()}, d
    ck = Path(str(p) + ".partial.json") if not str(p).endswith(".partial.json") else p
    d = json.loads(ck.read_text())
    return {v: {int(s): x for s, x in e["res"].items()} for v, e in d.items()}, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file"); ap.add_argument("--base", default=None); ap.add_argument("--seats", default=None)
    ap.add_argument("--detail", action="store_true")
    a = ap.parse_args()
    V, full = load(a.file)
    seats = json.loads(a.seats) if a.seats else {}
    if not seats and full is not None:
        try:
            seats = json.loads(full["args"]["opts"]).get("seat_map", {})
        except Exception:
            seats = {}
    base = a.base or list(V)[0]
    B = V[base]
    keys = ["pnl", "inventory_pnl", "impact_cost", "fees", "edge_fair", "ex_units", "n_fill", "notional"]
    print(f"base {base}; sessions per variant: " + ", ".join(f"{v} {len(r)}" for v, r in V.items()))
    for v, R in V.items():
        ss = sorted(set(R) & set(B))
        if not ss:
            continue
        d = np.array([R[s]["ours"]["pnl"] - B[s]["ours"]["pnl"] for s in ss])
        se = d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else float("nan")
        m = {k: np.mean([R[s]["ours"][k] for s in ss]) for k in keys}
        mb = {k: np.mean([B[s]["ours"][k] for s in ss]) for k in keys}
        print(f"{v:12s} n={len(ss)} pnl {m['pnl']:9.0f} diff {d.mean():+8.0f} (se {se:6.0f}, ahead {(d > 0).mean():.2f}) "
              f"inv {m['inventory_pnl'] - mb['inventory_pnl']:+8.0f} impact {m['impact_cost'] - mb['impact_cost']:+8.0f} "
              f"fees {m['fees'] - mb['fees']:+7.0f} flowedge {m['edge_fair'] - mb['edge_fair']:+7.0f} "
              f"ex_units {m['ex_units'] - mb['ex_units']:+8.0f} fills {m['n_fill'] - mb['n_fill']:+6.0f} "
              f"notional {(m['notional'] - mb['notional']) / 1e6:+6.2f}M")
        if a.detail:
            for s in ss:
                o = R[s]["ours"]; b = B[s]["ours"]
                print(f"     seed {s} seat {seats.get(str(s), '?'):>2}: pnl {o['pnl']:9.0f} ({o['pnl'] - b['pnl']:+8.0f}) "
                      f"impact {o['impact_cost']:8.0f} ex_units {o['ex_units']:8.0f} fills {o['n_fill']:5.0f}")


if __name__ == "__main__":
    main()
