#!/bin/sh
# Latency stress (round6 engine model: a hedge-time batch lands a row late with p=latency, a late batch is rejected with
# p=stale; all dealers). Intra-interval trading needs speed; this checks the teammates' gap trades vs our v3.
cd "$(dirname "$0")/.."
while pgrep -f "run_h2h_teammates.sh|run_q_alpha.sh" > /dev/null; do sleep 20; done
PY=.venv-r4/bin/python
X="$PY -m round8.agents.impact.bench_x --workers 4 --quiet --field r6like --bench @round8/results/l_variants.json"
S2='{"91000": 20, "91001": 23, "91002": 7, "91003": 4, "91004": 14, "91005": 17, "91006": 10, "91007": 1}'
S3='{"90000": 5, "90001": 1, "90002": 19, "90003": 21, "90004": 23, "90005": 15}'
$X --gen holdout --sessions 8 --intervals 139 --seed 91000 --opts "{\"order_mode\": \"session\", \"seat_map\": $S2, \"live_open\": true, \"latency\": 0.5, \"stale\": 0.3}" --out round8/results/l2_holdout_lat.json > round8/results/l2_holdout_lat.txt 2>&1
$X --gen r8 --sessions 6 --intervals 400 --seed 90000 --opts "{\"order_mode\": \"session\", \"seat_map\": $S3, \"live_open\": true, \"latency\": 0.5, \"stale\": 0.3}" --out round8/results/l1_fresh_lat.json > round8/results/l1_fresh_lat.txt 2>&1
