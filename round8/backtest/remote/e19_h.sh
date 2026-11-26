#!/usr/bin/env bash
# R8 E19 (Harsh): harsh_r8_v2 vs raj_v3 and the E17/E18 leaders, real time (round8/fields/bt_e19_h.json, 23 bots):
#   raj_v3, harsh_v2 (= raj_v3 + flow budget x1.3), v2_f16 (budget x1.6), v2_qpos (+ agreeing-side boost 3),
#   v2_qa3 (+ q_alpha 3), R_qa2_L2c (E18 leader), R_L2c20, best_r8_qa3, harsh_v1 (a fader in the field, as live)
#   + 6 crowd + 8 impact dealers.
# Decision (fixed before the run): submit the candidate with the highest live-like grid points in bt_e19_h_pairs.md
# among those with PnL t > -3 vs raj_v3 and no losing session; raj_v3 if none beats it.
# Runs on the workstation's kalp_r8 checkout (it has the backtester, raj_r8_v3_live.py, best_r8.py, kalp_r8_core.py).
# First bring Harsh's files over (nothing else changes):
#   git fetch origin harsh_r8 && git checkout origin/harsh_r8 -- round8/strategies/harsh_r8_v2.py \
#       round8/fields/bt_e19_h.json round8/backtest/remote/e19_h.sh round8/harsh/live_points.py round8/harsh/__init__.py r7/scoring.csv
# Then (machine quiet, TESTING.md):  setsid nohup bash round8/backtest/remote/e19_h.sh > /dev/null 2>&1 < /dev/null &
# 50 sessions, 5 at a time (~6 h), seeds 940000.., live R7 impact cap, kit half-lives; tables after 25 and 50. Re-running resumes.
# Read: round8/results/bt_e19_h_pairs.md (paired vs raj_v3 + live-like points on the R7 table), bt_e19_h_full.md.
set -uo pipefail
cd "$(dirname "$0")/../../.."
R=round8/results
log() { echo "[$(date '+%F %T')] $*" >> $R/bt_e19_h.log; }
log "e19_h start"
python3 round8/backtest/backtest.py run --field round8/fields/bt_e19_h.json --sessions 1 --intervals 12 \
  --out $R/bt_e19_h_smoke >> $R/bt_e19_h_run.log 2>&1 || { log "smoke FAILED"; exit 1; }
log "smoke ok"
for N in 25 50; do
  python3 round8/backtest/backtest.py run --field round8/fields/bt_e19_h.json --sessions $N --parallel ${PAR:-5} \
    --seed0 940000 --out $R/bt_e19_h --boot 0 --hidden '{"IMPACT_CAP": [0.002, 0.010]}' >> $R/bt_e19_h_run.log 2>&1
  python3 -m round8.harsh.live_points --dir $R/bt_e19_h --base raj_v3 > $R/bt_e19_h_pairs.md 2>&1
  docker run --rm -v $(pwd):/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/backtest/full_table.py $R/bt_e19_h \
    --us harsh_v2 > $R/bt_e19_h_full.md 2>&1
  log "$N sessions"
done
log "e19_h done"
