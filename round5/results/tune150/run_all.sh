#!/bin/bash
# Tune every team strategy at the live spec (100 intervals, 150 RFQs/interval): train rows + synthflow-150, tuning seeds 101+
cd "$(dirname "$0")/../../.."
D=round5/arena/bots
O='{"field":"bots","rfqs":150,"arb_mults":[1.0,1.506,2.4,3.2]}'
run() { python round5/sim/grid.py "$1" --grid "$2" --source replay,synthflow --rows 0,1800 --sessions 10 --seed0 101 --opts "$O" --objective points --out round5/results/tune150/$3.csv > round5/results/tune150/$3.txt 2>&1; }
run round5/strategies/kalp_r5_v3.py '{"lam_o":[15,30,60],"lam_v":[1500,3750],"budget_frac":[0.1,0.2,0.3]}' kalp
run $D/harsh_r5_v2.py '{"lam_o":[50,80],"lam_v_bps":[15,25,40],"spend_frac":[0.2,0.3]}' harshA
run $D/harsh_strategy_r5_v2.py '{"lam_o":[60,80],"lam_v_bps":[25,40,55],"spend_frac":[0.25,0.35]}' harshB
run $D/bhavay_r5_v1.py '{"th":[0.4,0.6,0.9],"spend_frac":[0.2,0.45,0.7]}' bhavay
run $D/raj_r5_v1.py '{"subsidy_volume":[0.2,0.4,0.8],"spend_fraction":[0.2,0.4,0.6]}' raj
echo DONE > round5/results/tune150/DONE
