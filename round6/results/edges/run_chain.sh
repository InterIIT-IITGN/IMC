#!/bin/bash
# queued crowded-arena experiments (E24-E27); each writes a .txt and a .json in round6/results/edges/
cd "$(dirname "$0")/../../.."
B=round6/strategies/kalp_r6_balanced.py
C="{\"bal\": [\"$B\", {}], \"hf\": [\"$B\", {\"fair_mode\": \"hybrid\", \"fade\": true}], \"hf_m2\": [\"$B\", {\"fair_mode\": \"hybrid\", \"fade\": true, \"fade_margin_bps\": 2.0}], \"hf_m10\": [\"$B\", {\"fair_mode\": \"hybrid\", \"fade\": true, \"fade_margin_bps\": 10.0}], \"hf_k05\": [\"$B\", {\"fair_mode\": \"hybrid\", \"fade\": true, \"fade_k\": 0.5}]}"
run() { python -m round6.sim.arena_pair --sessions 12 --intervals 60 --workers 10 --cands "$C" "$@" 2>&1 | grep -v "Warn\|_methods\|ret = " ; }
run --crowd racers6 --order last --out round6/results/edges/a2_racers6_last.json > round6/results/edges/a2.txt
run --crowd mixed6 --order random --out round6/results/edges/a3_mixed6.json > round6/results/edges/a3.txt
run --crowd hedgers6 --order random --out round6/results/edges/a4_hedgers6.json > round6/results/edges/a4.txt
run --crowd racers6 --order random --opts '{"version_on_trade": true}' --out round6/results/edges/a5_racers6_vot.json > round6/results/edges/a5.txt
run --crowd racers6f --order random --out round6/results/edges/a6_racers6f.json > round6/results/edges/a6.txt
echo CHAIN DONE
