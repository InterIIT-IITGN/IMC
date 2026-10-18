"""Compare two versions of a strategy on identical sessions (a paired comparison), or summarise one run.

`tools/backtest.py ... --dump FILE` saves one record per session. Sessions are matched on
(data file, seed, start row), so the price path, RFQs and opponents are the same for both versions and the
difference isolates the change. This is far more sensitive than comparing two means.

    python tools/compare.py old.json new.json
    python tools/compare.py old_demo.json,old_holdout.json new_demo.json,new_holdout.json   # combine data files
    python tools/compare.py old.json new_a.json new_b.json                                  # one baseline, several variants
    python tools/compare.py old.json                                                        # summary of one run
"""
import json
import statistics as st
import sys
from pathlib import Path


def load(arg):
    """'a.json,b.json' -> {(data, seed, row): record} for finished sessions."""
    out = {}
    for path in arg.split(","):
        for r in json.loads(Path(path).read_text()):
            if "pnl" in r:
                out[(r.get("data", ""), r["seed"], r["row"])] = r
    return out


def se(values):
    return st.pstdev(values) / len(values) ** 0.5 if len(values) > 1 else float("nan")


def summary(name, runs):
    pnl = [r["pnl"] for r in runs.values()]
    print(f"{name}: {len(pnl)} sessions, mean PnL {st.mean(pnl):+.2f} (se {se(pnl):.2f}, sd {st.pstdev(pnl):.1f}), "
          f"orders {st.mean(r['cust'] for r in runs.values()):.1f}, "
          f"fees {st.mean(r['fees'] for r in runs.values()):.2f}, penalties {st.mean(r['pen'] for r in runs.values()):.2f}, "
          f"first place {sum(r['win'] for r in runs.values()) / len(runs):.0%}")


def pair(base, new, label):
    keys = [k for k in base if k in new]
    if not keys:
        print(f"{label}: no sessions in common (same data file, seeds and start rows are needed)")
        return
    d = lambda field: [new[k][field] - base[k][field] for k in keys]
    mean = lambda field, src: st.mean(src[k][field] for k in keys)
    dp, do = d("pnl"), d("cust")
    better = sum(x > 1e-9 for x in dp)
    worse = sum(x < -1e-9 for x in dp)
    print(f"{label}: {len(keys)} matched sessions")
    print(f"  PnL     {mean('pnl', base):+8.2f} -> {mean('pnl', new):+8.2f}   difference {st.mean(dp):+.2f} +/- {se(dp):.2f}"
          f"   better in {better}, worse in {worse}, same in {len(keys) - better - worse}")
    print(f"  orders  {mean('cust', base):8.1f} -> {mean('cust', new):8.1f}   difference {st.mean(do):+.1f} +/- {se(do):.1f}")
    print(f"  notional {mean('notional', base):7.0f} -> {mean('notional', new):7.0f}"
          f"   fees {mean('fees', base):.2f} -> {mean('fees', new):.2f}"
          f"   penalties {mean('pen', base):.2f} -> {mean('pen', new):.2f}"
          f"   first place {sum(base[k]['win'] for k in keys) / len(keys):.0%} -> {sum(new[k]['win'] for k in keys) / len(keys):.0%}")
    t = st.mean(dp) / se(dp) if se(dp) else 0.0
    print(f"  PnL difference is {abs(t):.1f} standard errors from zero" + ("  (not distinguishable from noise)" if abs(t) < 2 else ""))
    # Seeds sharing a price window share its path, so they are not independent: average them per window.
    windows = {}
    for k, x in zip(keys, dp):
        windows.setdefault((k[0], k[2]), []).append(x)
    if 2 < len(windows) < len(keys):
        wd = [st.mean(v) for v in windows.values()]
        wse = st.stdev(wd) / len(wd) ** 0.5
        wt = st.mean(wd) / wse if wse else 0.0
        print(f"  by price window: {st.mean(wd):+.2f} +/- {wse:.2f} over {len(wd)} windows, better in {sum(x > 1e-9 for x in wd)}"
              f"  ({abs(wt):.1f} standard errors" + (", not distinguishable from noise)" if abs(wt) < 2 else ")"))


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return
    base = load(args[0])
    if len(args) == 1:
        summary(args[0], base)
        return
    for other in args[1:]:
        pair(base, load(other), f"{args[0]} -> {other}")


if __name__ == "__main__":
    main()
