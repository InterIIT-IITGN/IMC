#!/bin/sh
# Final tests of harsh_r7_v2 on data not used to choose it (run from the repo root): sh round7/harsh/confirm_v2.sh
set -e
BOTS='[["kalp_fast", "round7/strategies/kalp_harsh_r7_fast.py", {}], ["bhavay", "round7/bhavay/Bhavay_r7_v2.py", {}],
       ["sayeed_new", "round7/sayeed/sayeed_r7.py", {}], ["harsh_v2", "round7/harsh/snap/v2.py", {}]]'
S="python -m round7.harsh.seats --design williams --workers 18"
$S --bots "$BOTS" --name cs1_train   --gen r7train --sessions 8  --intervals 400 --seed 64500
$S --bots "$BOTS" --name cs2_holdout --gen holdout --sessions 12 --intervals 139 --seed 96600
$S --bots "$BOTS" --name cs3_r7      --gen r7      --sessions 12 --intervals 400 --seed 99500
V='{"b2": ["round7/bhavay/Bhavay_r7_v2.py", {}], "v2": ["round7/harsh/snap/v2.py", {}]}'
A="python -m round7.harsh.bench2 --field r6like --workers 18"
$A --variants "$V" --name ca2_holdout --gen holdout --sessions 16 --intervals 139 --seed 96500
$A --variants "$V" --name ca1_r7      --gen r7      --sessions 12 --intervals 400 --seed 96000
