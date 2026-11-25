#!/usr/bin/env bash
# R8 E15 stage 1, fast simulator: mechanism ideas (S2, S4, S6, S7, B1, B2, B4, B6) on best_r8 / best_r8_qa3 / harsh_v1 / raj_v3
# and the B7 stress suite on their defaults, 100 paired seeds each (round8/analysis/ideas_plan.json, ideas_fast.py).
# Capped at 8 CPUs (real-time backtests run beside it). Resumes: re-running continues from round8/results/ideas/fast.json.
set -uo pipefail
cd "$(dirname "$0")/../../.."
R=round8/results/ideas
mkdir -p $R
echo "[$(date '+%F %T')] fast start" >> $R/fast.log
docker run --rm --name e15_fast --cpus 8 -v $(pwd):/work -w /work -e OPENBLAS_NUM_THREADS=1 -e OMP_NUM_THREADS=1 imc-r8-sim \
  python round8/analysis/ideas_fast.py run --plan round8/analysis/ideas_plan.json --out $R/fast.json --workers 8 --seeds 100 \
  --block 10 > $R/fast_run.log 2>&1
docker run --rm -v $(pwd):/work -w /work imc-r8-sim python round8/analysis/ideas_fast.py report \
  --plan round8/analysis/ideas_plan.json --out $R/fast.json > $R/fast_report.md 2>&1
echo "[$(date '+%F %T')] fast done" >> $R/fast.log
