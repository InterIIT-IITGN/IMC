"""One arena8 session with our bot's book diagnostics (diag=True): gate, raw gate, b_info, gamma, book lots / notional
per interval, plus the session's results for every slot. Our seat is set as in arena8 (session order + seat_map, or
fixed order with seat_of / seat).

    python -m round8.agents.book.probe --seat 1 --intervals 100 --params '{}'
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from round6.sim import run as R  # noqa: E402
from round8 import arena8 as A  # noqa: E402

BOT = "round8/agents/book/book_bot.py"


def run(seat, n_int, seed, params, gen="r8train", field="r6like", opts=None, bot=BOT, live_open=False):
    opts = dict(opts or {})
    prm = dict(params); prm["diag"] = True
    spec = A.build_spec(field, [("ours", bot, prm)])
    K, S, roster = A.make_session(gen, n_int, seed, opts)
    clock = A.FakeClock()
    dealers = []
    for lab, path, p in spec:
        d = R.load_dealer(path, p)
        mod = sys.modules.get(type(d).__module__)
        if mod is not None and getattr(mod, "time", None) is time:
            mod.time = clock
        dealers.append((lab, A.Timed(d)))
    perm = np.random.default_rng(seed + 7770).permutation(len(dealers))
    dealers = [dealers[i] for i in perm]
    j = [lab for lab, _ in dealers].index("ours")
    dealers.insert(int(seat) - 1, dealers.pop(j))
    ours = dict(dealers)["ours"]
    ours = getattr(ours, "_d", ours)
    if live_open:
        # live-like open (read-only use of the impact agent's wrapper): every on_market() sees the boundary prices
        from round8.agents.impact.bench_x import BoundaryOpen
        boundary = {}
        dealers = [(lab, BoundaryOpen(d, boundary)) for lab, d in dealers]
    types = R.customer_types(roster)
    fld = R.Field(opts.get("field", "none"), types, seed, 1.0)
    t0 = time.time()
    res = R.run_session(K, S, dealers, field=fld, seed=seed, quote_every="last", cap=(0.003, 0.012),
                        cap_mult=opts.get("cap_mult", 1.0), hl_sigma=0.4, damping=0.01, horizon=A.HORIZON,
                        version_on_trade=True, order_mode="fixed", rival_impact=lambda b, S_, row, k, rng: clock.set(row))
    return res, ours, time.time() - t0, [lab for lab, _ in dealers]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seat", type=int, default=1); ap.add_argument("--intervals", type=int, default=100)
    ap.add_argument("--seed", type=int, default=61000); ap.add_argument("--params", default="{}")
    ap.add_argument("--gen", default="r8train"); ap.add_argument("--opts", default="{}")
    ap.add_argument("--bot", default=BOT); ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--live_open", action="store_true")
    a = ap.parse_args()
    res, ours, dt, order = run(a.seat, a.intervals, a.seed, json.loads(a.params), a.gen, opts=json.loads(a.opts), bot=a.bot,
                               live_open=a.live_open)
    D = np.array(getattr(ours, "diag_log", []) or [[0] * 12])
    print(f"seat {a.seat} seed {a.seed} {a.intervals} int: {dt:.0f} s; order: {order}")
    for lo in range(0, a.intervals, 25):
        sel = (D[:, 0] > lo) & (D[:, 0] <= lo + 25)
        if sel.any():
            x = D[sel]
            print(f"  int {lo + 1:3d}-{lo + 25:3d}: gate {x[:, 1].mean():.3f} raw {x[:, 2].mean():+.3f} b_info {x[:, 3].mean():.3f} "
                  f"gamma {x[:, 4].mean():.2f} lots/int want {x[:, 5].mean():6.0f} sent {x[:, 7].mean():6.0f} "
                  f"notional sent/int {x[:, 8].mean() / 1e3:7.0f}k slip_pi {x[:, 10].mean():+.3f}/{x[:, 11].mean():+.3f}")
    rows = sorted(res.items(), key=lambda kv: -kv[1]["pnl"])
    for lab, r in rows[:a.top]:
        print(f"  {lab:16s} pnl {r['pnl']:9.0f} fills {r['n_fill']:5d} ex_units {r['ex_units']:8.0f} impact {r['impact_cost']:8.0f} "
              f"fees {r['fees']:7.0f} inv {r['inventory_pnl']:9.0f} edge {r['edge_fair']:8.0f}")
    r = res["ours"]
    print(f"  ours: pnl {r['pnl']:.0f} (rank {[l for l, _ in rows].index('ours') + 1})")


if __name__ == "__main__":
    main()
