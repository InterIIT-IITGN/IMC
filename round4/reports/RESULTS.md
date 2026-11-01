# Frozen Round 4 evaluation

Candidate SHA256: `e60284d9a1a8a095a0f929761e8f31b61f9ae86931926d408bd93d61c75e9a74`.

All sessions have 100 intervals and 50 RFQs per interval. The fit cell has 100 sessions; each stress cell has 10.
These are training-fitted synthetic models and four declared research variants, not the actual 22 rival bots.
No holdout price/RFQ values, statistics or performance results were used. The whole-file failed-preflight access is documented in DATA_POLICY.md.

| Scenario | Candidate mean PnL | SD | Losing sessions | Filled RFQs | PDF points | Linear points | Place PDF / linear |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| fit | 3867.66 | 1064.07 | 0% | 121523 | 1250.00 | 1500.00 | 2 / 2 of 4 |
| no_signal | 4100.41 | 913.74 | 0% | 11831 | 1250.00 | 1500.00 | 2 / 2 of 4 |
| volatile | 8841.54 | 1432.07 | 0% | 11144 | 1250.00 | 1500.00 | 2 / 2 of 4 |
| basis_walk | -2161.93 | 1145.83 | 100% | 8235 | 0.00 | 0.00 | Ineligible (negative mean PnL) |

## Fitted-model round: all candidates

| Candidate | Mean PnL | RFQs filled | Customer notional | PDF points | Linear points |
| --- | ---: | ---: | ---: | ---: | ---: |
| raj_frozen | 3867.66 | 121523 | 807018399.16 | 1250.00 | 1500.00 |
| balanced_challenger | 3487.03 | 129499 | 924598358.14 | 1343.75 | 1625.00 |
| flow_free_challenger | 3001.08 | 127574 | 1065249339.74 | 1031.25 | 1375.00 |
| aggressive_challenger | 2775.14 | 96104 | 618838425.86 | 125.00 | 500.00 |

## Health and uncertainty

Across 130 frozen candidate sessions: 0 stops, 0 rejected items, 0.00 penalties. Maximum measured callback 186.51 ms, against the 1000 ms limit.

The JSON reports retain every session, source hashes, settings and paired bootstrap intervals. Bootstrap rankings are conditional on these models and opponents. Ten-session stress estimates are noisy. The basis-walk stress intentionally removes the local reversion used by the strategy. None of these results establishes rank against the real 23-team field.

The candidate was frozen before these evaluations and was not retuned afterward. The balanced profile remains a separately declared challenger; consult its results instead of assuming the default is best in every scenario.

## Actual organiser-runner integration

One full 100-interval session on a fitted synthetic path (seed 650000) completed through the actual WebSocket runner and local rand-compatible adapter. PnL 4755.58, 3854 customer fills, fees 2596.50, penalties 0.00, 0 rejected items and 0 late messages. Preflight passed; 0 slow-call warnings. The two bundled opponents are basic demo dealers; this is a contract/integration check, not evidence against 22 strong rivals.
