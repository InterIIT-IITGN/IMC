# Round 8 experiments log

Every idea tried, good or bad, with its numbers (same fields and seeds when comparing).

## E1 (2026-11-23): baseline arena, six R8 ports

`round8/analysis/arena8.py --mode synth --sessions 100` with `round8/fields/arena_v1.json`: 6 candidates and the mixed6 crowd
(`kalp_r8_core`) in one session, `war` x4 quote field, random order, 400 intervals, train-half fit and roster.
Results: `round8/results/arena_v1/synth.json`.

| bot | mean PnL | vs bhavay_r8 (t) | fills | notional | impact |
|---|---:|---:|---:|---:|---:|
| bhavay_r8 (R7 submitted) | 236.5k | | 4,202 | 17.2M | 405k |
| akshit_r8 | 223.4k | -13.2k (-3.6) | 3,845 | 16.3M | 373k |
| harsh_r8 | 207.9k | -28.6k (-7.8) | 4,636 | 18.7M | 198k |
| sayeed_r8 | 169.8k | -66.8k (-15.6) | 3,363 | 13.2M | 569k |
| kalp_r8_r6set | 54.9k | -181.6k (-29.6) | 722 | 3.4M | 544k |
| kalp_r8_r7set | 42.0k | -194.5k (-33.6) | 1,220 | 5.5M | 540k |

The R7 ranking holds in R8. The Kalp lineage pays as much impact as Bhavay for a quarter of the gain (crowd failure, as in
R7). PnL levels are ~7x R7's arena (more informed customers, horizon 6, more RFQs). Harsh pays half the impact of Bhavay for
88 % of its PnL and more flow.
