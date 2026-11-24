#!/bin/sh
# part 4: confirmation on data never used for tuning (resumable), after part 3 (uninformed customers)
cd "$(dirname "$0")/.."
PY=.venv-r4/bin/python
until grep -q Paired round8/results/b8_uninformed.txt 2>/dev/null; do sleep 15; done
A="$PY -m round8.arena8 --workers 4 --quiet"
S1='{"90000": 5, "90001": 1, "90002": 19, "90003": 21, "90004": 23, "90005": 15, "90006": 11, "90007": 13, "90008": 7, "90009": 9, "90010": 17, "90011": 3}'
S2='{"91000": 20, "91001": 23, "91002": 7, "91003": 4, "91004": 14, "91005": 17, "91006": 10, "91007": 1}'
S3='{"92000": 4, "92001": 7, "92002": 1, "92003": 23, "92004": 14, "92005": 17, "92006": 10, "92007": 20}'
# 1. fresh seeds, full-history generator and roster, balanced seats
$A --bench @round8/results/c_variants.json --field r6like --gen r8 --sessions 12 --intervals 400 --seed 90000 --opts "{\"order_mode\": \"session\", \"seat_map\": $S1}" --out round8/results/c1_fresh.json > round8/results/c1_fresh.txt 2>&1
# 2. the real held-out half (intervals 151-300) replayed, balanced seats
$A --bench @round8/results/c_variants.json --field r6like --gen holdout --sessions 8 --intervals 139 --seed 91000 --opts "{\"order_mode\": \"session\", \"seat_map\": $S2}" --out round8/results/c2_holdout.json > round8/results/c2_holdout.txt 2>&1
# 3. every book rival a Sayeed-design bot
$A --bench @round8/results/c2_variants.json --field sayclone --gen r8 --sessions 8 --intervals 400 --seed 92000 --opts "{\"order_mode\": \"session\", \"seat_map\": $S3}" --out round8/results/c3_sayclone.json > round8/results/c3_sayclone.txt 2>&1
# 4. customers' hidden limits tighter than the demo's (1-10 bps)
$A --bench @round8/results/c2_variants.json --field r6like --gen r8 --sessions 8 --intervals 400 --seed 92000 --opts "{\"order_mode\": \"session\", \"seat_map\": $S3, \"limit_bps\": [1.0, 10.0]}" --out round8/results/c4_limits.json > round8/results/c4_limits.txt 2>&1
