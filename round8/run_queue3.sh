#!/bin/sh
# part 3: uninformed customers (acc_mult 0: every customer at 0.5), after part 2
cd "$(dirname "$0")/.."
PY=.venv-r4/bin/python
until grep -q Paired round8/results/b7_knobs_bal.txt 2>/dev/null; do sleep 15; done
$PY -m round8.arena8 --field r6like --gen r8train --sessions 8 --intervals 400 --seed 50000 --workers 4 --quiet --bench @round8/results/u_variants.json --opts '{"acc_mult": 0.0}' --out round8/results/b8_uninformed.json > round8/results/b8_uninformed.txt 2>&1
