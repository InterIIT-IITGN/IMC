#!/bin/bash
# queued: runs after the oracle bench (one arena process at a time)
cd /workspace/IMC
while pgrep -f "vars_oracle.json" > /dev/null; do sleep 10; done
nice -n 5 .venv-r4/bin/python -m round8.agents.impact.bench_x --bench @round8/agents/impact/vars0b.json --field r6like --gen r8train --sessions 1 --intervals 40 --seed 60000 --workers 1 --quiet --opts '{"order_mode": "session", "seat_map": {"60000": 14}}' --out round8/agents/impact/b0x_equiv.json > round8/agents/impact/b0x_equiv.txt 2>&1
nice -n 5 .venv-r4/bin/python -m round8.agents.impact.diag --intervals 60 --seed 60000 --seat 12 --live-open --out round8/agents/impact/diag_s12_live.npz > round8/agents/impact/diag_s12_live.txt 2>&1
nice -n 5 .venv-r4/bin/python -m round8.agents.impact.diag --intervals 60 --seed 60000 --seat 20 --live-open > round8/agents/impact/diag_s20_live.txt 2>&1
nice -n 5 .venv-r4/bin/python -m round8.agents.impact.diag --intervals 60 --seed 60000 --seat 20 > round8/agents/impact/diag_s20.txt 2>&1
echo done > round8/agents/impact/after_oracle.done
