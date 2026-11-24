#!/bin/bash
# gate traces (one session, 150 intervals, seat 14 of seed 60000), after queue4: baseline and trk_split, arena8 open and live open
cd /workspace/IMC
while [ ! -f round8/agents/impact/queue4.done ]; do sleep 15; done
D="nice -n 5 .venv-r4/bin/python -m round8.agents.impact.diag --bot round8/agents/impact/bots/impact_b1.py --intervals 150 --seed 60000 --seat 14"
$D --params '{}' > round8/agents/impact/gate_base_default.txt 2>&1
$D --params '{}' --live-open > round8/agents/impact/gate_base_live.txt 2>&1
$D --params '{"rival_track": true, "gap_split": true}' > round8/agents/impact/gate_trk_default.txt 2>&1
$D --params '{"rival_track": true, "gap_split": true}' --live-open > round8/agents/impact/gate_trk_live.txt 2>&1
echo done > round8/agents/impact/queue5.done
