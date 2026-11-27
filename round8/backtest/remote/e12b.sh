#!/usr/bin/env bash
# R8 final test E12b: the E12 field again on fresh synthetic sessions (seeds 855000..), kit impact half-lives (HALF_LIFE_MULT 1.0), 30 sessions.
set -uo pipefail
cd "$(dirname "$0")/../../.."
R=round8/results
python3 round8/backtest/backtest.py run --field round8/fields/bt_e12.json --sessions ${SESS:-30} --parallel ${PAR:-3} \
  --seed0 855000 --out $R/bt_e12b --boot 0 > $R/bt_e12b.log 2>&1
python3 round8/backtest/backtest.py report --out $R/bt_e12b --us harsh_v1 > $R/bt_e12b_report.md 2>&1
docker run --rm -v $(pwd):/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/backtest/full_table.py $R/bt_e12b --us harsh_v1 > $R/bt_e12b_full.md 2>&1
echo "[$(date '+%F %T')] e12b done" >> $R/bt_e12b.log
