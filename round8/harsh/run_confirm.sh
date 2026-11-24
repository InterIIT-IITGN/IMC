#!/bin/sh
# Confirmation of harsh_r8_v1 on data NEVER used for tuning (tuning used only --gen r8train, seeds 70000-70007 and 71000-71007).
#   C1  fresh seeds of the full-history generator, live-like open, half-life x0.5, balanced seats, 8 x 400
#   C2  the real held-out half (history intervals 151-300 replayed), live-like open, half-life x0.5, 8 x 139
#   C3  fresh seeds, half-life x1.0 (the kit's values: insurance if the live half-life is not halved), 8 x 250
#   C4  fresh seeds, customers carry no information (acc_mult 0): the eligibility cliff, 8 x 250
#   C5  fresh seeds, the three team rivals replaced by v3 clones (tracker on): a smarter field, 8 x 250
# Variants take the `ours` slot in the same sessions (paired). Report: python -m round8.harsh.report_h FILE
cd "$(dirname "$0")/../.."
PY=${PY:-python}
W=${W:-8}
X="$PY -m round8.harsh.bench_h --workers $W --quiet --field r6like"
R=round8/harsh/results
S1='{"81000": 4, "81001": 19, "81002": 10, "81003": 1, "81004": 22, "81005": 13, "81006": 7, "81007": 16}'
S2='{"82000": 20, "82001": 3, "82002": 9, "82003": 15, "82004": 1, "82005": 12, "82006": 23, "82007": 6}'
S3='{"83000": 2, "83001": 14, "83002": 21, "83003": 8, "83004": 17, "83005": 5, "83006": 11, "83007": 23}'
CLONES='--swap t_harsh2=round8/harsh/v3_frozen.py --swap t_claude2=round8/harsh/v3_frozen.py:{"book_gamma":1.5} --swap t_sayeed=round8/harsh/v3_frozen.py:{"loss_frac":0.5}'
$X --bench @round8/harsh/vars_C1.json --gen r8 --sessions 8 --intervals 400 --seed 81000 \
   --opts "{\"order_mode\": \"session\", \"seat_map\": $S1, \"live_open\": true, \"hl_mult\": 0.5}" --out $R/C1_fresh.json > $R/C1_fresh.txt 2>&1
$X --bench @round8/harsh/vars_C.json --gen holdout --sessions 8 --intervals 139 --seed 82000 \
   --opts "{\"order_mode\": \"session\", \"seat_map\": $S2, \"live_open\": true, \"hl_mult\": 0.5}" --out $R/C2_holdout.json > $R/C2_holdout.txt 2>&1
$X $CLONES --bench @round8/harsh/vars_C.json --gen r8 --sessions 8 --intervals 250 --seed 83000 \
   --opts "{\"order_mode\": \"session\", \"seat_map\": $S3, \"live_open\": true, \"hl_mult\": 0.5}" --out $R/C5_clones.json > $R/C5_clones.txt 2>&1
$X --bench @round8/harsh/vars_C.json --gen r8 --sessions 8 --intervals 250 --seed 83000 \
   --opts "{\"order_mode\": \"session\", \"seat_map\": $S3, \"live_open\": true, \"hl_mult\": 1.0}" --out $R/C3_hl1.json > $R/C3_hl1.txt 2>&1
$X --bench @round8/harsh/vars_C.json --gen r8 --sessions 8 --intervals 250 --seed 83000 \
   --opts "{\"order_mode\": \"session\", \"seat_map\": $S3, \"live_open\": true, \"hl_mult\": 0.5, \"acc_mult\": 0.0}" --out $R/C4_uninformed.json > $R/C4_uninformed.txt 2>&1
echo done > $R/confirm.done
