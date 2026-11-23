"""Pool the finished latency-test chunks: paired PnL difference new - old, penalties, breaches, halts."""
import glob, json, sys
import numpy as np
for cond in ("A", "B"):
    old, new, rows = [], [], {0: [], 1: []}
    for f in sorted(glob.glob(f"round6/results/lat/{cond}_*.json")):
        r = json.load(open(f))["rows"]
        old += r[0]["pnls"]; new += r[1]["pnls"]
        for j in (0, 1):
            rows[j].append((len(r[j]["pnls"]), r[j]))
    if not old:
        print(cond, "no chunks yet"); continue
    d = np.array(new) - np.array(old); n = len(d)
    print(f"condition {cond}: {n} sessions x 400 intervals")
    for j, name in ((0, "old"), (1, "new")):
        w = lambda k: sum(m * x[k] for m, x in rows[j]) / n
        pn = np.array(old if j == 0 else new)
        print(f"  {name}: pnl {pn.mean():9.0f}  p_loss {np.mean(pn <= 0):.2f}  worst {pn.min():9.0f}  penalties "
              f"{w('pen_int') + w('pen_end') + w('pen_mr'):7.0f}  breaches {w('breaches'):5.2f}  halted {w('halted'):.3f}")
    print(f"  new - old: {d.mean():8.0f} (se {d.std(ddof=1) / np.sqrt(n) if n > 1 else 0:6.0f}), new better in {np.mean(d > 0):.2f} of sessions")
