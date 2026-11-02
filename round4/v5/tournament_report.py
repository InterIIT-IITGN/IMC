"""Summarise the all-bots R4 tournaments: Kalp's tester dump (--kalp) and Raj's original arena outputs (--raj).

    python -m round4.v5.tournament_report --kalp out/v5/tournament/kalp_main.json \
        --raj out/v5/tournament/raj_fit.json out/v5/tournament/raj_volatile.json ...

Kalp's tester: every (population x round) is one scored 23-team round (21 bots + generated rivals); per bot the mean,
sd and min of its points over those rounds, mean - sd, mean PnL, orders, notional, PnL / volume / orders places and
eligibility. Raj's arena: one scored round per scenario over all 21 bots (no generated rivals), squared rule with N = 21.
"""
import argparse
import json
import statistics as st


def kalp(path):
    d = json.load(open(path))
    rows = {}
    for cell, bots in d.items():
        for bot, rounds in bots.items():
            for r in rounds:
                rows.setdefault(bot, []).append((cell, r))
    out = []
    for bot, rs in rows.items():
        pts = [r["total"] for _, r in rs]
        out.append({"bot": bot, "mean": st.mean(pts), "sd": st.pstdev(pts), "min": min(pts),
                    "pnl": st.mean(r["avg_pnl"] for _, r in rs), "orders": st.mean(r["orders"] for _, r in rs),
                    "notional": st.mean(r["notional"] for _, r in rs),
                    "rk": tuple(round(st.mean([r[k] for _, r in rs if r[k]] or [99]), 1) for k in ("rk_pnl", "rk_vol", "rk_ord")),
                    "elig": sum(r["eligible"] for _, r in rs) / len(rs), "stops": sum(r["stopped"] for _, r in rs),
                    "pen": sum(r["pen"] for _, r in rs), "n": len(rs)})
    out.sort(key=lambda x: -(x["mean"] - x["sd"]))
    print(f"Kalp's tester ({path}): {out[0]['n']} scored rounds per bot (cells: {', '.join(d)})")
    print(f"{'#':>2s} {'bot':24s} {'mean':>6s} {'sd':>5s} {'min':>5s} {'mean-sd':>7s} {'PnL/sess':>9s} {'orders':>7s} {'notional':>9s} {'avg place P/V/O':>16s} {'elig':>5s} {'stops':>5s}")
    for i, x in enumerate(out, 1):
        print(f"{i:2d} {x['bot']:24s} {x['mean']:6.0f} {x['sd']:5.0f} {x['min']:5.0f} {x['mean'] - x['sd']:7.0f} {x['pnl']:9.0f} "
              f"{x['orders']:7.0f} {x['notional'] / 1e6:8.2f}m {str(x['rk']):>16s} {x['elig']:5.0%} {x['stops']:5d}")
    return out


def raj(paths):
    tab = {}
    for p in paths:
        d = json.load(open(p))
        sc = d["spec"]["scenario"]
        s = d["summary"]
        for bot, v in s["stats"].items():
            tab.setdefault(bot, {})[sc] = (s["pdf_squared"][bot]["total_points"], v["mean_pnl"], v["loss_fraction"], v["stops"],
                                          v["penalties_paid"], v["max_call_ms"])
    scen = list(next(iter(tab.values())).keys())
    rows = []
    for bot, c in tab.items():
        pts = [c[s][0] for s in scen]
        rows.append((bot, pts, st.mean(pts), st.pstdev(pts), [c[s][1] for s in scen], sum(c[s][3] for s in scen),
                     max(c[s][5] for s in scen)))
    rows.sort(key=lambda r: -(r[2] - r[3]))
    print(f"\nRaj's original arena: all bots in one field (N = {len(tab)}), squared rule; scenarios {scen}")
    print(f"{'#':>2s} {'bot':24s} " + " ".join(f"{s[:10]:>10s}" for s in scen) + f" {'mean':>6s} {'sd':>5s} {'mean-sd':>7s} | mean PnL per scenario")
    for i, (bot, pts, m, sd, pnl, stops, ms) in enumerate(rows, 1):
        print(f"{i:2d} {bot:24s} " + " ".join(f"{p:10.0f}" for p in pts) + f" {m:6.0f} {sd:5.0f} {m - sd:7.0f} | "
              + " ".join(f"{x / 1e3:7.1f}k" for x in pnl) + (f"  stops {stops}" if stops else ""))
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--kalp", default=None)
    ap.add_argument("--raj", nargs="*", default=[])
    a = ap.parse_args()
    if a.kalp:
        kalp(a.kalp)
    if a.raj:
        raj(a.raj)
