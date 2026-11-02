#!/bin/bash
# Frozen V5 validation, fresh seeds (2,000,000+). Python 3.11 + numpy 2.3.5.
set -x
cd /workspace/IMC
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
PY=.venv-r4/bin/python
B="v5=round4/strategies/raj_r4_v5.py harsh=round4/strategies/harsh_r4_v1.py v4=round4/strategies/raj_r4_v4.py"
$PY -m round4.v5.run --bots $B --scen local,kalp_total --pops competitive,volwar,hogwar --sessions 10 --seed 2000000 --out out/v5/val/team.json > out/v5/val/team.txt 2>&1
$PY -m round4.v5.run --bots $B --scen gap_small,gap_large,fast,slow,walk,reveal,vol2,strong_cust,vol_limits,no_impact --pops competitive --sessions 6 --seed 2001000 --out out/v5/val/stress.json > out/v5/val/stress.txt 2>&1
$PY -m round4.v5.run --field strong --bots $B --scen local,kalp_total --pops competitive,hogwar --sessions 5 --seed 2002000 --out out/v5/val/strong.json > out/v5/val/strong.txt 2>&1
$PY -m round4.v5.sweep --solo --variants '{}' --scen local,kalp_total --pops competitive,volwar,hogwar --sessions 4 --seed 2003000 > out/v5/val/solo_v5.txt 2>&1
$PY -m round4.v5.sweep --solo --bot round4/strategies/harsh_r4_v1.py --variants '{}' --scen local,kalp_total --pops competitive,volwar,hogwar --sessions 4 --seed 2003000 > out/v5/val/solo_harsh.txt 2>&1
for sc in fit volatile basis_walk; do
  $PY - "$sc" <<'PYEOF'
import json,sys
sc=sys.argv[1]
spec={"source":"synth","scenario":sc,"intervals":100,"rfqs":50,"starts":[0],"repeats":6,"seed":2004000,"teams":3,
 "bots":[{"name":"v5","path":"round4/strategies/raj_r4_v5.py","params":{}},
         {"name":"harsh","path":"round4/strategies/harsh_r4_v1.py","params":{}},
         {"name":"v4","path":"round4/strategies/raj_r4_v4.py","params":{}}]}
open(f"round4/v5/specs/val_raj_{sc}.json","w").write(json.dumps(spec,indent=1))
PYEOF
  $PY -m round4.sim.arena --spec round4/v5/specs/val_raj_$sc.json --output out/v5/val/raj_$sc.json --jobs 4 > out/v5/val/raj_$sc.txt 2>&1
done
echo ALLDONE
