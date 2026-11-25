#!/usr/bin/env bash
# R8 E15 stage 1, real-time: the race / flow ideas (S1, S3, S5, B3, S7) in two 23-bot fields, 100 sessions each, 5 at a time,
# interleaved in chunks of 20 so both fields always have results (backtest.py run resumes). Fields: round8/fields/bt_e15a.json
# (best_r8 / harsh_v1 family, seeds 880000..) and bt_e15b.json (raj_v3 / best_r8_qa3, seeds 890000..); hidden impact cap
# [0.002, 0.010] as E14. After every chunk: paired tables (ideas_rt_pairs.py) and the full tables (full_table.py).
set -uo pipefail
cd "$(dirname "$0")/../../.."
R=round8/results/ideas
mkdir -p $R
while docker ps --format '{{.Names}}' | grep -q '^bt_bt_e14_'; do sleep 300; done
for N in 20 40 60 80 100; do
  for F in a:880000 b:890000; do
    f=${F%%:*}; s=${F##*:}
    echo "[$(date '+%F %T')] e15$f to $N sessions" >> $R/bt_e15.log
    python3 round8/backtest/backtest.py run --field round8/fields/bt_e15$f.json --sessions $N --parallel ${PAR:-5} \
      --seed0 $s --out $R/bt_e15$f --boot 0 --hidden '{"IMPACT_CAP": [0.002, 0.010]}' >> $R/bt_e15$f.log 2>&1
    python3 round8/analysis/ideas_rt_pairs.py $R/bt_e15$f > $R/bt_e15${f}_pairs.md 2>&1
    docker run --rm -v $(pwd):/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/backtest/full_table.py \
      $R/bt_e15$f --us $( [ $f = a ] && echo best_r8 || echo raj_v3 ) > $R/bt_e15${f}_full.md 2>&1
  done
done
echo "[$(date '+%F %T')] e15 real-time done" >> $R/bt_e15.log
