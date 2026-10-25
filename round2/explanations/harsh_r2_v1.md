# harsh_r2_v1: research and validation

The requested strategy is `round2/strategies/harsh_r2_v1.py` on branch `r2_harsh`.
It is a self-contained Python 3.11 `Dealer` with no runtime file access and no
imports from other strategies. Existing strategies and the current submission
are preserved.

## Objective and specifications

The original challenge's scoring section assigns weight 100 to average net PnL,
50 to customer notional, and 50 to customer RFQs filled. Nonpositive average PnL
disqualifies a team from all three rankings. We optimize this combination, rather
than interpreting the Round 1 screenshot's PnL order as the complete objective.

Every research session uses 20 intervals, 50 RFQs per interval, and sizes 2, 4,
and 10 sampled with equal probability. Final validation uses 100-session rounds.
The main fields contain 24 teams: our candidate, the existing 22-rival population,
and the current v7 strategy as an additional opponent. This covers the request's
23 opposing bots. A 23-team check is also supported by the research harness.

Rules are taken from `round2/kit/r2_exchange.py`, the settlement CSV, and
`PARTICIPANTS.md`. The strategy reads live product limits, fees, lot sizes, and
ticks. During-session limits are A/B 100, C/D 50, E 40; settlement limits are half
as large. Exchange trading and hedging are permitted by the organizer. Earlier
team notes preferring no hedging are strategy choices, not competition rules.

## Data findings

The supplied file contains 1,201 half-second observations. A and B are the two
independent risk factors; C settles at 2A, D at 2B, and E at 2A+2B. The strategy
does not forecast roots from the sample's realized drift.

Fitting the three residuals on the first 800 rows gives:

| Residual | AR(1) coefficient | Half-life, seconds | Innovation SD |
| --- | ---: | ---: | ---: |
| C - 2A | 0.9532 | 7.23 | 0.03636 |
| D - 2B | 0.9462 | 6.27 | 0.03564 |
| E - C - D | 0.9285 | 4.67 | 0.03591 |

A/B log-return SDs over those fitting rows are 0.003148/0.003867 per update.
Their full-file return correlation is -0.025; the three residual correlations
have absolute values below 0.10. This supports two-factor hedging and three
residual opportunities, rather than directional extrapolation.

Replay confirmation reserves rows 800 onward for price windows. Repeated replay
sessions change customer randomness and overlap in prices: they are **not** 100
independent price paths. The inherited simulator was originally calibrated to
the supplied file; synthetic results therefore need volatility, gap, customer,
and opponent stress checks. There is no claim of a completely independent
market dataset or knowledge of the actual opposing submissions.

## Strategy

### Joint neutral exchange book

For positions `c=C`, `d=D`, and `e=E`, exact factor neutrality requires
`A=-2(c+e)` and `B=-2(d+e)`. The optimizer jointly chooses these positions inside
each product's limits, maximizing settlement value relative to current prices
minus a multiple of transaction costs. The multiplier creates a no-trade band.
At settlement the relevant residuals are all exactly zero.

This differs from independently sizing C, D, and E arbitrages: E shares capacity
with the other securities, and the cheapest way to absorb a customer fill can
change with the whole book. Root hedges and residual trades are solved together.
Targets depend on actual acknowledged positions, so rejected orders cannot
corrupt a separately maintained virtual arb position.

For each possible breakpoint in E, the C and D subproblems are independent and
concave with linear segments. Their integer optima occur at a capacity bound or
a transaction-cost kink. Testing compares the solver with exhaustive enumeration
on random small asymmetric books. The final window uses settlement limits and
the true transaction cost rather than the wider holding band.

### Customer pricing and capacity

Quotes use settlement-formula fair values. A censored clearing-price model learns
per product and RFQ size from public outcomes; our own wins reveal a bound on the
best rival, rather than an exact rival quote. The model compares exchange and
formula reference frames. Expired orders are not mislabeled as exact rival data.

The quote objective combines expected edge with a per-order shadow value and an
optional notional shadow value. Candidate prices are evaluated on the actual
quote tick. An exact 0/1 knapsack allocates indivisible RFQs within each product's
side budget. Budgets use the most restrictive room across the actual position,
the next exchange target, and the most recently issued target, which may still
be in flight. The runner calls quote before hedge; ignoring this order can
leave a quote unsafe after an arbitrage flip. An explicit regression test
reproduces this failure and verifies the repair. This also avoids a large order displacing several more valuable small
orders simply because its total expected value sorts first.

Inventory is neutralized after fills. This pays fees but sharply reduces the
root exposure that can jeopardize a 100-session average and PnL rank. The move
between matching and the first opportunity to hedge remains unavoidable.

## Research protocol and reproducibility

`round2/analysis/harsh_r2_research.py` runs paired sessions, changing only the
candidate while keeping prices, customer RFQs, and opponents fixed. It computes
the actual three-ranking score and records PnL dispersion, orders, notional,
penalties, rejections, stops, and maximum callback time. It supports random rival
population seeds, replay, toxic customers, and volatility/gap stresses.

`round2/analysis/harsh_r2_adversary.py` supplies harder rivals that combine the
same competent neutral arbitrage with fixed, sometimes negative-edge customer
quotes. Their customer aggression need not make them ineligible. These are
research opponents, not deployable single-file submissions.

Initial tuning: 360 sessions, 15 settings across competitive/tight fields,
seeds 11001 onward. Follow-up: 600 sessions, 10 settings including v6/v7, seeds
22001 onward. The subsidized-war screen adds 80 sessions, seeds 25001 onward.
An independent 450-path arbitrage-only sweep uses seeds 21001 onward.

Key rejected choices: no-trade multiplier 0.5 lost money to fees in the pure arb
test (-8.3/session); 2.5 earned 56.3 +/- 2.7 standard error on 50 paths. Blanket
negative-edge quoting bought many fills but failed eligibility in early tight
screens. Spending the entire arbitrage cushion to chase volume is not robust.

Final frozen defaults, benchmark tables, and reproduction commands are recorded
below. Local detailed run artifacts are under `out/harsh_r2/`;
compact plans and summaries are retained with this report.

The final harness can omit intermediate **private** quote replacements for an
explicitly audited list of bots. It preserves each interval's first and last
quote, all price observations needed by v7, every exchange trade, all matches,
and every result callback. Randomized rivals draw once per RFQ in the first
call, so their random states are preserved. It leaves v6's path-dependent
toxicity logic on the full schedule. Twenty paired checks across five fields
and two seeds per candidate verified exact equality of **all 24 teams'** PnL,
fills, positions, fees, penalties, rejections, and stops with the original
schedule. Timing measurements are excluded from that equality check. Set
`fast_quotes` to false in the saved plan for the original callback schedule;
the real strategy and live runner always use the full schedule.

## Frozen defaults and operational checks

The selected defaults are arbitrage fraction 1.0, transaction-cost multiplier
3.0, minimum formula edge 0.0, per-order shadow value 0.1, and exact knapsack
allocation. After this selection, the strategy is frozen before final tests.

The full WebSocket check uses the organizer's actual runner and service with
the R2 engine supplied at construction, without changing organizer files. It
runs 20 five-second intervals, 50 RFQs per interval, and the real two-second
closing window, replaying from row 800. Against two example dealers, seed 99123,
the bot earned 170.7502, filled 439 customer RFQs, paid 44.02 in fees, and incurred
zero penalties or rejected actions. This is an operational check against an
easy field, not evidence of a tournament win.

## Final evidence and reproduction

Final comparison: 2,200 sessions (11 fields x 100 sessions x two candidates),
plus 200 component-ablation sessions and 200 v6 cross-check sessions. The bot
outscored v7 in nine fields, tied one, and lost one. All 11 observed 100-session
rounds had positive average PnL, with zero stops, rejections, or penalties across
the candidate's 1,100 sessions.

| Primary field | Harsh points | v7 points | Harsh PnL/session | v7 PnL/session |
| --- | ---: | ---: | ---: | ---: |
| Competitive | 175.9 | 148.1 | 49.7 | 31.5 |
| Tight market makers | 176.0 | 131.3 | 50.3 | 28.9 |
| Subsidized quote war | 154.5 | 100.1 | 62.9 | 36.6 |
| Replay, competitive | 183.7 | 157.4 | 57.5 | 12.0 |
| Replay, tight market makers | 183.7 | 113.9 | 41.1 | 19.7 |

Paired 95% confidence intervals for the PnL improvement are +4.4 to +31.9 per
session in competitive and +7.8 to +35.0 in tight. Paired bootstrap intervals
for the points improvement are +7.8 to +46.5 and +21.5 to +82.8 respectively.
These are conditional on the simulated fields, not guarantees against live bots.

### Observed limitations

The extreme stress doubles root volatility and halves all residual gaps,
shrinking the arbitrage cushion while increasing the unavoidable first-move
risk. The candidate scored 148.1 against v7's 160.6 there and averaged only
5.3 +/- 12.1 PnL/session. Its bootstrap 100-session eligibility was 67.7%,
versus v7's 92.8%. **Do not interpret observed eligibility in 11/11 rounds as
certain eligibility under that different regime.** The selected defaults target
the released R2 data, whose root/gap volatility is materially more favorable.

In the synthetic heavy-toxic field, v6 earns much more PnL (273.2 versus 42.5)
by exploiting the deliberately predictable directional customer flow. Both
strategies score the field's maximum 183.7 points. This does not establish that
the new strategy dominates v6 in a field full of other informed-flow learners.
Customer toxicity and hidden limits are not identified by the supplied price
history. Existing v6/v7 and the final submission are preserved as alternatives.

See the [100-session benchmark](../reports/harsh_r2_v1_benchmark.md),
[machine-readable results and exact plans](../reports/harsh_r2_v1_results.json),
and [exploratory tuning summaries](../reports/harsh_r2_v1_tuning.json).

From the repository root, using the existing Python 3.11 evaluation environment:

```powershell
.venv_eval311/Scripts/python.exe round2/analysis/test_harsh_r2.py
.venv_eval311/Scripts/python.exe round2/analysis/test_harsh_r2_acceleration.py
.venv_eval311/Scripts/python.exe demo/run_demo.py --bot round2/strategies/harsh_r2_v1.py --data round2/data/r2_data.csv --rules round2/data/r2_settlement_rules.csv --check-only
```

Extract the saved final plan and rerun the 2,200-session comparison:

```powershell
.venv_eval311/Scripts/python.exe -c "import json; from pathlib import Path; a=json.loads(Path('round2/reports/harsh_r2_v1_results.json').read_text()); d=Path('out/harsh_r2'); d.mkdir(parents=True,exist_ok=True); (d/'reproduce_plan.json').write_text(json.dumps(a['plan']))"
.venv_eval311/Scripts/python.exe round2/analysis/harsh_r2_research.py --plan out/harsh_r2/reproduce_plan.json --output out/harsh_r2/reproduced.json
```

The `ablation` and `legacy_v6` sections in the results JSON include their own
100-session plans. A full live runner check is available with
`round2/analysis/harsh_r2_live_check.py`; it takes about 105 seconds and requires
permission to open a localhost WebSocket server. The in-memory engine tests are
`round2/sim/test_sim.py` and `round2/sim/test_arena.py`.

For official upload, copy the strategy under the organizer's required filename,
`3089_round2.py`. This strategy is now the Round 2 submission:
`round2/final_submission/3089_round2.py` is a copy of `strategies/harsh_r2_v1.py`
with only the module docstring reworded (the earlier kalp_r2_v7 submission is in git history).
No local test result is a guarantee against unknown live
submissions, hidden limits, or a different customer process.
