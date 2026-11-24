#!/usr/bin/env bash
# Round 8 pipeline for the Linux workstation (Docker images imc-r8-backtest and imc-r8-sim loaded; see round8/REMOTE.md).
# Runs unattended and resumes: every step skips work already done. Start from the repository root:
#
#   nohup bash round8/backtest/remote/pipeline.sh > round8/results/pipeline.log 2>&1 &
#
# Steps: tuning stage 1 (rest), stage 2 (combine on fresh seeds, holdout on the real R8 second half), stage 3 (write tuned
# bots), pre-flight of every candidate, real-time 23-bot backtests (E9: defaults vs tuned; E8: rebook test). Each step writes
# its report to round8/results/ and commits it locally (this machine cannot reach GitHub; copy the commits back with a bundle).
set -uo pipefail
cd "$(dirname "$0")/../../.."
ROOT=$(pwd)
W=${W:-28}                    # fast-simulator workers (32 threads; leave room for the machine's other users)
PAR=${PAR:-3}                 # concurrent real-time sessions, 6 CPUs each
SESS=${SESS:-20}              # real-time sessions for E9
SIM="docker run --rm -v $ROOT:/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim"
R=round8/results
log() { echo "[$(date '+%F %T')] $*"; }
commit() { git add -A round8/results round8/strategies round8/fields >/dev/null 2>&1; git -c user.name=pipeline -c user.email=pipeline@local commit -q -m "$1" || true; }

log "stage 1: sweep (resumes; only missing sessions run)"
$SIM python round8/analysis/tune8.py sweep --seeds 16 --workers $W --out $R/tune > $R/tune_sweep_remote.log 2>&1
$SIM python round8/analysis/tune8.py report --out $R/tune > $R/tune/sweep_report.md 2>&1
commit "R8 tuning stage 1 (sweep) report"

log "stage 2: combine (32 fresh seeds)"
$SIM python round8/analysis/tune8.py combine --seeds 32 --workers $W --out $R/tune > $R/tune_combine.log 2>&1
log "stage 2: holdout (real R8 intervals 151-289)"
$SIM python round8/analysis/tune8.py holdout --seeds 16 --workers $W --out $R/tune > $R/tune_holdout.log 2>&1
$SIM python round8/analysis/tune8.py report --out $R/tune > $R/tune/full_report.md 2>&1
log "stage 3: write tuned bots"
$SIM python round8/analysis/tune8.py write --out $R/tune > $R/tune_write.log 2>&1
cat $R/tune_write.log
commit "R8 tuning stages 2-3: combine, holdout, tuned bots"

log "pre-flight (live versions) of every candidate"
: > $R/preflight.txt
for f in round8/strategies/*_r8.py round8/strategies/*_r8_tuned.py round8/strategies/kalp_r8_r6set*.py; do
  [ -f "$f" ] || continue
  echo "== $f" >> $R/preflight.txt
  docker run --rm -v $ROOT:/work:ro -w /work -e HOME=/tmp imc-r8-backtest python r8/r8_demo.py --bot "$f" --check-only 2>&1 \
    | grep -E "pre-flight (passed|FAILED)|✗" | head -5 >> $R/preflight.txt
done
cat $R/preflight.txt
commit "R8 pre-flight of all candidates"

log "E9 field: defaults vs tuned"
specs=()
for b in bhavay harsh akshit sayeed; do
  specs+=("$b=round8/strategies/${b}_r8.py")
  [ -f round8/strategies/${b}_r8_tuned.py ] && specs+=("${b}_t=round8/strategies/${b}_r8_tuned.py")
done
specs+=("kalp=round8/strategies/kalp_r8_r6set.py")
[ -f round8/strategies/kalp_r8_r6set_tuned.py ] && specs+=("kalp_t=round8/strategies/kalp_r8_r6set_tuned.py")
$SIM python round8/fields/make_bt_field.py round8/fields/bt_v3.json "${specs[@]}"
commit "R8 E9 field"

log "E9 real-time: $SESS sessions, $PAR at a time"
python3 round8/backtest/backtest.py run --field round8/fields/bt_v3.json --sessions $SESS --parallel $PAR --seed0 820000 \
  --out $R/bt_v3 --boot 0 > $R/bt_v3.log 2>&1
python3 round8/backtest/backtest.py report --out $R/bt_v3 --us bhavay_t > $R/bt_v3_report.md 2>&1
$SIM python round8/backtest/race_stats.py $R/bt_v3 >> $R/bt_v3_report.md 2>&1
commit "R8 E9 real-time backtest report"

log "E8 real-time (rebook test): 12 sessions"
python3 round8/backtest/backtest.py run --field round8/fields/bt_v2.json --sessions 12 --parallel $PAR --seed0 810000 \
  --out $R/bt_v2 --boot 0 > $R/bt_v2.log 2>&1
python3 round8/backtest/backtest.py report --out $R/bt_v2 --us bhavay > $R/bt_v2_report.md 2>&1
$SIM python round8/backtest/race_stats.py $R/bt_v2 >> $R/bt_v2_report.md 2>&1
commit "R8 E8 real-time backtest report"
log "pipeline done"
