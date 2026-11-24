#!/usr/bin/env bash
# R8 final test E12: harsh_v1 + raj_v3 (new, GitHub 2026-11-24) + harsh, harsh_tr, bhavay + 6 crowd + 12 impact dealers, real time.
set -uo pipefail
cd "$(dirname "$0")/../../.."
R=round8/results
python3 round8/backtest/backtest.py run --field round8/fields/bt_e12.json --sessions ${SESS:-30} --parallel ${PAR:-5} \
  --seed0 850000 --out $R/bt_e12 --boot 0 > $R/bt_e12.log 2>&1
python3 round8/backtest/backtest.py report --out $R/bt_e12 --us harsh_v1 > $R/bt_e12_report.md 2>&1
docker run --rm -v $(pwd):/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/backtest/full_table.py $R/bt_e12 --us harsh_v1 > $R/bt_e12_full.md 2>&1
echo "[$(date '+%F %T')] e12 done" >> $R/bt_e12.log
