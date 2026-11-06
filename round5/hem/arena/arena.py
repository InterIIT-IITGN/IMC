"""Round 4 arena: every candidate bot in the SAME sessions (they compete for the RFQs), the rest of the 23 teams filled with rivals
from a round5/hem/sim/points.py population, points scored over all 23 teams with the competition formula (P = 1,000 per round).

    python round5/hem/arena/arena.py BOT [BOT ...] --pop competitive,volwar --mode synthetic,holdout --limits abs --rounds 2 --sessions 30
    python round5/hem/arena/arena.py 'round5/hem/strategies/x.py:{"edge": 0.05}' round5/hem/strategies/y.py --pop all --limits abs,vol

Bot specs: a path, or path:{json params} (labels must be unique; a repeated file gets its params in the label). One "cell" is
population x source x limit mode; each cell plays rounds x sessions sessions, sessions are grouped into `--rounds` simulated rounds
and every round is scored once (average PnL over its sessions, customer notional and filled RFQs summed over its sessions).

    --pop        naive, competitive, volwar, sleepy, hogwar, or all           (rival field, see round5/hem/sim/points.py)
    --mode       synthetic (random-walk legs + AR(1) gaps fitted on TRAIN rows 0-1800 only; typed customers push the price) and/or
                 holdout (windows of the reserved rows 2401-3000 of r5_data.csv + their real RFQs; max 59 intervals per session)
    --limits     abs: customers' hidden limit is 0.05-0.25 price units from the exchange price, as r4/r4_exchange.py;
                 vol: the same fractions of the product's per-interval vol (matters a lot for the expensive formula products)
    --customers  clean / default / strong: how far smart/dumb customers push the fair value after an RFQ (synth only)
    --intervals  intervals per session (default 10; the real round may differ)

Output per cell: POINTS (mean over rounds, max 2000), sd and min over rounds, pnl/vol/ord point components, mean per-session PnL
(rivals' side income excluded for candidates, they have none), orders and notional per session, places (1 = best of 23) in the
three rankings, eligibility % (rounds with positive average PnL), stopped = sessions in which the bot raised or timed out.
Then the leaderboard over all cells: mean points, worst cell, mean PnL, mean volume / orders place, eligibility.
"""
import argparse
import json
from pathlib import Path
import statistics as st
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from round5.hem.sim import points as pts  # noqa: E402
from round5.hem.sim import r5sim as S  # noqa: E402
from round5.hem.sim.splits import MAX_HOLDOUT_INTERVALS  # noqa: E402

MODES = {"synthetic": "synth", "holdout": "replay"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bots", nargs="+")
    ap.add_argument("--pop", default="competitive,volwar")
    ap.add_argument("--mode", default="synthetic",
                    help="synthetic (fitted on train rows 0-1800 only, any session length) and/or holdout (replay of the reserved "
                         "rows 2401-3000 with their real RFQs; sessions capped at %d intervals). Comma-separate to run both." % MAX_HOLDOUT_INTERVALS)
    ap.add_argument("--limits", default="abs")
    ap.add_argument("--customers", default="default")
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--sessions", type=int, default=30)
    ap.add_argument("--intervals", type=int, default=S.INTERVALS)
    ap.add_argument("--income", type=float, default=pts.INCOME,
                    help="scale of the rivals' unsimulated side-book PnL per session (default %(default)s): sets the PnL ranking only")
    ap.add_argument("--seed0", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=0, help="worker processes (default: all cores)")
    ap.add_argument("--dump", default="", help="write the per-cell, per-round results as JSON")
    a = ap.parse_args()
    cands = [pts.parse_bot(b) for b in a.bots]
    if len({c[0] for c in cands}) != len(cands):
        raise SystemExit("duplicate bot labels")
    pops = pts.POPULATIONS if a.pop == "all" else tuple(a.pop.split(","))
    last = [0]

    def prog(d, t):
        if d - last[0] >= max(1, t // 20):
            last[0] = d
            print(f"\r  {d}/{t} sessions", end="", flush=True, file=sys.stderr)
    res = pts.evaluate(cands, pops, tuple(MODES[m] for m in a.mode.split(",")), tuple(a.limits.split(",")), a.customers, a.rounds, a.sessions,
                       a.seed0, a.jobs, a.intervals, prog, a.income)
    print(file=sys.stderr)
    if "holdout" in a.mode and a.intervals > MAX_HOLDOUT_INTERVALS:
        print(f"note: holdout sessions are capped at {MAX_HOLDOUT_INTERVALS} intervals (the reserved rows hold 600 ticks); "
              f"synthetic cells use {a.intervals}", file=sys.stderr)
    print(f"{len(cands)} candidate(s) + {pts.N_TEAMS - len(cands)} rivals in shared sessions; {a.rounds} rounds x {a.sessions} sessions x "
          f"{a.intervals} intervals; customers={a.customers}; points per round, max 2000")
    f = lambda x: f"{x:.0f}" if x is not None else "-"
    board = {}
    for cell, d in res.items():
        print(f"\n[pop {cell[0]} | {'holdout' if cell[1] == 'replay' else 'synthetic'} | limits {cell[2]}]")
        print(f"{'bot':<40}{'POINTS':>7}{'sd':>6}{'min':>6}{'pnl':>6}{'vol':>6}{'ord':>6}{'avgPnL':>9}{'orders':>8}{'notional':>10}"
              f"{'rkP':>5}{'rkV':>5}{'rkO':>5}{'elig%':>6}{'stop':>5}")
        for lab, rs in sorted(d.items(), key=lambda kv: -pts.summarise(kv[1])["total"]):
            o = pts.summarise(rs)
            board.setdefault(lab, []).append(o)
            print(f"{lab[:40]:<40}{o['total']:>7.0f}{o['sd']:>6.0f}{o['min']:>6.0f}{o['pnl']:>6.0f}{o['vol']:>6.0f}{o['ord']:>6.0f}"
                  f"{o['avg_pnl']:>9.1f}{o['orders']:>8.1f}{o['notional']:>10.0f}{f(o['rk_pnl']):>5}{f(o['rk_vol']):>5}"
                  f"{f(o['rk_ord']):>5}{o['elig']:>6.0f}{o['stopped']:>5}")
        any_o = pts.summarise(next(iter(d.values())))
        print(f"  best eligible rival per session: {any_o['riv_ord']:.0f} orders, notional {any_o['riv_vol']:.0f}")
    print(f"\n[leaderboard over {len(next(iter(res.values())) and res)} cells]")
    print(f"{'bot':<40}{'MEAN PTS':>9}{'worst cell':>11}{'mean PnL':>10}{'vol place':>10}{'ord place':>10}{'elig%':>7}")
    mean = lambda xs: st.mean(xs) if xs else None
    for lab, os_ in sorted(board.items(), key=lambda kv: -st.mean(o["total"] for o in kv[1])):
        rv = [o["rk_vol"] for o in os_ if o["rk_vol"] is not None]
        ro = [o["rk_ord"] for o in os_ if o["rk_ord"] is not None]
        print(f"{lab[:40]:<40}{st.mean(o['total'] for o in os_):>9.0f}{min(o['total'] for o in os_):>11.0f}"
              f"{st.mean(o['avg_pnl'] for o in os_):>10.1f}{f(mean(rv)):>10}{f(mean(ro)):>10}{st.mean(o['elig'] for o in os_):>7.0f}")
    if a.dump:
        Path(a.dump).parent.mkdir(parents=True, exist_ok=True)
        json.dump({"|".join(k): v for k, v in res.items()}, open(a.dump, "w"), default=str)


if __name__ == "__main__":
    main()
