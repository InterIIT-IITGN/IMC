#!/usr/bin/env bash
# R8 final test: the 23 candidates of round8/fields/bt_final23.json against each other, real time (E10).
set -uo pipefail
cd "$(dirname "$0")/../../.."
R=round8/results
python3 round8/backtest/backtest.py run --field round8/fields/bt_final23.json --sessions ${SESS:-20} --parallel ${PAR:-3} \
  --seed0 830000 --out $R/bt_final23 --boot 0 > $R/bt_final23.log 2>&1
python3 round8/backtest/backtest.py report --out $R/bt_final23 --us harsh > $R/bt_final23_report.md 2>&1
docker run --rm -v $(pwd):/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/backtest/race_stats.py $R/bt_final23 >> $R/bt_final23_report.md 2>&1
echo "[$(date '+%F %T')] final23 done" >> $R/bt_final23.log
