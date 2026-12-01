#!/usr/bin/env bash
# R8 E19: Harsh's harsh_r8_v2 (branch harsh_r8, feb1afa) vs raj_v3 and the top contenders, real time (field round8/fields/bt_e19_h.json:
# 9 candidates + 6 crowd + 8 impact dealers), 30 sessions, 5 at a time, seeds 940000.. (Harsh's seeds, so it can be extended to 50),
# live R7 impact cap, kit half-lives. Re-running resumes.
set -uo pipefail
cd "$(dirname "$0")/../../.."
R=round8/results
log() { echo "[$(date '+%F %T')] $*" >> $R/bt_e19.log; }
log "e19 start"
for N in 15 30; do
  python3 round8/backtest/backtest.py run --field round8/fields/bt_e19_h.json --sessions $N --parallel ${PAR:-5} \
    --seed0 940000 --out $R/bt_e19 --boot 0 --hidden '{"IMPACT_CAP": [0.002, 0.010]}' >> $R/bt_e19_run.log 2>&1
  python3 -m round8.harsh.live_points --dir $R/bt_e19 --base raj_v3 > $R/bt_e19_pairs.md 2>&1
  docker run --rm -v $(pwd):/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/backtest/full_table.py $R/bt_e19 \
    --us raj_v3 > $R/bt_e19_full.md 2>&1
  log "$N sessions"
done
log "e19 done"
