#!/bin/bash
# Final test on data never used for tuning (tuning: gen r7train, seeds 61000-61015).
cd "$(dirname "$0")/../.."
PY=/home/m4nny/Code/inter-iit/repo/.venv/bin/python
V='{"harsh": ["round7/harsh/harsh_r7_v1.py", {}], "claude": ["round7/claude/claude_r7.py", {}]}'
$PY -m round7.claude.bench --name f1_r6like --variants "$V" --field r6like --gen r7 --sessions 20 --intervals 400 --seed 95000 > round7/claude/results/f1.log 2>&1
$PY -m round7.claude.bench --name f2_holdout --variants "$V" --field r6like --gen holdout --sessions 8 --intervals 139 --seed 96000 > round7/claude/results/f2.log 2>&1
$PY -m round7.claude.bench --name f3_crowded --variants "$V" --field crowded --gen r7 --sessions 10 --intervals 400 --seed 97000 > round7/claude/results/f3.log 2>&1
$PY -m round7.claude.bench --name f4_weak --variants "$V" --field r6like --gen r7 --sessions 10 --intervals 400 --seed 98000 --opts '{"acc_mult": 0.5}' > round7/claude/results/f4.log 2>&1
echo done > round7/claude/results/final_done.txt
