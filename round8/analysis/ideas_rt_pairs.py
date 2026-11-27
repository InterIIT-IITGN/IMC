"""E15 real-time fields: paired differences of every variant vs its own bot default over the completed sessions.

    python3 round8/analysis/ideas_rt_pairs.py round8/results/ideas/bt_e15a      (standard library only)
Bases: in bt_e15a best_r8 (B_*), harsh_v1 (H_*); in bt_e15b raj_v3 (R_*), best_r8_qa3 (Q_*).
Per variant: n sessions, mean PnL, paired diff (se, t), diff in customer orders and notional per session (t), and the share of
sessions it is ahead. Health: tick lateness p50 of the sessions (the machine check; E12 16.7 ms)."""
import glob
import json
import math
import sys
from pathlib import Path

BASES = {"B": "best_r8", "H": "harsh_v1", "R": "raj_v3", "Q": "best_r8_qa3"}


def stats(d):
    n = len(d)
    if n < 2:
        return (d[0] if d else float("nan")), float("nan"), float("nan")
    m = sum(d) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1))
    se = sd / math.sqrt(n)
    return m, se, (m / se if se else 0.0)


def main(out):
    S = []
    lat = []
    for f in sorted(glob.glob(str(Path(out) / "s*" / "summary.json"))):
        try:
            j = json.load(open(f))
        except Exception:
            continue
        if j.get("status") != "completed" or not j.get("dealers"):
            continue
        S.append(j["dealers"])
        tl = j.get("tick_lateness") or {}
        if isinstance(tl, dict) and tl.get("p50_ms") is not None:
            lat.append(tl["p50_ms"])
    print(f"# {out}: {len(S)} completed sessions\n")
    if lat:
        lat.sort()
        print(f"tick lateness p50 across sessions: median {lat[len(lat) // 2]}, max {lat[-1]} ms (E12 16.7, E14 ~43 under load)\n")
    if not S:
        return
    names = list(S[0])
    print("| variant | base | n | mean PnL | diff | se | t | ahead | d orders (t) | d notional M (t) | mean orders | mean notional M |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for v in names:
        pre = v.split("_")[0]
        base = BASES.get(pre) if "_" in v and v not in BASES.values() else None
        rows = [s for s in S if v in s and (base is None or base in s)]
        pn = [s[v]["pnl"] for s in rows]
        od = [s[v].get("customer_trades", 0) for s in rows]
        nt = [s[v].get("customer_notional", 0) / 1e6 for s in rows]
        if base is None:
            if v in BASES.values():
                print(f"| **{v}** | | {len(rows)} | {sum(pn) / len(pn):,.0f} | | | | | | | {sum(od) / len(od):,.0f} | {sum(nt) / len(nt):.2f} |")
            continue
        dp = [s[v]["pnl"] - s[base]["pnl"] for s in rows]
        do = [s[v].get("customer_trades", 0) - s[base].get("customer_trades", 0) for s in rows]
        dn = [(s[v].get("customer_notional", 0) - s[base].get("customer_notional", 0)) / 1e6 for s in rows]
        m, se, t = stats(dp); mo, _, to = stats(do); mn, _, tn = stats(dn)
        ah = sum(x > 0 for x in dp) / len(dp)
        print(f"| {v} | {base} | {len(rows)} | {sum(pn) / len(pn):,.0f} | {m:+,.0f} | {se:,.0f} | {t:+.1f} | {ah:.2f} | {mo:+,.0f} ({to:+.1f}) | "
              f"{mn:+.2f} ({tn:+.1f}) | {sum(od) / len(od):,.0f} | {sum(nt) / len(nt):.2f} |")


if __name__ == "__main__":
    main(sys.argv[1])
