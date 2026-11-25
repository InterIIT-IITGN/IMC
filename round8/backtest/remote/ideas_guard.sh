#!/usr/bin/env bash
# E15 guard: every 30 min read the latest real-time sessions' exchange tick lateness p50; if the median of the last 5 is
# above 20 ms (E12 16.7, smoke 10-12) the fast-sim container is throttled to 4 CPUs (docker update), back to 8 below 14 ms.
cd "$(dirname "$0")/../../.."
L=round8/results/ideas/guard.log
while docker ps --format '{{.Names}}' | grep -qE '^(e15_fast|bt_bt_e15)'; do
  sleep 1800
  v=$(python3 - <<'PY'
import glob, json, os
fs = sorted(glob.glob("round8/results/ideas/bt_e15*/s*/summary.json"), key=os.path.getmtime)[-5:]
x = sorted(json.load(open(f))["tick_lateness"]["p50_ms"] for f in fs)
print(x[len(x) // 2] if x else -1)
PY
)
  c=$(docker inspect --format '{{.HostConfig.NanoCpus}}' e15_fast 2>/dev/null)
  echo "[$(date '+%F %T')] tick p50 median(last 5) $v ms, fast cpus $((c / 1000000000))" >> $L
  if python3 -c "import sys; sys.exit(0 if float('$v') > 20 else 1)"; then docker update --cpus 4 e15_fast >/dev/null 2>&1; fi
  if python3 -c "import sys; sys.exit(0 if 0 <= float('$v') < 14 else 1)"; then docker update --cpus 8 e15_fast >/dev/null 2>&1; fi
done
