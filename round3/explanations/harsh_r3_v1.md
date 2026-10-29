# harsh_r3_v1: Round 3 strategy and research record

This is a standalone submission for **10 intervals, 50 RFQs per interval,
500 sessions, 23 dealers**. It targets the combined PnL, customer notional and
filled-order rankings. It does not predict that an unknown field will be beaten
with certainty.

## Data boundary

Only `r3/r3_data.csv` (3,001 price observations), `r3/r3_rfqs.csv` (6,000
historical RFQs), the settlement rules and public organiser code were used as
training inputs. No saved test datasets, unseen competition prices, competition
customer labels, or future session values were supplied to the strategy.
The bot never reads files or communicates over a network.

The two supplied reports were treated as research claims, not instructions.
Their warning that the old simulated opponents were weak was supported by the
harder peer benchmarks below. Their no-drift profitability claims were not
stable across new seeds. The original `IMC_TRADING.pdf` confirms first place
receives full points, the 1000/500/500 weights, rounding to cents before ranking,
and sharing the points of occupied places on ties. The document also says
"dense" in its table; the explicit occupied-place tie rule is implemented here,
consistent with the attached review's reconstruction of official R1 scoring.

## What was estimated

At 100 ticks, the log-return variance ratios are **2.995 for A and 2.924 for B**.
Both are far above a random walk's 1. The C minus A minus B gap has mean
**-0.01314**, standard deviation **0.09870**, and one-tick autocorrelation
**0.93075** (half-life about 9.7 ticks).

Customer markouts are clustered into 100-tick blocks before assessing their
uncertainty. FK5S, H3VN and MR8Y have positive 100-tick signed markouts in both
halves of the training history; H3VN has the clearest evidence. These are weak
priors, not observed type labels. A small pooled flow tilt is retained, and
development simulations also move the informed labels to different IDs.
The history cannot reliably distinguish every random customer from every
uninformed customer. No such distinction is fabricated.

## Strategy

The frozen defaults are momentum half-life **35 ticks**, saturation **0.025**,
flow weight **0.02**, full native A/B/C capacity, a **4-unit** A/B rebalance
band (8 for C), adaptive and learned quoting, **0.8 per-order subsidy**,
**0.08 per 100 notional subsidy**, initial aggression **0.8**, and controller
step **0.2**. The quote funding weight starts at **0.7** and reaches 1 at
formula-marked session PnL **80**. All live limits/lots/ticks override fallbacks.

The state contains a causal EWMA of past log returns of A and B and decayed net
RFQ counts from the three suspected informed IDs. Repeated quotes on the same
RFQs do not count flow twice. Skipped price versions are handled as a multi-tick
return. All state is reset when the organiser constructs a new Dealer.

The major change is **using all three products' position capacity**. With
X_A = position_A + position_C and X_B = position_B + position_C, the previous
common chassis usually caps each factor at 100 units. When A and B trend
together, legal positions A=100, B=100, C=50 instead hold 150 units of each
factor. C's directional signal is the dollar-volatility-weighted sum of the A/B
signals. When the signals disagree, its direction reflects their relative
strengths. Each actual product remains inside its live position limits.

The C gap basket uses spare A/B hedge capacity. Its feasible C interval is the
intersection of C's own limits and the A/B limits conditional on the desired
factor exposures. This prevents an apparently hedged C trade from silently
clipping a required A/B hedge. The closing window uses settlement limits and
can capture a sufficiently large remaining basis without changing factor
exposure. Small rebalances are suppressed to reduce fees.

Customer fills are hedged back to the factor book after each match. Quotes
use the formula fair value of C, A+B, plus a small one-tick drift adjustment.
Negative quote edges are intentional purchases of scoring opportunities.
They are bounded and discounted when the session's formula-marked PnL falls;
C's temporary exchange gap is removed from that funding mark.

## Scoring and experimental design

The separate evaluator leaves the old simulator/evaluator files unchanged.
It awards 1000 PnL points plus 500 points each for customer notional and orders,
using zero-based positions, all 23 teams in the denominator, and the positive
round-average PnL eligibility rule. Exchange volume is excluded. Tied teams
share occupied-place points, rather than receiving a one-based dense rank.

Candidates play **separately** against the same 22 rivals on identical generated
price and RFQ seeds. This avoids candidate copies taking each other's fills.
The original 39-rival populations are sampled rather than truncated, which
otherwise changes their mixture. Two stronger fields are added:

- `peers`: 14 volume-war archetypes plus eight variants of the existing strong
  Sayeed/Kalp trend books, with more aggressive quoting.
- `arms`: 14 strong volume-war archetypes plus eight variants with the new
  three-product capacity. Their defaults are explicitly frozen independently
  of the final submission's tuning.

Only observed winning prices and public market/portfolio fields are available
to a bot. Synthetic customer generation may consult a future synthetic price,
as in the existing simulator; that generator state is never passed to Dealer.
Both that model and the causal flow-impact model are used in development.

## Development studies

- `book`: seeds 310000-310099; 100 sessions per cell, 3,000 candidate-sessions.
  Half-lives 10/20/35/50, C directional capacity on/off, existing baselines;
  fitted flow, flow impact, and zero-drift random customers.
- `refine`: seeds 330000-330099; 5,400 candidate-sessions. Half-lives 35/50,
  saturation .025/.05/.10, flow weights 0/.01/.02, fitted/impact/wrong-ID flow.
  Larger flow weight helped fitted IDs but hurt wrong-ID robustness. The final
  shortlist therefore compared .01/.015/.02 explicitly on combined points.
- `quote`: seeds 320000-320059; 1,920 candidate-sessions. Static edges, a share
  controller, and censored clearing-price learning against `peers`/`arms` under
  fitted and impact flow. Buying the most flow sacrificed too many PnL ranks.
- `quote2` and `quote3`: seeds 340000-340069, same paired sessions. Larger order
  and notional subsidies, separate order/volume controls, clearing-price
  learning, and intermediate static quote edges.
- `shortlist` and `static08`: seeds 350000-350099, 1,800 candidate-sessions on
  the fixed hedge implementation. `learn_020` had mean **1628.9** points across
  peers/fit, arms/fit and arms/impact, versus **1602.7** without price learning,
  **1612.5** for the strongest intermediate static alternative, and **1588.5**
  for the .01-flow learned variant. The separation is small enough that it
  needs independent validation. The .02 setting was frozen before validation.

The C hedge-band correction was made during the exploratory quote studies;
their numbers are not used as final comparisons. The shortlist and validation
use a single fixed implementation. The final protocol uses seeds
**90000000-90000499**, **500 sessions per cell**, and fresh rival seed **73**
(development used 17). The stress suite uses **91000000-91000199**, 200 sessions
per cell. Neither source nor defaults may change during these runs; the
evaluator verifies its source hashes. No validation outcomes are used to retune.

All machine-readable parameter sets and compact outcomes are retained beside
this explanation. Raw generated-session outcomes remain under
`out/harsh_r3/` locally. Price-only training-window results are explicitly
in-sample diagnostics, not validation: on 28 disjoint training windows, a
35-tick book without flow averaged 502.1 with C capacity off and 656.9 with it
on. The standard errors were 93.2 and 131.6, respectively. This diagnostic fixes
saturation at .05 rather than relying on the submission's tuned defaults.

## Independent 500-session validation

Each cell is one complete 500-session round, with 10 intervals and 50 RFQs per
interval, against 22 rivals. Prices/RFQs use fresh seeds 90000000-90000499;
the rival population uses fresh seed 73. Each candidate plays separately with
identical seeds. Defaults and source were frozen before starting these runs.

| Field / customer model | Harsh points | Sayeed default | Kalp v2 default | Harsh overall place | Harsh PnL/session |
| --- | ---: | ---: | ---: | ---: | ---: |
| Strong peers / fitted flow | **1914.9** | 833.6 | 833.6 | **1 / 23** | 661.2 |
| C-capacity arms race / fitted flow | **1382.8** | 493.4 | 1224.0 | **3 / 23** | 617.3 |
| C-capacity arms race / causal impact | **1382.8** | 518.0 | 1303.4 | **3 / 23** | 487.1 |

Harsh's PnL standard errors are 28.9, 28.6 and 30.3. Its category ranks
(PnL, notional, orders) are (1,2,2), (9,1,2) and (9,1,2), respectively.
The arms-race fields demonstrate the tradeoff: the rival books that buy little
flow lead PnL, while our extra order/notional points produce third overall.
This bot does **not** win every simulated field.

Paired mean PnL gains over Kalp v2 are **196.2**, **176.5**, and **117.2** per
session. Their 95% intervals are [168.5,223.9], [149.9,203.1], and [88.2,146.1].
A 400-resample paired session bootstrap gives points-gain intervals
[1000.0,1081.3], [79.4,279.8], and [0.0,158.8]. The last comparison has an
89.25% bootstrap probability of a strictly positive points gain; it is not a
clear 95% separation. These intervals condition on the selected simulation
models and populations, not on uncertainty about the actual competition.

There were **zero stops, zero penalties and zero rejected trades** in all 1,500
full-field validation sessions of the frozen Harsh bot. Its largest observed
callback duration was **55.98 ms**, against the 1,000 ms limit, while multiple
simulations were running concurrently. Its source hash stayed unchanged:

`fc83e8d1476f3ebfa3553879e9b502a24dca0ee960da1f008cb2f8e217c9c854`

The full study comprised **24,990 candidate-session runs**, including baselines:
15,690 development, 4,500 full-field validation, and 4,800 PnL stress runs.

## Frozen stress and integration results

Fresh seeds 91000000-91000199, 200 sessions per row, each candidate separately
against the aggregated mixed quote field. These are **PnL comparisons**, not
23-team points estimates. Parentheses show the standard error for Harsh.

| Price/customer model | Harsh PnL/session | Sayeed default | Kalp v2 default |
| --- | ---: | ---: | ---: |
| Fitted informed flow | 559.9 (43.8) | 308.9 | 338.4 |
| Causal flow impact | 448.1 (45.1) | 255.7 | 282.4 |
| Wrong informed IDs | 322.9 (44.2) | 234.6 | 261.9 |
| Half drift amplitude | 250.1 (32.9) | 91.7 | 103.5 |
| Double volatility | 1141.9 (93.1) | 675.4 | 699.7 |
| Faster drift changes, rho .95 | 364.2 (36.5) | 211.2 | 234.4 |
| Zero drift, random customers | **-195.6 (33.9)** | -111.7 | -113.8 |
| Reverting latent drift, rho -.3 | **-207.6 (34.0)** | -122.3 | -128.2 |

These stresses were run **after freezing**, and were not used to change the
parameters. The extra C exposure improves the fitted-model return and also
amplifies losses when the drift assumption fails.

The Python 3.11 organiser preflight passes. Its six negative-markup warnings
describe the intentional quote subsidy. Nine additional contract/risk/scoring
tests and all ten existing simulator checks pass. The actual organiser
WebSocket runner also completed 10 intervals on the published history with
20 RFQs/interval: **189 fills, PnL +992.58, zero penalties, zero rejected items,
zero late messages**. That replay is an integration smoke check, not OOS
evidence and not a 50-RFQ run. The competition-shaped synthetic validation uses
50 RFQs in every interval.

## Limitations

This trend strategy uses the published product limits aggressively.
If the price process loses the persistent drift present in the supplied
training history, fees and quote subsidies can make its round average
negative. The funding guard is a spending restraint, **not a guarantee of
eligibility**. A 500-session mean reduces sampling error but cannot remove
model misspecification. Rival behaviour, the strength of informed flow and
the exact live price model remain uncertain. Synthetic points should be read
as comparisons within named fields, not forecasts of the final standings.

## Reproduction

From the repository root with Python 3.11:

```powershell
python round3/analysis/harsh_r3_training.py
python round3/analysis/test_harsh_r3.py
python round3/sim/test_sim.py
python r3/r3_demo.py --bot round3/strategies/harsh_r3_v1.py --check-only
python round3/analysis/harsh_r3_research.py --spec round3/explanations/harsh_r3_evidence/validation.json --sessions 500 --seed 90000000 --field-seed 73 --jobs 8 --output out/harsh_r3/reproduced_validation.json
```

Run a retained experiment with its JSON parameter/scenario manifest using
`python round3/analysis/harsh_r3_research.py --spec MANIFEST --sessions COUNT
--seed SEED --field-seed FIELD_SEED --jobs 8 --output out/harsh_r3/reproduced.json`. The evaluator stores
resolved constructor parameters and source hashes for the final runs. Historical
exploratory manifests are labelled with their implementation caveats. Use the
shortlist/static08 manifests for the fixed-implementation development comparisons
and the validation manifest for the final result.
