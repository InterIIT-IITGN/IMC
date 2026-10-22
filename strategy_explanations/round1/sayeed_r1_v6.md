# sayeed_r1_v6 (Round 1 pick)

| | |
| --- | --- |
| File | `strategies/round1/sayeed_r1_v6.py` |
| Based on | `sayeed_r1_v5.py` |
| Change | Price discovery holds a higher win rate: `probe_hi` 0.85 → 0.92, `probe_lo` 0.6 → 0.75 |

## Why

Against weak dealers at 36 RFQs per interval, v5 raised its markup until it won only 60–85% of a side's orders, and so gave away about 20% of the volume. Volume is half the score. v6 only raises the markup while it wins more than 92%, and lowers it below 75%. That keeps about 86% of the orders at a slightly lower markup. In a crowded field our win rate is far below 75%, so nothing changes there.

## Leaderboard (32 bots, official scoring; demo, holdout and fresh test data pooled)

| View | v5 | v6 |
|---|---|---|
| All bots together, 3 RFQs | — | 2nd (191) |
| All bots together, 36 RFQs | — | **1st (200)** |
| All together, overall | 3rd (127) | **1st (176)**, 70% chance of 1st at 36 RFQs |
| vs demo dealers, 3 RFQs | — | **1st (153)** |
| vs demo dealers, 36 RFQs | 17th (67) | 14th (96) |

The cells marked "—" were not recorded for v5 in this run.

**Remaining weak spot: weak dealers at 36 RFQs.**
- On fresh test data v6 makes +76.7 PnL, against raj_v4's +80.1 and kalp_v4's +77.7, with the same volume as kalp. That's within noise: their sessions swing ±45, ours ±30.
- On the demo file they gain about +9.5 from inventory carried between intervals, which flips to −5 on the test data, so it's luck.
- Turning pre-hedging off would match their fees (9.9 vs 13.4) but costs PnL (76 → 65), so it stays on.

Pre-flight (`demo/run_demo.py`): +11.27, rank 1 of 3, 0 rejections, 0 late messages.
