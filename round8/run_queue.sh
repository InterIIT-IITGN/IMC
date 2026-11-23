#!/bin/sh
# R8 test queue (resumable: each bench checkpoints every finished session to OUT.partial.json)
cd "$(dirname "$0")/.."
PY=.venv-r4/bin/python
B="$PY -m round8.arena8 --field r6like --gen r8train --sessions 8 --intervals 400 --seed 50000 --workers 4 --quiet"
$B --bench @round8/results/g_variants.json --opts '{"order_mode": "session"}' --out round8/results/b5_session.json > round8/results/b5_session.txt 2>&1
$B --bench @round8/results/g_variants.json --opts '{"order_mode": "fixed", "seat_of": "ours", "seat": 0}' --out round8/results/b6_last.json > round8/results/b6_last.txt 2>&1
$B --bench @round8/results/k_variants.json --out round8/results/b7_knobs.json > round8/results/b7_knobs.txt 2>&1
