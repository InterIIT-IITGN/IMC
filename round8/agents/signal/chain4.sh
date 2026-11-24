#!/bin/bash
cd /workspace/IMC
while kill -0 699 2>/dev/null; do sleep 10; done
PY=".venv-r4/bin/python"
OPTS_INF='{"order_mode": "session", "seat_map": {"62000": 1, "62001": 10, "62002": 23, "62003": 14, "62004": 5, "62005": 19}}'
OPTS_UNF='{"order_mode": "session", "seat_map": {"62000": 1, "62001": 10, "62002": 23, "62003": 14, "62004": 5, "62005": 19}, "acc_mult": 0.0}'
nice -n 5 $PY round8/agents/signal/probe.py --seat 23 --intervals 150 --seed 64000 --params '{"trace": true}' --every 10 --live_open > round8/agents/signal/probe_inf_s23_live.txt 2>&1
nice -n 5 $PY -m round8.arena8 --bench @round8/agents/signal/vars_unf2.json --field r6like --gen r8train --sessions 6 --intervals 300 --seed 62000 --workers 1 --quiet --opts "$OPTS_UNF" --out round8/agents/signal/unf.json > round8/agents/signal/unf2.txt 2>&1
nice -n 5 $PY -m round8.arena8 --bench @round8/agents/signal/vars_inf3.json --field r6like --gen r8train --sessions 4 --intervals 300 --seed 62000 --workers 1 --quiet --opts "$OPTS_INF" --out round8/agents/signal/inf.json > round8/agents/signal/inf3.txt 2>&1
echo done > round8/agents/signal/chain4.done
