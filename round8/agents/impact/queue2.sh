#!/bin/bash
# queued: live-open bench after the post-oracle diagnostics (one arena process at a time)
cd /workspace/IMC
while [ ! -f round8/agents/impact/after_oracle.done ]; do sleep 10; done
nice -n 5 .venv-r4/bin/python -m round8.agents.impact.bench_x --bench @round8/agents/impact/vars1.json --field r6like --gen r8train --sessions 6 --intervals 300 --seed 60000 --workers 1 --quiet --opts '{"order_mode": "session", "seat_map": {"60000": 14, "60001": 5, "60002": 19, "60003": 23, "60004": 10, "60005": 1}, "live_open": true}' --out round8/agents/impact/x2_live.json > round8/agents/impact/x2_live.txt 2>&1
echo done > round8/agents/impact/queue2.done
