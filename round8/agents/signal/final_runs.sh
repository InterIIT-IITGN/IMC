#!/bin/bash
# usage: final_runs.sh VARSFILE  (VARSFILE = {"base": ..., "final": ...}); runs always-last, live-open and half-informed
cd /workspace/IMC
V=$1
PY=".venv-r4/bin/python"
while [ ! -f round8/agents/signal/chain4.done ]; do sleep 10; done
OPTS_LAST='{"order_mode": "fixed", "seat_of": "ours", "seat": 0}'
OPTS_LIVE='{"order_mode": "session", "seat_map": {"62000": 1, "62001": 10, "62002": 23, "62003": 14, "62004": 5, "62005": 19}, "live_open": true}'
OPTS_HALF='{"order_mode": "session", "seat_map": {"62000": 1, "62001": 10, "62002": 23, "62003": 14, "62004": 5, "62005": 19}, "acc_mult": 0.5}'
nice -n 5 $PY -m round8.arena8 --bench @$V --field r6like --gen r8train --sessions 4 --intervals 300 --seed 62000 --workers 1 --quiet --opts "$OPTS_LAST" --out round8/agents/signal/last.json > round8/agents/signal/last.txt 2>&1
nice -n 5 $PY -m round8.agents.impact.bench_x --bench @$V --field r6like --gen r8train --sessions 4 --intervals 300 --seed 62000 --workers 1 --quiet --opts "$OPTS_LIVE" --out round8/agents/signal/live.json > round8/agents/signal/live.txt 2>&1
nice -n 5 $PY -m round8.arena8 --bench @$V --field r6like --gen r8train --sessions 4 --intervals 300 --seed 62000 --workers 1 --quiet --opts "$OPTS_HALF" --out round8/agents/signal/half.json > round8/agents/signal/half.txt 2>&1
echo done > round8/agents/signal/final_runs.done
