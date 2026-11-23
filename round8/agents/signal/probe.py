"""One arena8 session with signal_bot in the `ours` slot; prints the theta / gate trace (every `--every` intervals).

Copy of round8/gate_probe.py plus: the live-like race order (order_mode "session") with our seat set, and the
signal_bot trace (theta_hat at lag 0 / lag 1, the alternative's weight, theta_eff, gate, b_info).

    .venv-r4/bin/python round8/agents/signal/probe.py --seat 23 --intervals 200 --params '{"trace": true}'
"""
import argparse, json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
from round6.sim import run as R  # noqa: E402
from round8 import arena8 as A  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bot", default="round8/agents/signal/signal_bot.py"); ap.add_argument("--params", default='{"trace": true}')
    ap.add_argument("--field", default="r6like"); ap.add_argument("--gen", default="r8train")
    ap.add_argument("--intervals", type=int, default=200); ap.add_argument("--seed", type=int, default=64000)
    ap.add_argument("--seat", type=int, default=0, help="1 = first to the exchange; 0 = the session's random order")
    ap.add_argument("--opts", default="{}"); ap.add_argument("--every", type=int, default=25)
    ap.add_argument("--live_open", action="store_true", help="every on_market() sees the boundary prices (impact agent's bench_x wrapper)")
    a = ap.parse_args()
    if "r8" == a.gen or "holdout" == a.gen:
        raise SystemExit("tuning data only")
    opts = json.loads(a.opts); prm = json.loads(a.params)
    spec = A.build_spec(a.field, [("ours", a.bot, prm)])
    K, S, roster = A.make_session(a.gen, a.intervals, a.seed, opts)
    clock = A.FakeClock()
    dealers = []
    for lab, path, p in spec:
        d = R.load_dealer(path, p)
        mod = sys.modules.get(type(d).__module__)
        if mod is not None and getattr(mod, "time", None) is time:
            mod.time = clock
        dealers.append((lab, d))
    ours = dict(dealers)["ours"]
    perm = np.random.default_rng(a.seed + 7770).permutation(len(dealers))
    dealers = [dealers[i] for i in perm]
    if a.seat > 0:
        j = [lab for lab, _ in dealers].index("ours")
        dealers.insert(a.seat - 1, dealers.pop(j))
    if a.live_open:
        from round8.agents.impact.bench_x import BoundaryOpen   # read-only use of the impact agent's wrapper
        boundary = {}
        dealers = [(lab, BoundaryOpen(d, boundary)) for lab, d in dealers]
    t0 = time.time()
    res = R.run_session(K, S, dealers, field=R.Field("none", R.customer_types(roster), a.seed, 1.0), seed=a.seed,
                        quote_every="last", cap=(0.003, 0.012), hl_sigma=0.4, damping=0.01, horizon=A.HORIZON,
                        version_on_trade=True, order_mode="fixed", rival_impact=lambda b, S_, row, k, rng: clock.set(row))
    seat = [lab for lab, _ in dealers].index("ours") + 1
    print(f"seed {a.seed} seat {seat} live_open {a.live_open} opts {a.opts} params {a.params} ({time.time() - t0:.0f} s)")
    print("  k  th_lag0 th_lag1  w_alt th_eff  gate b_info")
    for row in getattr(ours, "trace_log", []):
        k = row[0]
        if k % a.every == 0 or k == a.intervals:
            f = lambda x: "  none" if x is None else f"{x:+.3f}"
            print(f"{k:4d} {f(row[1])} {f(row[2])} {f(row[3])} {f(row[4])} {row[5]:.3f} {row[6]:.3f}")
    r = res["ours"]
    print(f"ours pnl {r['pnl']:.0f} edge {r['edge_fair']:.0f} inv {r['inventory_pnl']:.0f} fees {r['fees']:.0f} "
          f"impact {r['impact_cost']:.0f} fills {r['n_fill']:.0f} notional {r['notional'] / 1e6:.2f}M failed {getattr(ours, 'failed', 0)}")


if __name__ == "__main__":
    main()
