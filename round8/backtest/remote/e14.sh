#!/usr/bin/env bash
# R8 E14: 100-session real-time test of best_r8 (E13, live-session analysis) vs harsh_v1 (E12 winner) and raj_v3, with the
# impact cap measured on the live R7 logs (round8/LIVE_SESSIONS_ANALYSIS.md: [0.002, 0.010]); kit half-lives.
set -uo pipefail
cd "$(dirname "$0")/../../.."
R=round8/results
# queued: wait until the parent session's E12b real-time backtest (containers bt_bt_e12b_*) has finished
while docker ps --format '{{.Names}}' | grep -q '^bt_bt_e12b_'; do sleep 300; done
echo "[$(date '+%F %T')] e14 start" >> $R/bt_e14.log
python3 round8/backtest/backtest.py run --field round8/fields/bt_e14.json --sessions ${SESS:-100} --parallel ${PAR:-5} \
  --seed0 860000 --out $R/bt_e14 --boot 0 --hidden '{"IMPACT_CAP": [0.002, 0.010]}' >> $R/bt_e14.log 2>&1
python3 round8/backtest/backtest.py report --out $R/bt_e14 --us best_r8 > $R/bt_e14_report.md 2>&1
docker run --rm -v $(pwd):/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/backtest/full_table.py $R/bt_e14 --us best_r8 > $R/bt_e14_full.md 2>&1
docker run --rm -v $(pwd):/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/analysis/live/bt_decomp.py $R/bt_e14 --max 100 > $R/bt_e14_decomp.md 2>/dev/null
echo "[$(date '+%F %T')] e14 done" >> $R/bt_e14.log
