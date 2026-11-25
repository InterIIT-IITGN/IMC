#!/bin/sh
# Stage 1 (TUNING, training generator only): one lever at a time on best_r8, latency 0.5 / stale 0.3, balanced seats
cd "$(dirname "$0")/../.."
S=$(cat round8/beat/seats70.json)
.venv-r4/bin/python -m round8.agents.impact.bench_x --workers 4 --quiet --field r6like --bench @round8/beat/s1_variants.json --gen r8train --sessions 8 --intervals 400 --seed 70000 --opts "{\"order_mode\": \"session\", \"seat_map\": $S, \"live_open\": true, \"latency\": 0.5, \"stale\": 0.3}" --out round8/beat/s1.json > round8/beat/s1.txt 2>&1
