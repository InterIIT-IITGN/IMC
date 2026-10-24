# <strategy file name>

| | |
| --- | --- |
| File | `strategies/round1/<file>.py` |
| Based on | `<previous file>` (or "new") |
| Status | draft / current best / superseded by `<file>` |
| Owner | <name> |
| Created | YYYY-MM-DD, commit `<hash>` |
| Round | e.g. Round 1 (demo data; products A, B) |

## In one paragraph

What this strategy does and where its edge comes from, in plain words.

## How it works

Describe `quote()`, `hedge()` and any callbacks. Include the formulas that matter and what each
parameter controls.

## Parameters

| Parameter | Default | Meaning | Notes (what happens if you change it) |
| --- | --- | --- | --- |

## Changes from the previous version

| # | Change | Why | Evidence |
| --- | --- | --- | --- |

## Results

State the test setup once: data file(s), opponents, RFQs per interval, seconds per interval, intervals,
number of sessions, seeds, start rows. Then the table, with a spread (standard error) for every mean.

## Known weaknesses and risks

What could make this lose money or behave badly, and in which conditions.

## Before submitting

- [ ] Round's `settlement_rules.csv` pasted into the rules constant (if the strategy has one)
- [ ] Round's limits and fees checked against what was tested
- [ ] Pre-flight passes (`python demo/run_demo.py --bot <file> --check-only`)
- [ ] File renamed `<team>_<round>.py` for submission

## Revision notes

- YYYY-MM-DD: what changed in place, and why.
