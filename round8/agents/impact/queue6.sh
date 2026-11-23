#!/bin/bash
# replaces queue4/5 after b1 (which keeps running): always-last x3 each, the split-only control in live-open, gate traces
cd /workspace/IMC
while pgrep -f "out round8/agents/impact/b1.json" > /dev/null; do sleep 10; done
# 3. always last, live-open (3 sessions)
nice -n 5 .venv-r4/bin/python -m round8.agents.impact.bench_x --bench @round8/agents/impact/vars2.json --field r6like --gen r8train --sessions 3 --intervals 300 --seed 60000 --workers 1 --quiet --opts '{"order_mode": "fixed", "seat_of": "ours", "seat": 0, "live_open": true}' --out round8/agents/impact/x3_last_live.json > round8/agents/impact/x3_last_live.txt 2>&1
# 4. always last, arena8 default (3 sessions)
nice -n 5 .venv-r4/bin/python -m round8.arena8 --bench @round8/agents/impact/vars2.json --field r6like --gen r8train --sessions 3 --intervals 300 --seed 60000 --workers 1 --quiet --opts '{"order_mode": "fixed", "seat_of": "ours", "seat": 0}' --out round8/agents/impact/b2_last.json > round8/agents/impact/b2_last.txt 2>&1
# 5. control: gap_split without tracking, live-open, same sessions as x2 (baseline and trk_split cached)
SM='"seat_map": {"60000": 14, "60001": 5, "60002": 19, "60003": 23, "60004": 10, "60005": 1}'
nice -n 5 .venv-r4/bin/python -m round8.agents.impact.bench_x --bench @round8/agents/impact/vars3.json --field r6like --gen r8train --sessions 6 --intervals 300 --seed 60000 --workers 1 --quiet --opts "{\"order_mode\": \"session\", $SM, \"live_open\": true}" --out round8/agents/impact/x2_live.json > round8/agents/impact/x2c_live.txt 2>&1
# 6. gate traces (seat 14 of seed 60000, 150 intervals)
D="nice -n 5 .venv-r4/bin/python -m round8.agents.impact.diag --bot round8/agents/impact/bots/impact_b1.py --intervals 150 --seed 60000 --seat 14"
$D --params '{}' > round8/agents/impact/gate_base_default.txt 2>&1
$D --params '{}' --live-open > round8/agents/impact/gate_base_live.txt 2>&1
$D --params '{"rival_track": true, "gap_split": true}' > round8/agents/impact/gate_trk_default.txt 2>&1
$D --params '{"rival_track": true, "gap_split": true}' --live-open > round8/agents/impact/gate_trk_live.txt 2>&1
echo done > round8/agents/impact/queue6.done
