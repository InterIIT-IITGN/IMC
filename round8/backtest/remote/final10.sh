#!/usr/bin/env bash
# R8 final test E11: 10 candidates + the 6-bot crowd + 7 impact dealers (round8/fields/bt_final10.json), real time, 50 sessions.
set -uo pipefail
cd "$(dirname "$0")/../../.."
R=round8/results
python3 round8/backtest/backtest.py run --field round8/fields/bt_final10.json --sessions ${SESS:-50} --parallel ${PAR:-4} \
  --seed0 840000 --out $R/bt_final10 --boot 0 > $R/bt_final10.log 2>&1
python3 round8/backtest/backtest.py report --out $R/bt_final10 --us akshit > $R/bt_final10_report.md 2>&1
docker run --rm -v $(pwd):/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/backtest/race_stats.py $R/bt_final10 >> $R/bt_final10_report.md 2>&1
echo "[$(date '+%F %T')] final10 done" >> $R/bt_final10.log
