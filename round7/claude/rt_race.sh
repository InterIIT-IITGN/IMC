#!/bin/bash
# Real-time two-bot race through the organisers' runner, both connection orders.  usage: rt_race.sh TAG A.py B.py SEED START_ROW PORT [INTERVALS] [SECONDS]
PY=/home/m4nny/Code/inter-iit/repo/.venv/bin/python
TAG=$1; A=$2; B=$3; SEED=$4; ROW=$5; PORT=$6; N=${7:-100}; SEC=${8:-2.0}
for ord in ab ba; do
  if [ $ord = ab ]; then X=$A; Y=$B; else X=$B; Y=$A; fi
  PYTHONIOENCODING=utf-8 $PY r7/r7_demo.py --bot $X --opponent $Y --opponents 0 --intervals $N --interval $SEC --seed $SEED \
    --start-row $ROW --skip-check --port $PORT --output out/rt/${TAG}_$ord > out/rt/${TAG}_$ord.log 2>&1
  echo "$TAG $ord first=$(basename $X) second=$(basename $Y)"; grep -E '^  dealer_[12] ' out/rt/${TAG}_$ord.log
done
