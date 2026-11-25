#!/usr/bin/env bash
# R8 E17: the live-session ideas L1-L7 (round8/LIVE_IDEAS_RESULTS.md, round8/strategies/make_live.py).
#  1. fast simulator: 20 variants (best_r8 / raj_v3 defaults + their L-options) x 100 paired seeds, synth 910000.. and the
#     real held-out half 915000.. (round8/analysis/live_plan.json, live_fast.py), 20 workers;
#  2. selection by the fixed rule in round8/analysis/live_select.py -> round8/fields/bt_e17.json (<= 10 candidates + crowd +
#     impact fillers to 23), round8/results/live/e17_selection.md;
#  3. 12-interval real-time smoke test of that field (abort on any stop / not connected);
#  4. waits until no bt_bt_* containers run, then 100 real-time sessions, 5 at a time, seeds 920000.., hidden impact cap
#     [0.002, 0.010] (live R7), kit half-lives; chunks of 20 with paired tables after each;
#  5. reports: round8/results/bt_e17_report.md, bt_e17_full.md, bt_e17_pairs.md, bt_e17_decomp.md.
# Re-running resumes (fast.json and backtest.py run both resume). Launch:
#   setsid nohup bash round8/backtest/remote/e17.sh > /dev/null 2>&1 < /dev/null &
set -uo pipefail
cd "$(dirname "$0")/../../.."
L=round8/results/live
R=round8/results
mkdir -p $L
log() { echo "[$(date '+%F %T')] $*" >> $R/bt_e17.log; }
log "e17 start: fast simulator"
docker run --rm --name e17_fast --cpus ${FCPU:-20} -v $(pwd):/work -w /work -e OPENBLAS_NUM_THREADS=1 -e OMP_NUM_THREADS=1 imc-r8-sim \
  python round8/analysis/live_fast.py run --plan round8/analysis/live_plan.json --out $L/fast.json --workers ${FCPU:-20} \
  --seeds 100 --block 10 > $L/fast_run.log 2>&1
docker run --rm -v $(pwd):/work -w /work imc-r8-sim python round8/analysis/live_fast.py report \
  --plan round8/analysis/live_plan.json --out $L/fast.json > $L/fast_report.md 2>&1
log "fast done; selecting"
docker run --rm -v $(pwd):/work -w /work imc-r8-sim python round8/analysis/live_select.py --plan round8/analysis/live_plan.json \
  --fast $L/fast.json --field round8/fields/bt_e17.json > $L/e17_selection.md 2>&1 || { log "selection FAILED"; exit 1; }
log "selected: $(grep '^E17 field' $L/e17_selection.md)"
python3 round8/backtest/backtest.py run --field round8/fields/bt_e17.json --sessions 1 --intervals 12 --parallel 1 \
  --seed0 929500 --out $L/bt_e17_smoke --boot 0 --hidden '{"IMPACT_CAP": [0.002, 0.010]}' > $L/bt_e17_smoke.log 2>&1
python3 - <<'PY' >> $R/bt_e17.log 2>&1 || { log "smoke FAILED: E17 not started"; exit 1; }
import json, glob, sys
fs = glob.glob("round8/results/live/bt_e17_smoke/s*/summary.json")
assert fs, "no smoke session"
d = json.load(open(fs[0]))
bad = [n for n, x in d["dealers"].items() if not x.get("connected") or x.get("stopped") or not x.get("finished")]
print("smoke:", d["status"], "tick lateness", d.get("tick_lateness"), "bad:", bad)
sys.exit(1 if bad or d["status"] != "completed" else 0)
PY
while docker ps --format '{{.Names}}' | grep -q '^bt_bt_'; do sleep 300; done
log "real time start"
for N in 20 40 60 80 100; do
  python3 round8/backtest/backtest.py run --field round8/fields/bt_e17.json --sessions $N --parallel ${PAR:-5} \
    --seed0 920000 --out $R/bt_e17 --boot 0 --hidden '{"IMPACT_CAP": [0.002, 0.010]}' >> $R/bt_e17_run.log 2>&1
  python3 round8/analysis/ideas_rt_pairs.py $R/bt_e17 > $R/bt_e17_pairs.md 2>&1
  docker run --rm -v $(pwd):/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/backtest/full_table.py $R/bt_e17 \
    --us best_r8 > $R/bt_e17_full.md 2>&1
  log "$N sessions"
done
python3 round8/backtest/backtest.py report --out $R/bt_e17 --us best_r8 > $R/bt_e17_report.md 2>&1
docker run --rm -v $(pwd):/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/analysis/live/bt_decomp.py $R/bt_e17 \
  --max 100 > $R/bt_e17_decomp.md 2>/dev/null
log "e17 done"
