#!/usr/bin/env bash
# Round 9 overnight test of kalp_own_r9 (written from scratch) and its variants. WORKSTATION ONLY, from the repo root:
#   mkdir -p out && setsid nohup bash round9/backtest/run_own.sh > out/own.log 2>&1 < /dev/null &
# checks -> smoke -> field A and field B in turns of HALF sessions (the same command resumes) -> reports after every turn.
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p out
SESSIONS=${SESSIONS:-24}; HALF=${HALF:-12}; PAR=${PAR:-4}
IMG=${IMG:-imc-r8-sim}
py() { docker run --rm -v "$PWD:/work" -w /work -e HOME=/tmp -e PYTHONUTF8=1 "$IMG" python "$@"; }
echo "== load: $(uptime)"
docker ps --format '{{.Names}}'
py round9/strategies/make_own.py
py round9/strategies/make_kalp.py                 # only for the rival bots of the field
py round9/analysis/check_own.py --intervals 30
py -m pytest -q -p no:cacheprovider round8/backtest/test_backtest.py round8/backtest/test_fast_prices.py
docker run --rm -v "$PWD:/work:ro" -w /work -e HOME=/tmp imc-r8-backtest python r9/r9_demo.py --bot round9/strategies/kalp_own_r9.py --check-only | grep -v 'quote()'
K=round9/strategies/kalp_own_r9.py
py round9/fields/make_live_field.py round9/fields/bt9_ownA.json "raj_v3=round9/strategies/raj_r9_v3.py" "own_base=$K" \
  "own_sel=$K:{\"q_alpha\":1.8,\"relief_bps\":4}" \
  "own_flow=$K:{\"share\":0.45,\"v_order\":6,\"v_flow\":24,\"lam_max\":3}" \
  "own_pnl=$K:{\"share\":0.15,\"v_order\":2.5,\"v_flow\":8}"
py round9/fields/make_live_field.py round9/fields/bt9_ownB.json "raj_v3=round9/strategies/raj_r9_v3.py" "own_base=$K" \
  "own_open=$K:{\"flow_on\":false,\"open_eta\":0.5}" \
  "own_calm=$K:{\"slice_every\":1.0,\"slice_margin\":9,\"open_margin\":8}" \
  "own_full=$K:{\"inv_bps\":5,\"open_margin\":2,\"open_eta\":0.5,\"slice_eta\":0.4}" \
  "own_fade=$K:{\"x_fade\":1.0}"
for f in A B; do
  rm -rf "out/own_smoke$f"
  python3 round8/backtest/backtest.py run --round r9 --field "round9/fields/bt9_own$f.json" --sessions 1 --intervals 12 --out "out/own_smoke$f" --us own_base
  if grep -il 'traceback\|BOT STOPPED' "out/own_smoke$f"/s*/logs/own_*; then echo "own bot failed in the smoke session"; exit 1; fi
  py round9/analysis/edge_report.py "out/own_smoke$f" > "out/own_smoke$f.txt"
done
seedA=910000; seedB=915000
for n in $(seq "$HALF" "$HALF" "$SESSIONS"); do
  for f in A B; do
    sv="seed$f"
    python3 round8/backtest/backtest.py run --round r9 --field "round9/fields/bt9_own$f.json" --sessions "$n" --parallel "$PAR" \
      --seed0 "${!sv}" --out "round9/results/bt9_own$f" --boot 2000 --us own_base > "round9/results/own${f}_report.txt"
    python3 -m round8.harsh.live_points --dir "round9/results/bt9_own$f" --base raj_v3 > "round9/results/own${f}_live_points.txt"
    py round9/analysis/edge_report.py "round9/results/bt9_own$f" > "round9/results/own${f}_edges.txt"
    echo "== field $f: $n sessions done $(date)"
  done
done
echo DONE
