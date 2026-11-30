#!/usr/bin/env bash
# First R9 live-like field. WORKSTATION ONLY, from the repo root:
#   setsid nohup bash round9/backtest/run_k1.sh > out/k1.log 2>&1 < /dev/null &
# build the bot -> checks -> smoke (12 intervals) -> SESSIONS x 400 intervals (resumable) -> reports.
set -euo pipefail
cd "$(dirname "$0")/../.."
SESSIONS=${SESSIONS:-30}; PAR=${PAR:-4}; SEED0=${SEED0:-980000}
IMG=${IMG:-imc-r8-sim}
py() { docker run --rm -v "$PWD:/work" -w /work -e HOME=/tmp "$IMG" python "$@"; }
echo "== load: $(uptime)"
docker ps --format '{{.Names}}'
py round9/strategies/make_kalp.py
py round9/analysis/check_kalp.py
py -m pytest -q -p no:cacheprovider round8/backtest/test_backtest.py round8/backtest/test_fast_prices.py
py -m round8.backtest.check_gen --round r9
docker run --rm -v "$PWD:/work:ro" -w /work -e HOME=/tmp imc-r8-backtest python r9/r9_demo.py --bot round9/strategies/kalp_r9_v1.py --check-only
K=round9/strategies/kalp_r9_v1.py
py round9/fields/make_live_field.py round9/fields/bt9_k1.json \
  "raj_v3=round9/strategies/raj_r9_v3.py" \
  "k_same=$K" \
  "k_deep=$K:{\"grid_lo\":-200}" \
  "k_key=$K:{\"rival_key\":\"class\"}" \
  "k_deepkey=$K:{\"grid_lo\":-200,\"rival_key\":\"class\"}" \
  "k_all=$K:{\"grid_lo\":-200,\"rival_key\":\"class\",\"edge_beta\":true}"
rm -rf out/k1_smoke
python3 round8/backtest/backtest.py run --round r9 --field round9/fields/bt9_k1.json --sessions 1 --intervals 12 --out out/k1_smoke --us k_all
py round9/analysis/edge_report.py out/k1_smoke > out/k1_smoke_edges.txt
python3 round8/backtest/backtest.py run --round r9 --field round9/fields/bt9_k1.json --sessions "$SESSIONS" --parallel "$PAR" \
  --seed0 "$SEED0" --out round9/results/bt9_k1 --boot 2000 --us k_all
python3 -m round8.harsh.live_points --dir round9/results/bt9_k1 --base raj_v3 > round9/results/k1_live_points.txt
py round9/analysis/edge_report.py round9/results/bt9_k1 > round9/results/k1_edges.txt
echo DONE
