"""Re-run a web_arena.py output's sessions on the offline engine (same bots, prices, seeds) and compare paired.

    python eval/offline_twin.py eval/out/real_rfq36.json --bots-file eval/real_field.txt --data data/synth_base.csv --rfqs 36
"""
import argparse, json, os, statistics as st, sys
from multiprocessing import Pool
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
from eval.league import session  # noqa: E402
from round_eval import parse_bots  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("live"); ap.add_argument("--bots-file", required=True); ap.add_argument("--data", required=True)
ap.add_argument("--rules", default="demo/demo_settlement_rules.csv"); ap.add_argument("--rfqs", type=int, required=True)
ap.add_argument("--extra", default="", help="extra candidates name=path|json;... added to the field")
a = ap.parse_args()
live = json.loads(Path(a.live).read_text())["sessions"]
bots = parse_bots(Path(a.bots_file).read_text().strip()) + (parse_bots(a.extra) if a.extra else [])
jobs = [(bots, a.data, a.rules, s["_row"], s["_seed"], a.rfqs, 12, []) for s in live]
with Pool(os.cpu_count() or 2) as p:
    off = p.map(session, jobs, chunksize=1)
print(f"{len(live)} sessions, live vs offline twin (same prices, customer seed, bots)\n")
print("| Bot | live PnL | offline PnL | paired diff ± SE | corr | live orders | offline orders |")
print("|---|---:|---:|---:|---:|---:|---:|")
for name, _, _ in bots:
    if name not in live[0]:
        print(f"| {name} | – | {st.mean(o[name]['pnl'] for o in off):+.2f} | | | | {st.mean(o[name]['fills'] for o in off):.1f} |")
        continue
    L = [s[name]["pnl"] for s in live]; O = [o[name]["pnl"] for o in off]
    d = [x - y for x, y in zip(L, O)]
    c = st.correlation(L, O) if st.pstdev(L) and st.pstdev(O) else float("nan")
    print(f"| {name} | {st.mean(L):+.2f} | {st.mean(O):+.2f} | {st.mean(d):+.2f} ± {st.stdev(d) / len(d) ** .5:.2f} | {c:.2f} | "
          f"{st.mean(s[name]['cust'] for s in live):.1f} | {st.mean(o[name]['fills'] for o in off):.1f} |")
