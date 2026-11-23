#!/bin/bash
# sequential jobs of the signal agent (one arena process at a time)
cd /workspace/IMC
while kill -0 4277 2>/dev/null; do sleep 15; done
PY=".venv-r4/bin/python"
OPTS_INF='{"order_mode": "session", "seat_map": {"62000": 1, "62001": 10, "62002": 23, "62003": 14, "62004": 5, "62005": 19}}'
OPTS_UNF='{"order_mode": "session", "seat_map": {"62000": 1, "62001": 10, "62002": 23, "62003": 14, "62004": 5, "62005": 19}, "acc_mult": 0.0}'
nice -n 5 $PY -m round8.arena8 --bench @round8/agents/signal/vars_ident.json --field r6like --gen r8train --sessions 1 --intervals 40 --seed 62000 --workers 1 --quiet --opts "$OPTS_INF" --out round8/agents/signal/ident.json > round8/agents/signal/ident.txt 2>&1
nice -n 5 $PY round8/agents/signal/probe.py --seat 23 --intervals 150 --seed 64000 --params '{"trace": true}' --every 10 > round8/agents/signal/probe_inf_s23.txt 2>&1
nice -n 5 $PY -m round8.arena8 --bench @round8/agents/signal/vars_unf.json --field r6like --gen r8train --sessions 6 --intervals 300 --seed 62000 --workers 1 --quiet --opts "$OPTS_UNF" --out round8/agents/signal/unf.json > round8/agents/signal/unf.txt 2>&1
echo done > round8/agents/signal/chain1.done
