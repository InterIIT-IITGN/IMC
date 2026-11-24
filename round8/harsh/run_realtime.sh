#!/bin/sh
# Real-time 23-bot backtest (Kalp's backtester: the kit's exchange + one kit runner per bot, 5 s intervals, 6-CPU container)
# with harsh_r8_v1 ("3089") and v3 in the SAME sessions, live R8 half-lives (HL_MULT 0.5). ~35 min per session.
#   sh round8/harsh/run_realtime.sh [SESSIONS] [PARALLEL]        (Linux with Docker; image: backtest.py build)
# Report: python3 round8/backtest/backtest.py report --out round8/results/bt_h1 --us 3089
#         python3 round8/backtest/race_stats.py round8/results/bt_h1
cd "$(dirname "$0")/../.."
N=${1:-4}; P=${2:-1}
python3 round8/backtest/backtest.py run --field round8/fields/bt_h1.json --sessions "$N" --parallel "$P" --seed0 860000 \
    --hidden '{"HL_MULT": 0.5}' --out round8/results/bt_h1
