#!/bin/sh
# R8 test queue part 2 (resumable). Waits for the session-order gate test, then: seat always last, then the knobs with
# balanced seats (session order, our seat spread evenly over 1..23 across the 8 sessions).
cd "$(dirname "$0")/.."
PY=.venv-r4/bin/python
until grep -q Paired round8/results/b5_session.txt 2>/dev/null; do sleep 15; done
B="$PY -m round8.arena8 --field r6like --gen r8train --sessions 8 --intervals 400 --seed 50000 --workers 4 --quiet"
$B --bench @round8/results/g_variants.json --opts '{"order_mode": "fixed", "seat_of": "ours", "seat": 0}' --out round8/results/b6_last.json > round8/results/b6_last.txt 2>&1
SEATS='{"50000": 17, "50001": 1, "50002": 4, "50003": 14, "50004": 7, "50005": 20, "50006": 10, "50007": 23}'
$B --bench @round8/results/k2_variants.json --opts "{\"order_mode\": \"session\", \"seat_map\": $SEATS}" --out round8/results/b7_knobs_bal.json > round8/results/b7_knobs_bal.txt 2>&1
