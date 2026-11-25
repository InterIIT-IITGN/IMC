#!/bin/sh
# Teammates' new R8 bots (kalp_r8: harsh_r8_v1, best_r8) on the exact sessions where our v3 was confirmed (paired via pair8 with g1/g2/g3)
cd "$(dirname "$0")/.."
while pgrep -f run_h2h_teammates.sh > /dev/null; do sleep 20; done
PY=.venv-r4/bin/python
X="$PY -m round8.agents.impact.bench_x --workers 4 --quiet --field r6like --bench @round8/results/q_variants.json"
S1='{"90000": 5, "90001": 1, "90002": 19, "90003": 21, "90004": 23, "90005": 15, "90006": 11, "90007": 13, "90008": 7, "90009": 9, "90010": 17, "90011": 3}'
S2='{"91000": 20, "91001": 23, "91002": 7, "91003": 4, "91004": 14, "91005": 17, "91006": 10, "91007": 1}'
$X --gen holdout --sessions 8 --intervals 139 --seed 91000 --opts "{\"order_mode\": \"session\", \"seat_map\": $S2, \"live_open\": true}" --out round8/results/q2_holdout_live.json > round8/results/q2_holdout_live.txt 2>&1
$X --gen r8 --sessions 12 --intervals 400 --seed 90000 --opts "{\"order_mode\": \"session\", \"seat_map\": $S1, \"live_open\": true}" --out round8/results/q1_fresh_live.json > round8/results/q1_fresh_live.txt 2>&1
$X --gen r8 --sessions 8 --intervals 400 --seed 93000 --opts '{"order_mode": "fixed", "seat_of": "ours", "seat": 0, "live_open": true}' --out round8/results/q3_last_live.json > round8/results/q3_last_live.txt 2>&1
