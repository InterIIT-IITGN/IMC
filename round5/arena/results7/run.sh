#!/bin/bash
# Live-spec evaluation (100 intervals, 150 RFQs/interval on synthflow; real 100 on the history holdout), R4 team-model field.
cd "$(dirname "$0")/../../.."
D=round5/arena/bots
python round5/arena/arena.py $D/kalp_r5_v4.py $D/harsh_r5_v2.py $D/harsh_strategy_r5_v2.py $D/bhavay_r5_v1.py $D/raj_r5_v1.py \
  --source replay,synthflow --rows 1800,3001 --sessions 12 --rounds 2 --opts '{"field":"bots","rfqs":150}' \
  --dump round5/arena/results7/arena.json > round5/arena/results7/arena.txt 2>&1
python round5/sim/run.py $D/kalp_r5_v4.py $D/kalp_r5_v3.py $D/kalp_r5_v1.py $D/harsh_r5_v2.py $D/harsh_strategy_r5_v2.py $D/bhavay_r5_v1.py $D/raj_r5_v1.py \
  --source replay,synthflow --rows 1800,3001 --sessions 12 --rounds 2 \
  --opts '{"field":"bots","rfqs":150,"quote_every":"tick","arb_mults":[1.0,1.506,2.4,3.2]}' --json round5/arena/results7/solo.json > round5/arena/results7/solo.txt 2>&1
echo DONE > round5/arena/results7/DONE
