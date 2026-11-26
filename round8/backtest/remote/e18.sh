#!/usr/bin/env bash
# R8 E18: combining L2c's PnL with raj_v3's flow (8 raj_v3 variants + 6 crowd + 9 impact dealers, round8/fields/bt_e18.json):
# raj_v3, R_L2c (cut 10 bps), R_L2c20 / R_L2c30 (cut only the most adverse), R_L2cBig (cut only size-10 RFQs),
# R_L2c_bonus (order_bonus x1.5), R_L2c_flow13 (flow budget x1.3), R_qa2_L2c (expected move weighted twice + cut).
# 50 real-time sessions, 5 at a time, seeds 930000.., live R7 impact cap, kit half-lives. Re-running resumes.
set -uo pipefail
cd "$(dirname "$0")/../../.."
R=round8/results
log() { echo "[$(date '+%F %T')] $*" >> $R/bt_e18.log; }
log "e18 start"
for N in 25 50; do
  python3 round8/backtest/backtest.py run --field round8/fields/bt_e18.json --sessions $N --parallel ${PAR:-5} \
    --seed0 930000 --out $R/bt_e18 --boot 0 --hidden '{"IMPACT_CAP": [0.002, 0.010]}' >> $R/bt_e18_run.log 2>&1
  python3 round8/analysis/ideas_rt_pairs.py $R/bt_e18 > $R/bt_e18_pairs.md 2>&1
  docker run --rm -v $(pwd):/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/backtest/full_table.py $R/bt_e18 \
    --us raj_v3 > $R/bt_e18_full.md 2>&1
  log "$N sessions"
done
log "e18 done"
