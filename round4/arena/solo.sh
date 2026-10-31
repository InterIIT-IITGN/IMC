#!/bin/bash
# Evaluate each bot spec alone (no flow splitting) and print the leaderboard line. usage: solo.sh [arena args] -- spec...
args=(); while [ "$1" != "--" ]; do args+=("$1"); shift; done; shift
for s in "$@"; do
  r=$(python3 round4/arena/arena.py "$s" "${args[@]}" 2>&1 | grep -A2 "^\[leaderboard" | tail -1)
  echo "$r  <= $s"
done
