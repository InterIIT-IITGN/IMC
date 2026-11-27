#!/usr/bin/env bash
# R8 E20: untested ideas on raj_v3 (field round8/fields/bt_e20.json): raj_v3, gamma25 (smaller book), gamma15 (larger book),
# skew30 (stronger inventory skew), close5 (end_intervals 5, book_stop 3), close8 (8 / 5); 6 crowd + 11 impact dealers.
# 30 real-time sessions, 5 at a time, seeds 960000.., live R7 impact cap, kit half-lives. Re-running resumes.
set -uo pipefail
cd "$(dirname "$0")/../../.."
R=round8/results
log() { echo "[$(date '+%F %T')] $*" >> $R/bt_e20.log; }
log "e20 start"
for N in 15 30; do
  python3 round8/backtest/backtest.py run --field round8/fields/bt_e20.json --sessions $N --parallel ${PAR:-5} \
    --seed0 960000 --out $R/bt_e20 --boot 0 --hidden '{"IMPACT_CAP": [0.002, 0.010]}' >> $R/bt_e20_run.log 2>&1
  python3 -m round8.harsh.live_points --dir $R/bt_e20 --base raj_v3 > $R/bt_e20_pairs.md 2>&1
  docker run --rm -v $(pwd):/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/backtest/full_table.py $R/bt_e20 \
    --us raj_v3 > $R/bt_e20_full.md 2>&1
  log "$N sessions"
done
log "e20 done"
