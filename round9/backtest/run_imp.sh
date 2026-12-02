#!/usr/bin/env bash
# Round 9 overnight test of the improvement ideas for pnl1 and own_base (field round9/fields/bt9_imp.json). WORKSTATION ONLY:
#   mkdir -p out && setsid nohup bash round9/backtest/run_imp.sh > out/imp.log 2>&1 < /dev/null &
# checks -> smoke -> sessions in turns of STEP (the same command resumes) -> reports after every turn ->
# O0 decomposition of bt9_team at the end.
#   SESSIONS  total sessions (default 24)   STEP  sessions per turn (default 4)   PAR  sessions at once = (free cores - 2) / 6
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p out
SESSIONS=${SESSIONS:-24}; STEP=${STEP:-4}; PAR=${PAR:-2}; SEED0=${SEED0:-940000}
IMG=${IMG:-imc-r8-sim}
FIELD=round9/fields/bt9_imp.json; OUT=round9/results/bt9_imp
py() { docker run --rm -v "$PWD:/work" -w /work -e HOME=/tmp -e PYTHONUTF8=1 "$IMG" python "$@"; }
echo "== load: $(uptime)"
docker ps --format '{{.Names}}'
nproc
# 1. the two candidate files: compile, own-bot correctness on the variants with new code, kit pre-check
py -m py_compile round9/strategies/kalp_pnl_r9.py round9/strategies/kalp_own_r9.py
py round9/analysis/check_own.py --intervals 30
py round9/analysis/check_own.py --intervals 30 --params '{"toxic_bps": 25, "ack_fix": true}'
for f in round9/strategies/kalp_pnl_r9.py round9/strategies/kalp_own_r9.py; do
  docker run --rm -v "$PWD:/work:ro" -w /work -e HOME=/tmp imc-r8-backtest python r9/r9_demo.py --bot "$f" --check-only | grep -v 'quote()'
done
# 2. smoke: one short session, every candidate must run clean
rm -rf out/imp_smoke
python3 round8/backtest/backtest.py run --round r9 --field "$FIELD" --sessions 1 --intervals 12 --out out/imp_smoke --us own_base
if grep -il 'traceback\|BOT STOPPED' out/imp_smoke/s*/logs/pnl*.log out/imp_smoke/s*/logs/own*.log; then
  echo "a candidate failed in the smoke session"; exit 1
fi
python3 round9/analysis/paired9.py out/imp_smoke
# 3. the field, in turns
for n in $(seq "$STEP" "$STEP" "$SESSIONS"); do
  echo "== load before turn $n: $(uptime)"
  python3 round8/backtest/backtest.py run --round r9 --field "$FIELD" --sessions "$n" --parallel "$PAR" \
    --seed0 "$SEED0" --out "$OUT" --boot 2000 --us own_base > round9/results/bt9_imp_report.txt
  python3 round9/analysis/paired9.py "$OUT" > round9/results/bt9_imp_paired.txt
  python3 -m round8.harsh.live_points --dir "$OUT" --base raj_v3 > round9/results/bt9_imp_live_points.txt
  echo "== $n sessions done $(date)"
  cat round9/results/bt9_imp_paired.txt
done
py round9/analysis/edge_report.py "$OUT" > round9/results/bt9_imp_edges.txt || true
# 4. O0 (after the sessions: it reads ~2 GB of trades and must not load the machine during them): where own_base's and pnl1's PnL comes from, on the 12 sessions already run (needs bt9_team's raw sessions)
if [ ! -s round9/results/bt9_team_decomp.txt ] && ls round9/results/bt9_team/s930000/trades.csv > /dev/null 2>&1; then
  py round9/analysis/bt_decomp9.py round9/results/bt9_team --bots own_base,pnl1,raj_c4s,hem_v2 > round9/results/bt9_team_decomp.txt \
    || echo "decomposition failed (not fatal)"
fi
echo DONE
