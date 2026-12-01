#!/usr/bin/env bash
# R9 field 2 (R8-live-calibrated rivals, quote engine v2). WORKSTATION ONLY, from the repo root:
#   setsid nohup bash round9/backtest/run_k2.sh > out/k2.log 2>&1 < /dev/null &
# build the bot -> checks -> smoke (12 intervals) -> SESSIONS x 400 intervals (resumable) -> reports.
set -euo pipefail
cd "$(dirname "$0")/../.."
SESSIONS=${SESSIONS:-30}; PAR=${PAR:-4}; SEED0=${SEED0:-990000}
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
V='"grid_lo":-400,"rival_key":"class","edge_beta":true,"order_val_max":10,"flow_val_max":40'
py round9/fields/make_live_field.py round9/fields/bt9_k2.json \
  "raj_v3=round9/strategies/raj_r9_v3.py" \
  "k_deep=$K:{$V}" \
  "k_sk8=$K:{$V,\"skew_bps\":8}" \
  "k_sk0=$K:{$V,\"skew_bps\":0}" \
  "k_sk8q=$K:{$V,\"skew_bps\":8,\"q_alpha\":1.5}" \
  "k_cut=$K:{$V,\"skew_bps\":8,\"l2_cut\":15}" \
  "k_gap=$K:{$V,\"skew_bps\":8,\"gap_k\":0.2,\"gap_margin_bps\":5}" 
rm -rf out/k2_smoke
python3 round8/backtest/backtest.py run --round r9 --field round9/fields/bt9_k2.json --sessions 1 --intervals 12 --out out/k2_smoke --us k_sk8
py round9/analysis/edge_report.py out/k2_smoke > out/k2_smoke_edges.txt
python3 round8/backtest/backtest.py run --round r9 --field round9/fields/bt9_k2.json --sessions "$SESSIONS" --parallel "$PAR" \
  --seed0 "$SEED0" --out round9/results/bt9_k2 --boot 2000 --us k_sk8
python3 -m round8.harsh.live_points --dir round9/results/bt9_k2 --base raj_v3 > round9/results/k2_live_points.txt
py round9/analysis/edge_report.py round9/results/bt9_k2 > round9/results/k2_edges.txt
echo DONE
