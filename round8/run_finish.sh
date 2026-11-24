#!/bin/sh
# Finishing queue (2026-11-24): the agents' leads on unseen data, live-like open (bench_x "live_open") and default open.
cd "$(dirname "$0")/.."
PY=.venv-r4/bin/python
X="$PY -m round8.agents.impact.bench_x --workers 4 --quiet --field r6like"
S1='{"90000": 5, "90001": 1, "90002": 19, "90003": 21, "90004": 23, "90005": 15, "90006": 11, "90007": 13, "90008": 7, "90009": 9, "90010": 17, "90011": 3}'
S2='{"91000": 20, "91001": 23, "91002": 7, "91003": 4, "91004": 14, "91005": 17, "91006": 10, "91007": 1}'
$X --bench @round8/results/f_variants.json --gen r8 --sessions 12 --intervals 400 --seed 90000 --opts "{\"order_mode\": \"session\", \"seat_map\": $S1, \"live_open\": true}" --out round8/results/f1_fresh_live.json > round8/results/f1_fresh_live.txt 2>&1
$X --bench @round8/results/f_variants.json --gen holdout --sessions 8 --intervals 139 --seed 91000 --opts "{\"order_mode\": \"session\", \"seat_map\": $S2, \"live_open\": true}" --out round8/results/f2_holdout_live.json > round8/results/f2_holdout_live.txt 2>&1
$X --bench @round8/results/f2_variants.json --gen r8 --sessions 8 --intervals 400 --seed 93000 --opts '{"order_mode": "fixed", "seat_of": "ours", "seat": 0, "live_open": true}' --out round8/results/f3_last_live.json > round8/results/f3_last_live.txt 2>&1
$PY -m round8.arena8 --workers 4 --quiet --field r6like --bench @round8/results/f3_variants.json --gen r8 --sessions 12 --intervals 400 --seed 90000 --opts "{\"order_mode\": \"session\", \"seat_map\": $S1}" --out round8/results/f4_fresh_default.json > round8/results/f4_fresh_default.txt 2>&1
$X --bench @round8/results/f2_variants.json --gen r8train --sessions 6 --intervals 400 --seed 64000 --opts '{"order_mode": "session", "acc_mult": 0.0, "live_open": true}' --out round8/results/f5_unf_live.json > round8/results/f5_unf_live.txt 2>&1
