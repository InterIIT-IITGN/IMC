#!/bin/bash
# Validation of the fresh-analysis pick on unused seeds (6,000,000+), same candidate-independent strong field.
# Usage: bash round4/v5/validate_pick.sh 'pick=round4/strategies/FILE.py[:{json}]' [more candidates...]
cd "$(dirname "$0")/../.."
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
SC=local,kalp_total,no_impact,gap_small,gap_large,fast,slow,walk,reveal,vol2,strong_cust,vol_limits
mkdir -p out/v5/val2
.venv-r4/bin/python -m round4.v5.matrix --cands "$@" harsh=round4/strategies/harsh_r4_v1.py v5=round4/strategies/raj_r4_v5.py \
  --scen $SC --raj fit,volatile,basis_walk --sessions 6 --raj_sessions 8 --seed 6000000 --out out/v5/val2/matrix.json > out/v5/val2/matrix.txt 2>&1
.venv-r4/bin/python -m round4.v5.rescore out/v5/val2/matrix.json > out/v5/val2/rescored.txt 2>&1
echo VALDONE
