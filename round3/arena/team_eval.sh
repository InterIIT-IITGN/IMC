#!/usr/bin/env bash
# Team comparison for the R3 report: every teammate's final bot (R3 port), arena + individual points + PnL stress.
set -e
export PYTHONUTF8=1
P=round3/arena/ports
R=round3/arena/results
BOTS=(
  round3/strategies/sayeed_r3_mm.py
  round3/final_submission/3089_round3.py
  round3/strategies/kalp_r3_v1.py
  $P/kalp_v6_round1_r3.py
  $P/kalp_r2_v7_r3.py
  $P/sub_r2_3089_r3.py
  $P/kalp_harsh_r2_v1_r3.py
  $P/hem_round1_v3_r3.py
  $P/hem_r2_v2_r3.py
  $P/raj_v4_round1_r3.py
  "$P/sayeed_r1_v5_r3.py:{\"lam_order\":1.0,\"lam_notional\":2.0,\"min_unit_profit\":-0.06,\"probe\":false}"
  "$P/kalp_v6_round1_r3.py:{\"win_bonus\":0.4,\"min_profit\":-0.06}"
)
RAW=()
for n in kalp_v6_round1 kalp_r2_v7 sub_r2_3089 kalp_harsh_r2_v1 hem_round1_v3 hem_r2_v2 raj_v4_round1 sayeed_r1_v5; do
  RAW+=("$P/${n}_r3.py:{\"r3_book\":false}")
done
python round3/arena/arena.py "${BOTS[@]}" --pop competitive,trend,hogwar --source synth,replay --rounds 2 --sessions 40 \
  --seed0 11000 --dump $R/team_arena.json > $R/team_arena.txt 2>&1
python round3/sim/points.py "${BOTS[@]}" --pop all --rounds 2 --sessions 40 --seed0 12000 \
  --dump $R/team_points.json > $R/team_points.txt 2>&1
python round3/sim/run.py "${BOTS[@]}" "${RAW[@]}" --customers fit,impact --field mixed --sessions 200 --seed0 13000 \
  --dump $R/team_pnl.json > $R/team_pnl.txt 2>&1
python round3/sim/run.py "${BOTS[@]}" --customers fit,impact --field mixed --sessions 200 --seed0 13000 --drift-mult 0 \
  --dump $R/team_nodrift.json > $R/team_nodrift.txt 2>&1
python round3/sim/run.py "${BOTS[@]}" --source replay --field mixed,tight --sessions 150 \
  --dump $R/team_replay.json > $R/team_replay.txt 2>&1
echo done
