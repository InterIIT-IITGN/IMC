#!/bin/bash
# Larger final test, live spec (100 intervals; synthflow at 150 RFQs/interval; history holdout rows 1800-3000), R4 team-model field.
cd "$(dirname "$0")/../../.."
D=round5/arena/bots
BOTS="$D/kalp_r5_v5.py $D/kalp_r5_v4.py $D/kalp_r5_v1.py $D/harsh_r5_v2.py $D/harsh_strategy_r5_v2.py $D/hem_v1.py $D/hem_v2.py $D/hem_v3.py $D/bhavay_r5_v1.py $D/raj_r5_v1.py"
# 1. each bot alone vs the field: 3 rounds x 16 sessions per source, new seeds
python round5/sim/run.py $BOTS --source replay,synthflow --rows 1800,3001 --sessions 16 --rounds 3 --seed0 21 \
  --opts '{"field":"bots","rfqs":150,"quote_every":"tick","arb_mults":[1.0,1.506,2.4,3.2]}' --json round5/arena/results9/solo.json > round5/arena/results9/solo.txt 2>&1
echo SOLO_DONE > round5/arena/results9/SOLO_DONE
# 2. all 10 bots in the same sessions (+ 13 field rivals): 2 rounds x 12 sessions per source
python round5/arena/arena.py $BOTS --source replay,synthflow --rows 1800,3001 --sessions 12 --rounds 2 --seed0 31 \
  --opts '{"field":"bots","rfqs":150}' --dump round5/arena/results9/arena.json > round5/arena/results9/arena.txt 2>&1
echo DONE > round5/arena/results9/DONE
