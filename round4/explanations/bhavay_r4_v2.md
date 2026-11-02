# bhavay_r4_v2 (Round 4)

File: `round4/strategies/bhavay_r4_v2.py`. **Scoring below is the quadratic rule (r = 0 for 1st, positive-PnL gate, N = 23, max 2000)**; linear points are in the JSON/logs only.

**Honest summary: this is Harsh's engine with two small changes, not a new strategy. It is moderately better in the regimes where Harsh's bot is weakest and ties it elsewhere.**

## What changed relative to `harsh_r4_v1`
1. `spend_fraction` 0.4 -> 0.3 (cap on customer-flow spending as a share of economic PnL).
2. Online estimate of the gap persistence (`adapt_phi`, from `bhavay_r4_bot`): neutral on the training dynamics, mixed elsewhere (see `bhavay_r4_bot.md`).

## Why the spend change (the finding)
PnL is worth 1000 and volume/orders 500 each. When many rivals earn almost the same arb PnL (slow gap reversion, phi 0.985), a rival-free-spending bot loses PnL rank fast:
quadratic points by spend fraction (Harsh engine, 16 paired sessions per cell, seed 73000 = the seed used to choose): default 1917/2000/2000/2000 at spend 0.1/0.2/0.3/0.4; slow gaps 1592/1640/1640/**1319**;
small gaps 1673/1708/1791/1834; heavy 1832/1834/1834/1834; fast and random-walk gaps 2000 throughout. Cliff between 0.3 and 0.4 in the slow regime (PnL rank 5 -> 11).

## Confirmation on fresh seeds (76000+, 20 paired sessions, nothing was chosen on them)
| regime | harsh as shipped | bhavay_r4_v2 | PnL (harsh -> v2) |
| --- | ---: | ---: | --- |
| training dynamics | 2000 | 2000 | 129.9k -> 130.4k |
| slow gaps (phi 0.985) | 1371 | **1612** | 52.8k -> 56.3k |
| small gaps (1/4 size, 1.5x vol) | 1834 | 1749 | 21.9k -> 22.9k |
| heavy (2x vol, half gaps) | 1915 | 1915 | 55.5k -> 57.0k |
| fast gaps (phi 0.8) | 2000 | 2000 | 230.0k -> 232.2k |
| random-walk gaps | 1957 | 2000 | 5.4k -> 7.0k |
| **mean / worst** | **1846 / 1371** | **1879 / 1612** | |

Other checks (all on the quadratic rule): cash-subsidy clone field (8 sessions): spend 0.4 -> 1325, 0.3 -> 1345, 0.2 -> 1229. Sessions of 10 and 30 intervals: 2000 for every variant. Kalp arena (12 cells incl. reserved holdout used only to run
frozen bots): 2000 in all cells. 11 contract tests and the organisers' pre-flight pass. In the same sessions Raj's and Kalp's final bots (as rivals) average 1061 and 701 quadratic points over the six regimes.

## What I tried that did not help
- Lower risk aversion (1e-4 -> 3e-6): +2-4% PnL but no better quadratic points, worse in small gaps (1791 -> 1629).
- Looking for another alpha in the data (training rows only): the gaps are independent AR(1) per product (phi 0.931, parent/child changes uncorrelated at -0.002) and carry no information about the legs' later moves
  (correlation 0.0004-0.0016). Rand-product gaps are smaller than the rest (sd 0.30 vs 0.43), so the exchange does not reveal the rand draw.
- Capacity: formula-product positions already average 95% of the interval limits, so a bigger book is not available.

## Limits of this evidence
- 16-20 sessions per cell; the quadratic score moves in rank steps (about 80 points near the top), so a one-rank change decides most differences. Small-gaps is slightly worse (-85), the others equal or better.
- All rival fields are assumptions (Harsh's barrier-basis rivals, Raj/Kalp bots, cash clones). If live rivals earn much less arb PnL than these, the spend change costs nothing and also gains nothing.
- This machine froze for about 6.8 s once during a run, stopping six sessions of one cell (every stopped call lasted 6.77-6.78 s); that cell was rerun. It is not a bot problem, but a real runner that stalls would also stop a bot.
- Everything is simulated. The data policy (`round4/DATA_POLICY.md`) was respected: nothing was tuned on dev or holdout rows.
