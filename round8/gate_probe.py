"""Run one arena8 session and report the gate state of the `ours` dealer at the end (and every 50 intervals).

    python -m round8.gate_probe --opts '{"acc_mult": 0.0}' --params '{"gate_mode": "ratio", "gate_floor": 0.5, "floor_info": true}'
"""
import argparse, json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from round6.sim import run as R  # noqa: E402
from round8 import arena8 as A  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bot", default="round8/raj/raj_r8_fast.py"); ap.add_argument("--params", default="{}")
    ap.add_argument("--field", default="r6like"); ap.add_argument("--gen", default="r8train")
    ap.add_argument("--intervals", type=int, default=200); ap.add_argument("--seed", type=int, default=50000)
    ap.add_argument("--opts", default="{}")
    a = ap.parse_args()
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
    trace = []

    def hook(book, S_, row, k, rng):
        clock.set(row)
        if row % 500 == 0 and getattr(ours, "k", None):
            trace.append((ours.k, round(ours.gate, 3), round(getattr(ours, "b_info", float("nan")), 3)))
    res = R.run_session(K, S, dealers, field=R.Field("none", R.customer_types(roster), a.seed, 1.0), seed=a.seed,
                        quote_every="last", cap=(0.003, 0.012), hl_sigma=0.4, damping=0.01, horizon=A.HORIZON,
                        version_on_trade=True, order_mode=opts.get("order_mode", "random"), rival_impact=hook)
    print("trace (interval, gate, b_info):", trace)
    r = res["ours"]
    print(f"ours pnl {r['pnl']:.0f} fills {r['n_fill']:.0f} impact {r['impact_cost']:.0f} gate {ours.gate:.3f} "
          f"b_info {getattr(ours, 'b_info', float('nan')):.3f}")


if __name__ == "__main__":
    main()
