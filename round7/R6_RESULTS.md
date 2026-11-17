# R6 official results: what the leaders did, and what it means for R7 (2026-11-17)

Sources: `r6/scoring.csv`, `r6/total_pnl.csv`, `r6/timeouts.csv`, `r6/cumulative_scores.csv` (aggregates over 100 sessions).
The per-session logs (`r6/sessions.zip`, 21.5 GB) are **not** imported, so everything below is from aggregates plus our sim.
Tables: `python round7/analysis/r6_points_whatif.py`.

## The table (per session; exchange notional = fees / 2 bps)

| team | PnL | sd | fees | penalties | exchange notional | fills | share of RFQs | customer notional | notional per fill | points |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8511 | 144k | 39k | 69k | 475 | 345M | 191 | 0.3 % | 1.5M | 7,673 | 3,181 |
| 7882 | 115k | 39k | 29k | 228 | 146M | 5,889 | 10.0 % | 17.6M | 2,993 | 4,473 |
| **3089** | **106k** | 39k | 31k | 6 | 154M | 1,757 | 3.0 % | 5.0M | 2,824 | 3,381 |
| 2792 | 92k | 37k | 28k | 1 | 142M | 6,250 | 10.6 % | 17.7M | 2,833 | 4,390 |
| 3962 | 39k | 39k | 61k | 0 | 306M | 242 | 0.4 % | 1.7M | 7,147 | 2,505 |

- `exchange_trades` in the file counts orders, not units; fees are the volume measure.
- 98 % of all RFQs were filled by someone. Six teams took ~10 % each; four of those six lost money on the round.

## What the top two did

**7882 (1st on points) and 2792 (2nd): our strategy plus 3.4-3.6x our customer flow.** Their exchange notional and fees equal
ours (142-154M, 28-31k), their PnL brackets ours (115k, 92k). The whole points gap is flow: they scored 2,186 and 2,500 of
the 2,500 flow points, we scored 1,297. So customer flow can be taken at ~10 % share without giving up PnL in this field.

**8511 (1st on PnL): a pure exchange trader, 2.2x our exchange notional, no customers.** +38k PnL over us for +38k fees, i.e.
~+76k gross from the extra 190M traded. Same session sd as ours, never below 50k. It scored only 3,181 because it has no flow.

**Penalties are a symptom, not a source.** 8511 paid 475 per session (0.3 % of its PnL), 7882 228; we paid 6. At ~1 per unit
this is a few hundred unit-breaches over 400 intervals x 300 products: they size to the limit without our worst-case margin
(`cap_frac 0.97`, every open quote assumed filled). Nobody near the top is buying PnL with penalties.

**What the aggregates cannot tell:** at what prices the flow cleared, which customers 7882/2792 filled, and where 8511's
extra exchange trades go (more size per signal, later rows, or fading impact). That needs the session logs.

## Where our points went

Actual: PnL 2,084 (3rd) + volume 532 (9th of 12 eligible) + orders 766 (6th) = 3,381. What-ifs with the other 22 teams fixed:

| change | points | diff |
| --- | ---: | ---: |
| PnL +9 % (pass 7882) | 3,585 | +203 |
| PnL +36 % (pass 8511) | 3,797 | +416 |
| flow x2.1 at PnL −20 % (the sim's lf35_b20 below) | 3,781 | +399 |
| flow x2.1 at no PnL cost | 3,974 | +593 |
| flow x3.6 (match 7882/2792) at PnL −20 % | 4,390 | +1,009 |
| flow x3.6 and PnL +9 % | 4,787 | +1,406 |

**Flow is worth 2-3x more than the PnL gap.** Volume ranks 4-9 sit within +66 % of our notional (~80-100 points per rank).
Caveat for R7: 11 teams were ineligible in R6 (several with 9-11 % flow share). Any that turn positive enter the flow rankings.

## Sim calibration against live (E43)

Our R6 submission in the R6 sim, mixed crowd of 6, per 400 intervals, vs live:

| | PnL | fills | fees |
| --- | ---: | ---: | ---: |
| live | 106k | 1,757 | 31k |
| sim, `informed` field | 138k | 7,400 | 36k |
| sim, `war` field | 156k | 5,200 | 37k |
| sim, `war` x4 (rivals 4x deeper through fair) | 137k | 2,600 | 37k |

The exchange side is roughly right. **The live flow market was far tighter than anything we tuned against**: even `war` x4
gives us 1.5x our live fills. The share controller (target 15 %) ended at 3 %: its boost cap and loss budget bound.

## Ideas tested (sim, R7, paired seeds)

**E44. Incremental book (rejected).** Hypothesis for 8511's edge: our book holds a fixed stock k(m − fee)/γ per signal and
never adds once there (targets are ~9 units against a limit of 97; mean |position| is 30 % of the limit). `book_mode="incr"`
in `kalp_r7_x.py` keeps adding while the remaining move beats fee + outstanding impact. Solo, 11 x 200:

| config | PnL | diff (se) | inventory | fees |
| --- | ---: | ---: | ---: | ---: |
| port | 116.8k | | 179.7k | 11.7k |
| incr | 112.9k | −3.9k (2.7k) | 180.0k | 14.9k |
| incr, γ 1.0 | 112.5k | −4.3k (2.5k) | 179.8k | 14.6k |
| incr, γ 2.5 | 105.6k | −11.2k (2.4k) | 164.7k | 14.0k |

No extra inventory PnL, more fees. Our impact has not decayed enough by the next interval for a second helping to pay.

**E45. Buying flow in a live-like field** (`war` x4, mixed crowd of 6, 10 x 150, seeds 8300):

| config | PnL | diff (se) | fills | notional | flow edge |
| --- | ---: | ---: | ---: | ---: | ---: |
| port (loss_frac 0.08, boost_max 5) | 45.9k | | 887 | 1.88M | −5.7k |
| loss_frac 0.20, boost_max 10 | 38.9k | −7.1k (2.5k) | 1,345 | 3.03M | −9.7k |
| **loss_frac 0.35, boost_max 20** | 36.6k | −9.4k (1.8k) | **1,866** | **4.12M** | −13.3k |
| same + share_target 0.30 | 33.9k | −12.1k (2.0k) | 1,322 | 3.85M | −14.1k |
| order 0 / vol 30 bps, loss_frac 0.35 | 36.5k | −9.4k (2.4k) | 1,195 | 4.17M | −15.1k |
| order 30 / vol 0, loss_frac 0.35 | 36.2k | −9.8k (1.9k) | 1,414 | 3.74M | −13.3k |

Loosening the budget and boost cap doubles fills and notional for ~20 % of PnL; that is the "+399" row above. It is bought
flow, not the free flow 7882/2792 had, and −20 % PnL would have cost one PnL rank in R6.

## R7 plan

1. **Get one R6 session's logs before changing the bot.** The zip can be read over HTTP ranges (`round7/analysis/remote_zip.py`),
   so one session (~200 MB) is enough; Drive's download quota on the file was exhausted on 2026-11-17. From it: the clearing
   price vs fair per customer type and size, what 7882/2792 win and at what markout, 8511's trade timing and sizes.
2. **Flow first.** Candidate if the logs give nothing better: loss_frac 0.35 / boost_max 20 (E45). Decide with the logs
   whether 7882's flow is priced differently (e.g. by position, customer type or size) rather than simply bought.
3. **100 sessions, cliff unchanged.** Our R6 worst session was +8k and all 100 were positive; se of the mean is ~4k on 106k.
   A −20 % PnL trade does not threaten eligibility.
4. **Penalties:** no change. They are not where the leaders' PnL comes from.
5. Final (`3089_round7.py`) unchanged until 1-2 are settled.

**Update (E46, 2026-11-17):** at the live length (400 intervals) the `war` x4 mixed6 field reproduces our R6 live PnL and fills, and
F1 (loss_frac 0.35, boost_max 20) costs 16 % of PnL for x2 fills / x2.3 notional (+399 on the R6 table); F2 (0.6 / 40) costs 28 % for
x2.9 / x3.1 (+496). Short (100-interval) sessions understate the cost of flow ~2.5x. Kit data at every window: `round7/EDA.md`.
