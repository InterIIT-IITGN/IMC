"""Tables for round8/agents/impact/README.md from the bench outputs (paired by session).

    python -m round8.agents.impact.report
"""
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SEATS = {"60000": 14, "60001": 5, "60002": 19, "60003": 23, "60004": 10, "60005": 1}


def load(name):
    for f in (HERE / f"{name}.json", HERE / f"{name}.json.partial.json"):
        if f.exists():
            d = json.loads(f.read_text())
            if "per_session" in d:
                return {v: {s: x for s, x in r.items()} for v, r in d["per_session"].items()}, d.get("rows", {})
            return {v: e["res"] for v, e in d.items()}, {}
    return None, {}


def book(o):
    return o["inventory_pnl"] - o["impact_cost"]


def paired(name, base="baseline"):
    ps, rows = load(name)
    if ps is None or base not in ps:
        print(f"{name}: no data"); return
    B = ps[base]
    print(f"\n### {name} (paired vs {base})")
    print("| variant | n | PnL | diff (se) | ahead | fills | notional | impact | book | flow edge | fees | points (ranks) |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
    for v, R in ps.items():
        seeds = sorted(set(R) & set(B))
        if not seeds:
            continue
        o = [R[s]["ours"] for s in seeds]; ob = [B[s]["ours"] for s in seeds]
        d = np.array([a["pnl"] - b["pnl"] for a, b in zip(o, ob)])
        se = d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else float("nan")
        r = [x for x in rows.get(v, []) if x.get("bot") == "ours"]
        pts = f"{r[0]['pts'][3]:.0f} {tuple(r[0]['ranks'])}" if r else ""
        m = lambda k: np.mean([x[k] for x in o])
        print(f"| {v} | {len(seeds)} | {m('pnl') / 1e3:.1f}k | {d.mean() / 1e3:+.1f}k ({se / 1e3:.1f}k) | {(d > 0).sum()}/{len(d)} | "
              f"{m('n_fill'):.0f} | {m('notional') / 1e6:.1f}M | {m('impact_cost') / 1e3:.0f}k | "
              f"{np.mean([book(x) for x in o]) / 1e3:.0f}k | {m('edge_fair') / 1e3:.0f}k | {m('fees') / 1e3:.0f}k | {pts} |")


def per_seat(name, variants=("baseline", "trk_split")):
    ps, _ = load(name)
    if ps is None:
        return
    print(f"\n{name} per session (seat): " + ", ".join(variants))
    for s in sorted(SEATS):
        vals = [ps[v][s]["ours"]["pnl"] / 1e3 if v in ps and s in ps[v] else float("nan") for v in variants]
        print(f"  {s} ({SEATS[s]:2d}): " + "  ".join(f"{x:7.1f}k" for x in vals))


def settings(var="baseline"):
    a, _ = load("b1"); l, _ = load("x2_live")
    if a is None or l is None or var not in a or var not in l:
        return
    print(f"\n### {var}: arena8 default open vs live open (same sessions and seats)")
    print("| seed (seat) | PnL default | PnL live open | book default | book live | impact default | impact live | flow edge default | flow edge live |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    ds = []
    for s in sorted(set(a[var]) & set(l[var])):
        x, y = a[var][s]["ours"], l[var][s]["ours"]
        ds.append(y["pnl"] - x["pnl"])
        print(f"| {s} ({SEATS[s]}) | {x['pnl'] / 1e3:.1f}k | {y['pnl'] / 1e3:.1f}k | {book(x) / 1e3:.0f}k | {book(y) / 1e3:.0f}k | "
              f"{x['impact_cost'] / 1e3:.0f}k | {y['impact_cost'] / 1e3:.0f}k | {x['edge_fair'] / 1e3:.0f}k | {y['edge_fair'] / 1e3:.0f}k |")
    d = np.array(ds)
    if len(d) > 1:
        print(f"live open - default: {d.mean() / 1e3:+.1f}k (se {d.std(ddof=1) / np.sqrt(len(d)) / 1e3:.1f}k), {len(d)} sessions")


def field_shift():
    a, _ = load("b1"); l, _ = load("x2_live")
    if a is None or l is None:
        return
    seeds = sorted(set(a["baseline"]) & set(l["baseline"]))
    labs = list(a["baseline"][seeds[0]])
    rows = []
    for lab in labs:
        x = np.mean([a["baseline"][s][lab]["pnl"] for s in seeds]) / 1e3
        y = np.mean([l["baseline"][s][lab]["pnl"] for s in seeds]) / 1e3
        rows.append((y, lab, x))
    print(f"\n### the field, default vs live open ({len(seeds)} sessions, ours = baseline)")
    print("| bot | default | live open |\n| --- | ---: | ---: |")
    for y, lab, x in sorted(rows, reverse=True):
        print(f"| {lab} | {x:.1f}k | {y:.1f}k |")


if __name__ == "__main__":
    paired("b1"); per_seat("b1")
    paired("x2_live"); per_seat("x2_live", ("baseline", "trk_split", "split_only"))
    paired("x3_last_live"); paired("b2_last")
    settings("baseline"); settings("trk_split")
    field_shift()
