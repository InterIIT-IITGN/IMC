# Frozen strategy: 100-session validation

Each row is one 100-session round. All fields have 24 teams except the explicitly labeled 23-team check.
Market seeds are 65001-65100, with opponent population seeds recorded in the JSON plan.
The additional 24th team is the unchanged incumbent v7. Each candidate plays the same exogenous paths and RFQs.

| Field | Harsh points | v7 points | Harsh PnL/session | v7 PnL/session | Harsh RFQs/session | v7 RFQs/session |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| arbheavy | 183.7 | 146.7 | 72.2 +/- 8.3 | 63.4 +/- 17.7 | 259.8 | 95.1 |
| competitive | 175.9 | 148.1 | 49.7 +/- 4.7 | 31.5 +/- 5.2 | 47.1 | 7.4 |
| competitive_23_teams | 174.9 | 152.7 | 51.1 +/- 4.8 | 24.8 +/- 6.1 | 47.9 | 10.9 |
| heavy_toxic | 183.7 | 153.5 | 42.5 +/- 4.5 | 28.3 +/- 6.2 | 47.5 | 7.5 |
| hogwar | 168.4 | 153.5 | 55.8 +/- 2.0 | 31.7 +/- 4.0 | 0.9 | 0.7 |
| r1like | 168.1 | 168.1 | 40.1 +/- 4.6 | 53.8 +/- 15.2 | 22.7 | 12.3 |
| replay_competitive | 183.7 | 157.4 | 57.5 +/- 5.3 | 12.0 +/- 4.5 | 60.3 | 6.9 |
| replay_tightmm | 183.7 | 113.9 | 41.1 +/- 4.9 | 19.7 +/- 4.6 | 137.1 | 4.2 |
| subsidized_war | 154.5 | 100.1 | 62.9 +/- 3.3 | 36.6 +/- 10.5 | 23.4 | 55.0 |
| tightmm | 176.0 | 131.3 | 50.3 +/- 5.3 | 28.9 +/- 4.6 | 124.6 | 5.2 |
| vol2_gap05 | 148.1 | 160.6 | 5.3 +/- 12.1 | 20.2 +/- 14.6 | 81.6 | 8.5 |

PnL uncertainty is one standard error across 100 sessions. Replay windows overlap in prices.
The candidate outscored v7 in 9/11 fields and remained eligible in 11/11. Candidate stops: 0; rejections: 0; penalties: 0.00.

The JSON includes paired PnL confidence intervals and a 600-resample, paired bootstrap of the 100-session points score. This measures sampling uncertainty within the local simulator; it does not measure uncertainty about the actual competitors or live customer model.

## Component ablations (same competitive field and 100 seeds)

| Variant | Points | PnL/session | RFQs/session |
| --- | ---: | ---: | ---: |
| Full strategy | 175.9 | 49.7 | 47.1 |
| arb_only | 91.8 | 56.7 | 0.0 |
| no_arb | 0.0 | -14.9 | 80.8 |

## v6 cross-check (same fields and seeds)

| Field | Harsh points | v6 points | Harsh PnL/session | v6 PnL/session |
| --- | ---: | ---: | ---: | ---: |
| competitive | 175.9 | 161.5 | 49.7 | 26.7 |
| heavy_toxic | 183.7 | 183.7 | 42.5 | 273.2 |

Strategy SHA256 (LF-normalized source): `503b0bcd2bc0fcebe168c0b51384b447f7b1a557e49550ecdb0651d40c69a859`.
