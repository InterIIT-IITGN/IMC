#!/bin/bash
# Final comparison for the team's decision: every candidate ALONE vs the R4 team-model field, live spec (synthflow 150 RFQs) + history holdout.
cd "$(dirname "$0")/../../.."
D=round5/arena/bots
python round5/sim/run.py $D/kalp_r5_v5.py $D/kalp_r5_v4.py $D/kalp_r5_v1.py $D/harsh_r5_v2.py $D/harsh_strategy_r5_v2.py \
  $D/hem_v1.py $D/hem_v2.py $D/hem_v3.py $D/bhavay_r5_v1.py $D/raj_r5_v1.py \
  --source replay,synthflow --rows 1800,3001 --sessions 12 --rounds 2 --seed0 11 \
  --opts '{"field":"bots","rfqs":150,"quote_every":"tick","arb_mults":[1.0,1.506,2.4,3.2]}' --json round5/arena/results8/solo.json > round5/arena/results8/solo.txt 2>&1
echo DONE > round5/arena/results8/DONE
