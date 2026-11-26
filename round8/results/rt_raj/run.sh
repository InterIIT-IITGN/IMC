#!/usr/bin/env bash
# Real-time test of raj_v3 vs the teammates' bots (round8/raj/README.md "Is raj_v3 the best?").
# Needs a kalp_r8 checkout (backtester + bots) with Harsh's harsh_r8_v2.py, live_points.py and r7/scoring.csv from harsh_r8,
# and this field.json copied to round8/fields/bt_rt_raj.json. Python 3.12 venv OUTSIDE the repo (the runner's --isolate
# hides site-packages under the repo root): python3.12 -m venv ../venv312 && ../venv312/bin/pip install numpy==2.3.5 websockets==16.0
set -euo pipefail
PY=${PY:-../venv312/bin/python}
$PY round8/backtest/backtest.py run --native --python $PY --cpuset "0,1,2,3" --cpus 4 \
  --field round8/fields/bt_rt_raj.json --sessions ${N:-12} --seed0 950000 --out out/rt_raj --boot 0 \
  --hidden '{"IMPACT_CAP": [0.002, 0.010]}'
$PY round8/backtest/backtest.py report --out out/rt_raj --us raj_v3
python3 -m round8.harsh.live_points --dir out/rt_raj --base raj_v3
