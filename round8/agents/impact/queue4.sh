#!/bin/bash
# after the 13:50 restart: one arena process at a time, resumable (OUT.partial.json)
cd /workspace/IMC
SM='"seat_map": {"60000": 14, "60001": 5, "60002": 19, "60003": 23, "60004": 10, "60005": 1}'
# 1. live-open, session order, balanced seats (resumes x2: baseline 6/6 and trk_split 3/6 cached)
nice -n 5 .venv-r4/bin/python -m round8.agents.impact.bench_x --bench @round8/agents/impact/vars2.json --field r6like --gen r8train --sessions 6 --intervals 300 --seed 60000 --workers 1 --quiet --opts "{\"order_mode\": \"session\", $SM, \"live_open\": true}" --out round8/agents/impact/x2_live.json > round8/agents/impact/x2_live.txt 2>&1
# 2. arena8 default (the protocol bench; baseline 60000-60002 seeded from the identical oracle-run sessions)
nice -n 5 .venv-r4/bin/python -m round8.arena8 --bench @round8/agents/impact/vars2.json --field r6like --gen r8train --sessions 6 --intervals 300 --seed 60000 --workers 1 --quiet --opts "{\"order_mode\": \"session\", $SM}" --out round8/agents/impact/b1.json > round8/agents/impact/b1.txt 2>&1
# 3. always last, live-open
nice -n 5 .venv-r4/bin/python -m round8.agents.impact.bench_x --bench @round8/agents/impact/vars2.json --field r6like --gen r8train --sessions 4 --intervals 300 --seed 60000 --workers 1 --quiet --opts '{"order_mode": "fixed", "seat_of": "ours", "seat": 0, "live_open": true}' --out round8/agents/impact/x3_last_live.json > round8/agents/impact/x3_last_live.txt 2>&1
# 4. always last, arena8 default
nice -n 5 .venv-r4/bin/python -m round8.arena8 --bench @round8/agents/impact/vars2.json --field r6like --gen r8train --sessions 4 --intervals 300 --seed 60000 --workers 1 --quiet --opts '{"order_mode": "fixed", "seat_of": "ours", "seat": 0}' --out round8/agents/impact/b2_last.json > round8/agents/impact/b2_last.txt 2>&1
echo done > round8/agents/impact/queue4.done
