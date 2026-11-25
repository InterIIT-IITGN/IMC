#!/bin/sh
# Stage 2 (CONFIRMATION, unseen data, latency 0.5 / stale 0.3): fresh seeds (full-history generator) and the real held-out half
cd "$(dirname "$0")/../.."
X=".venv-r4/bin/python -m round8.agents.impact.bench_x --workers 4 --quiet --field r6like --bench @round8/beat/s2_variants.json"
S1='{"90000": 5, "90001": 1, "90002": 19, "90003": 21, "90004": 23, "90005": 15, "90006": 11, "90007": 13, "90008": 7, "90009": 9, "90010": 17, "90011": 3}'
S2='{"91000": 20, "91001": 23, "91002": 7, "91003": 4, "91004": 14, "91005": 17, "91006": 10, "91007": 1}'
$X --gen holdout --sessions 8 --intervals 139 --seed 91000 --opts "{\"order_mode\": \"session\", \"seat_map\": $S2, \"live_open\": true, \"latency\": 0.5, \"stale\": 0.3}" --out round8/beat/s2_holdout.json > round8/beat/s2_holdout.txt 2>&1
$X --gen r8 --sessions 12 --intervals 400 --seed 90000 --opts "{\"order_mode\": \"session\", \"seat_map\": $S1, \"live_open\": true, \"latency\": 0.5, \"stale\": 0.3}" --out round8/beat/s2_fresh.json > round8/beat/s2_fresh.txt 2>&1
