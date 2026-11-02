"""Run Kalp's R4 tester (round4/arena/arena.py at kalp_r4 a958479, unmodified) from a worktree, SYNTHETIC mode only.

The only change is at runtime: r4sim._rfq_stats (the training RFQ mix) is replaced by an equivalent reader that stops at
interval 180 instead of parsing the whole RFQ file and discarding later rows, so no reserved row is even parsed. The file
is sorted by interval (50 RFQs each), so the statistics are identical. History replay / holdout mode is refused.

    python round4/v5/kalp_tester_launch.py WORKTREE BOT [BOT ...] --mode synthetic --intervals 100 ...
"""
import csv
import itertools
import runpy
import sys

W = sys.argv[1]
args = sys.argv[2:]
if "--mode" in args and "holdout" in args[args.index("--mode") + 1]:
    raise SystemExit("holdout mode reads reserved rows: refused")
sys.argv = [W + "/round4/arena/arena.py"] + args
sys.path.insert(0, W)

from round4.sim import r4sim as S  # noqa: E402


def _rfq_stats_bounded():
    if "rfq" not in S._CACHE:
        last = S.TRAIN[1] // S.TICKS                     # 180: last training interval
        cust, prod = {}, {}
        with open(S.RFQS, newline="") as fh:
            for r in itertools.islice(csv.DictReader(fh), last * S.N_RFQ):
                if int(r["interval_id"]) > last:
                    raise RuntimeError("RFQ file not sorted by interval")
                cust[r["customer_id"]] = cust.get(r["customer_id"], 0) + 1
                prod[r["product_id"]] = prod.get(r["product_id"], 0) + 1
        ids = sorted(cust)
        S._CACHE["rfq"] = (ids, [cust[c] for c in ids], [prod.get(p, 0) for p in S.PIDS])
    return S._CACHE["rfq"]


def _no_history():
    raise RuntimeError("history replay disabled by the launcher (synthetic mode only)")


S._rfq_stats = _rfq_stats_bounded
S.history = _no_history
runpy.run_path(W + "/round4/arena/arena.py", run_name="__main__")
