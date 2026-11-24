#!/bin/sh
# part 5: uninformed customers for the baseline and its two open options, after part 4
cd "$(dirname "$0")/.."
PY=.venv-r4/bin/python
until grep -q Paired round8/results/c4_limits.txt 2>/dev/null; do sleep 15; done
$PY -m round8.arena8 --field r6like --gen r8train --sessions 8 --intervals 400 --seed 50000 --workers 4 --quiet --bench @round8/results/u2_variants.json --opts '{"acc_mult": 0.0}' --out round8/results/b9_uninformed2.json > round8/results/b9_uninformed2.txt 2>&1
