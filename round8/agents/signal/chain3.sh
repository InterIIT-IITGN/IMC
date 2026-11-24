#!/bin/bash
cd /workspace/IMC
while [ ! -f round8/agents/signal/chain2.done ]; do sleep 10; done
PY=".venv-r4/bin/python"
OPTS_INF='{"order_mode": "session", "seat_map": {"62000": 1, "62001": 10, "62002": 23, "62003": 14, "62004": 5, "62005": 19}}'
MIX='{"trace": true, "cust_mix": true, "theta_lag": 1, "mix_pi": 0.8}'
ALL='{"trace": true, "cust_mix": true, "theta_lag": 1, "mix_pi": 0.8, "bridge": true, "cust_lag": 1}'
nice -n 5 $PY round8/agents/signal/probe.py --seat 10 --intervals 25 --seed 64002 --params "$ALL" --every 5 > round8/agents/signal/probe_smoke_all.txt 2>&1
nice -n 5 $PY round8/agents/signal/probe.py --seat 10 --intervals 60 --seed 64001 --params "$MIX" --opts '{"acc_mult": 0.0}' --every 5 > round8/agents/signal/probe_unf_mix.txt 2>&1
nice -n 5 $PY round8/agents/signal/probe.py --seat 10 --intervals 60 --seed 64001 --params "$MIX" --opts '{"cust_perm": "reverse"}' --every 5 > round8/agents/signal/probe_rev_mix.txt 2>&1
nice -n 5 $PY -m round8.arena8 --bench @round8/agents/signal/vars_inf.json --field r6like --gen r8train --sessions 6 --intervals 300 --seed 62000 --workers 1 --quiet --opts "$OPTS_INF" --out round8/agents/signal/inf.json > round8/agents/signal/inf.txt 2>&1
echo done > round8/agents/signal/chain3.done
