#!/usr/bin/env bash
# R9 field 3 (R8-live-calibrated rivals; selection, execution, both). WORKSTATION ONLY, from the repo root:
#   setsid nohup bash round9/backtest/run_k3.sh > out/k3.log 2>&1 < /dev/null &
# build the bot -> checks -> smoke (12 intervals) -> SESSIONS x 400 intervals (resumable) -> reports.
set -euo pipefail
cd "$(dirname "$0")/../.."
SESSIONS=${SESSIONS:-30}; PAR=${PAR:-4}; SEED0=${SEED0:-995000}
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
py round9/fields/make_live_field.py round9/fields/bt9_k3.json \
  "raj_v3=round9/strategies/raj_r9_v3.py" \
  "c_sel=$K:{\"grid_lo\":-400,\"rival_key\":\"class\",\"edge_beta\":true,\"order_val_max\":10,\"flow_val_max\":40,\"q_alpha\":1.5,\"l2_cut\":30,\"skew_bps\":8}" \
  "c_sel20=$K:{\"grid_lo\":-400,\"rival_key\":\"class\",\"edge_beta\":true,\"order_val_max\":10,\"flow_val_max\":40,\"q_alpha\":1.5,\"l2_cut\":30}" \
  "c_exec=$K:{\"book_margin_bps\":5,\"book_gamma\":3,\"gap_k\":0.2,\"gap_margin_bps\":4,\"gap_every\":0.4,\"gap_skew\":true,\"gap_max_lots\":6}" \
  "c_all=$K:{\"grid_lo\":-400,\"rival_key\":\"class\",\"edge_beta\":true,\"order_val_max\":10,\"flow_val_max\":40,\"q_alpha\":1.5,\"l2_cut\":30,\"skew_bps\":8,\"book_margin_bps\":5,\"book_gamma\":3,\"gap_k\":0.2,\"gap_margin_bps\":4,\"gap_every\":0.4,\"gap_skew\":true,\"gap_max_lots\":6}" \
  "c_soft=$K:{\"grid_lo\":-400,\"rival_key\":\"class\",\"edge_beta\":true,\"order_val_max\":10,\"flow_val_max\":40,\"q_alpha\":1.5,\"l2_cut\":30,\"skew_bps\":8,\"book_margin_bps\":3,\"book_gamma\":2.5,\"gap_k\":0.2,\"gap_margin_bps\":4,\"gap_every\":0.4,\"gap_skew\":true,\"gap_max_lots\":6}" \
  "c_nogap=$K:{\"grid_lo\":-400,\"rival_key\":\"class\",\"edge_beta\":true,\"order_val_max\":10,\"flow_val_max\":40,\"q_alpha\":1.5,\"l2_cut\":30,\"skew_bps\":8,\"book_margin_bps\":5,\"book_gamma\":3}"
rm -rf out/k3_smoke
python3 round8/backtest/backtest.py run --round r9 --field round9/fields/bt9_k3.json --sessions 1 --intervals 12 --out out/k3_smoke --us c_all
py round9/analysis/edge_report.py out/k3_smoke > out/k3_smoke_edges.txt
python3 round8/backtest/backtest.py run --round r9 --field round9/fields/bt9_k3.json --sessions "$SESSIONS" --parallel "$PAR" \
  --seed0 "$SEED0" --out round9/results/bt9_k3 --boot 2000 --us c_all
python3 -m round8.harsh.live_points --dir round9/results/bt9_k3 --base raj_v3 > round9/results/k3_live_points.txt
py round9/analysis/edge_report.py round9/results/bt9_k3 > round9/results/k3_edges.txt
echo DONE
