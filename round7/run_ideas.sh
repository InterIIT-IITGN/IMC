#!/usr/bin/env bash
# Runs every test of round7/IDEAS.md (A-E) in sequence; one output file per test in round7/results/ideas/.
#   bash round7/run_ideas.sh [ID ...]      (no IDs = all)
cd "$(dirname "$0")/.." || exit 1
OUT=round7/results/ideas; mkdir -p "$OUT"
W=11
PORT=round7/strategies/kalp_r7_port.py
EXP=round7/strategies/kalp_r7_exp.py
G="python -m round6.sim.grid"
GS="--round r7 --sessions 16 --intervals 200 --seed 7100 --workers $W"
RUN="python -m round6.sim.run $PORT --round r7 --sessions 8 --intervals 200 --seed 7400 --workers $W"
ARENA="python -m round6.sim.arena_pair --round r7 --sessions 8 --intervals 100 --seed 7300 --workers $W"
R7="\"VE4H\":0.561,\"XC0Y\":0.541,\"YW1W\":0.536,\"FO6W\":0.504,\"OY0D\":0.501,\"TC6O\":0.494,\"UK4Z\":0.494,\"LG9T\":0.492,\"GN9K\":0.457,\"VS9Y\":0.446,\"GW3U\":0.435"

run() {  # id, command...
  local id=$1; shift
  if [ -n "$SEL" ] && [[ " $SEL " != *" $id "* ]]; then return; fi
  echo "[$(date +%H:%M:%S)] $id"
  { echo "# $id"; echo "\$ $*"; local t0=$SECONDS; eval "$@" 2>&1; echo "# exit $? in $((SECONDS - t0)) s"; } > "$OUT/$id.txt"
}
SEL="$*"

# ---- A. signal and learning
run A1   "$G $PORT $GS --list '[{}, {\"prior_strength\":200.0}, {\"prior_strength\":1500.0}, {\"prior_strength\":5000.0}, {\"learn\":false}]'"
run A1h  "$G $PORT $GS --opts '{\"acc_mult\":0.5}' --list '[{}, {\"prior_strength\":200.0}, {\"prior_strength\":1500.0}, {\"prior_strength\":5000.0}, {\"learn\":false}]'"
run A2   "$G $PORT $GS --list '[{}, {\"roster\":{$R7,\"UA9J\":0.5}}, {\"roster\":{$R7,\"UA9J\":0.53}}]'"
run A2r  "$G $PORT --round r7 --source replay --sessions 6 --intervals 289 --seed 7200 --workers $W --list '[{}, {\"roster\":{$R7,\"UA9J\":0.5}}, {\"roster\":{$R7,\"UA9J\":0.53}}]'"
run A3   "$G $PORT $GS --list '[{}, {\"profile_lags\":6}, {\"profile_lags\":8}, {\"profile_prior\":10.0}, {\"profile_prior\":100.0}]'"
run A4   "$G $PORT $GS --list '[{}, {\"gate_from\":8,\"gate_w\":1.0}, {\"gate_from\":25,\"gate_w\":2.5}, {\"gate_from\":null}]'"
run A4u  "$G $PORT $GS --opts '{\"acc_mult\":0.0}' --list '[{}, {\"gate_from\":8,\"gate_w\":1.0}, {\"gate_from\":25,\"gate_w\":2.5}, {\"gate_from\":null}]'"
run A5   "$G $PORT $GS --list '[{}, {\"alpha_scale\":0.7}, {\"alpha_scale\":1.3}, {\"w_alpha\":0.8}, {\"w_alpha\":1.2}]'"

# ---- B. points
run B1   "$G $PORT $GS --list '[{}, {\"order_bonus\":8.0,\"vol_bonus_bps\":4.0}, {\"order_bonus\":4.0,\"vol_bonus_bps\":8.0}, {\"order_bonus\":10.0,\"vol_bonus_bps\":3.0}, {\"order_bonus\":3.0,\"vol_bonus_bps\":10.0}]'"
run B2   "$ARENA --crowd mixed6 --order last --cands '{\"base\": [\"$PORT\", {}], \"s10\": [\"$PORT\", {\"share_target\":0.10}], \"s25\": [\"$PORT\", {\"share_target\":0.25}], \"s25_boost8\": [\"$PORT\", {\"share_target\":0.25,\"boost_max\":8.0}]}'"
run B3   "$G $EXP $GS --list '[{}, {\"q10_mult\":1.5}, {\"q10_mult\":2.0}, {\"q10_mult\":0.5}]'"

# ---- C. limits, depth, penalties
run C1   "$G $EXP $GS --list '[{}, {\"book_max_depth\":3}, {\"book_max_depth\":4}, {\"book_max_depth\":5}]'"
run C2   "$G $PORT --round r7 --sessions 16 --intervals 100 --seed 7100 --workers $W --list '[{}, {\"end_intervals\":3}, {\"end_intervals\":10}, {\"end_frac\":0.7}, {\"end_frac\":1.0}]'"
run C3   "$ARENA --crowd mixed6 --order last --cands '{\"base\": [\"$PORT\", {}], \"cap90\": [\"$PORT\", {\"cap_frac\":0.9}], \"hf95\": [\"$PORT\", {\"hedge_frac\":0.95}]}'"

# ---- D. hidden-setting robustness (bot unchanged)
run D_base     "$RUN"
run D_cap05    "$RUN --opts '{\"cap_mult\":0.5}'"
run D_cap2     "$RUN --opts '{\"cap_mult\":2.0}'"
run D_hl08     "$RUN --opts '{\"hl_sigma\":0.8}'"
run D_damp05   "$RUN --opts '{\"damping\":0.05}'"
run D_lim1_10  "$RUN --opts '{\"limit_bps\":[1,10]}'"
run D_lim5_40  "$RUN --opts '{\"limit_bps\":[5,40]}'"
run D_ev30     "$RUN --opts '{\"n_events\":30,\"event_mean\":[1.0,3.0]}'"
run D_evuninf  "$RUN --opts '{\"event_informed\":false}'"
run D_vol15    "$RUN --opts '{\"vol_mult\":1.5}'"
run D_vol07    "$RUN --opts '{\"vol_mult\":0.7}'"
run D_rfqmax   "$RUN --opts '{\"rfq_mode\":\"max\",\"time_calls\":true}'"
run D_lat03    "$RUN --opts '{\"latency\":0.3,\"stale\":0.2}'"
run D_lat06    "$RUN --opts '{\"latency\":0.6,\"stale\":0.3}'"
run D1         "$G $PORT $GS --opts '{\"n_events\":30,\"event_mean\":[1.0,3.0]}' --list '[{}, {\"event_scale\":0.5}, {\"event_scale\":0.0}, {\"event_pad\":1}, {\"event_mode\":\"informed\"}]'"

# ---- E. fade and crowds
FADE="'{\"base\": [\"$PORT\", {}], \"m10\": [\"$PORT\", {\"fade_margin_bps\":10.0}], \"k1\": [\"$PORT\", {\"fade_k\":1.0}], \"k025\": [\"$PORT\", {\"fade_k\":0.25}], \"nofade\": [\"$PORT\", {\"fade\":false}]}'"
run E1_racers  "$ARENA --crowd racers6 --order last --cands $FADE"
run E1_hedgers "$ARENA --crowd hedgers6 --order last --cands $FADE"
run E1_random  "$ARENA --crowd racers6 --order random --cands $FADE"
run E2   "python -m round6.sim.run $PORT $PORT $PORT $PORT $PORT $PORT --round r7 --shared --sessions 6 --intervals 150 --seed 7600 --workers 6"
echo "[$(date +%H:%M:%S)] done"
