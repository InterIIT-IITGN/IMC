"""Record every callback of one bot in a crowded R8 session with live-shaped inputs (round7/perf/record.py's Recorder:
full portfolio with pnl, quote() on every price update, fake clock), for round7/perf/replay.py, liveshape.py and
difftest.py (round-agnostic).

    python -m round8.perf_record8 --bot round8/final_submission/3089_round8.py --out out/perf8/rec_u.pkl --intervals 100
    python -m round7.perf.replay out/perf8/rec_u.pkl BOT_A BOT_B                 # exact outputs vs the recording
    python -m round7.perf.liveshape out/perf8/rec_u.pkl out/perf8/rec_u_live.pkl && \
        python -m round7.perf.replay out/perf8/rec_u_live.pkl BOT_A BOT_B --vs-first
    python -m round7.perf.difftest out/perf8/rec_u.pkl BOT_A BOT_B
Crowd: the three team R7-final ports + two Kalp-core book rivals (round8/arena8.py), r8train generator.
"""
import argparse, importlib.util, json, os, pickle, sys, time
from pathlib import Path
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from round6.sim import run as R  # noqa: E402
from round7.perf.record import FakeTime, Recorder  # noqa: E402
from round8 import arena8 as A  # noqa: E402

CROWD = [("t_harsh2", A.HARSH2, {}), ("t_claude2", A.CLAUDE2, {}), ("t_sayeed", A.SAYEED, {}), A.A_EXBIG, A.A_BAL]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--bot", required=True); ap.add_argument("--params", default="{}"); ap.add_argument("--out", required=True)
    ap.add_argument("--intervals", type=int, default=100); ap.add_argument("--seed", type=int, default=777)
    ap.add_argument("--rfq-mode", default="uniform"); ap.add_argument("--opts", default="{}")
    a = ap.parse_args(argv)
    opts = json.loads(a.opts); opts["rfq_mode"] = a.rfq_mode
    K, S, roster = A.make_session("r8train", a.intervals, a.seed, opts)
    rivals = [(lab, R.load_dealer(path, prm)) for lab, path, prm in CROWD]
    spec = importlib.util.spec_from_file_location("rec_bot", str(ROOT / a.bot))
    mod = importlib.util.module_from_spec(spec)
    clock = FakeTime()
    spec.loader.exec_module(mod)
    mod.time = clock
    rec = Recorder(mod.Dealer(**json.loads(a.params)), clock, K.products)
    t0 = time.time()
    res = R.run_session(K, S, rivals + [("me", rec)], field=R.Field("none", R.customer_types(roster), a.seed, 1.0),
                        seed=a.seed, quote_every="tick", cap=(0.003, 0.012), hl_sigma=0.4, damping=0.01, horizon=A.HORIZON,
                        version_on_trade=True, order_mode="random")
    me = res["me"]
    print(f"session: {a.intervals} intervals, rfq {a.rfq_mode}: pnl {me['pnl']:.0f} fills {me['n_fill']} breaches "
          f"{me['breaches']} errors {me['n_errors']} ({time.time() - t0:.0f} s); {len(rec.log)} calls recorded")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "wb") as f:
        pickle.dump({"bot": a.bot, "params": json.loads(a.params), "log": rec.log}, f, protocol=pickle.HIGHEST_PROTOCOL)


if __name__ == "__main__":
    main()
