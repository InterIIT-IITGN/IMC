# harsh_r4_v1

Requested format: **50 RFQs per interval, 100 intervals per session, 100 sessions,
23 competing dealers**. Production file: `round4/strategies/harsh_r4_v1.py`.
This work targets round 4; the request's last reference to round 3 was treated as
a typo. Existing team strategies and the shared final submission are preserved.

## Scoring and the round-3 lesson

The supplied results and PARTICIPANTS.md use **linear ranks**: PnL has weight
1,000 across all 23 teams; customer notional and filled RFQs each have weight
500 across positive-PnL teams. Negative-PnL teams still get linear PnL points.
The scorer in `eval/points/official_points.py` reproduces every round-3 total
to rounding precision, including our **1,497.04**. PnL, volume and orders ranks
are separate; exchange turnover earns no customer points. Ties share points.

The older repository policy instead applies quadratic ranks and requires
positive average PnL for every component. Both scores are reported. Selection
considers both, with the observed linear mechanism first. A 1,000/500/500 split
does not imply that unlimited loss-leading is optimal: losing a PnL rank costs
about twice a customer rank. The aim is a profitable book plus affordable flow.

## Data separation and training findings

`build_harsh_r4.py` consumes exactly price rows **0–1800** using `islice` and
RFQs from intervals **1–180** using `takewhile`. Public specifications and
settlement formulas are separate inputs. No coefficient is fitted from dev or
holdout. Candidate selection uses synthetic sessions and the explicitly named
development split; reserved holdout rows 2401–3000 are excluded from candidate
fitting, selection and evaluation. Earlier repository reports include holdout
results; those reports are historical context, not evidence for this candidate.
Every stored synthetic-generator parameter was independently recomputed from
the 1,801-row prefix and matched exactly at its published rounding precision
(`analysis/harsh_r4_evidence/synth_fit_audit.json`). This includes starting
levels, gap means, gap persistence, innovations, scales and root volatility.

The new training report is `round4/analysis/harsh_r4_train.json`:

- Base tick log-return SD: 0.002025–0.004603, median 0.003191.
- Mean off-diagonal root return correlation: approximately zero; SD 0.0225.
- Variance ratios: 1.020 at 10 ticks, 1.100 at 50, 1.171 at 100 and 1.436 at
  300. Long-horizon estimates are noisy and overlapping; they do not establish
  a dependable directional trade.
- Mean momentum t-statistics across roots: 0.193, 0.099 and −0.075 at half-lives
  10, 20 and 50. Individual apparent signals face substantial multiple testing.
- Formula gaps have median persistence about **0.933/tick**, median SD **0.423**.
  This is the main recurring trading opportunity.
- Smart/dumb signed 30-tick markouts are +0.142/−0.141 tick SD, with naive
  t-statistics only +1.17/−1.19. RFQ overlap further weakens that evidence.
  Customer types are public, but a large fitted directional book is unjustified.

## Inventory book

Compile the public rules exactly as `settlement = W @ roots + c + N @ z`.
Each primitive uniform shock has zero mean and unit variance in `z`; descendants
reuse its column in `N`. Thus +1 P034 −2 P031 cancels the inherited random
shock as well as its base exposure. Constants and coefficients retain full
precision. A uniform draw's mean is fair value, not an observed future payoff.

The expected basis move is `(fair − exchange) * (1 − phi**horizon)` during the
session and `fair − exchange` in closing. The default has no momentum or flow
alpha. Covariance combines the 30 base factors, propagated primitive settlement
shocks and per-product gap risk. Integer coordinate descent approximately solves

`alpha @ positions − risk/2 * positions @ covariance @ positions
 − fees @ abs(positions − current_positions)`.

The optimizer works directly on executable lots. It reads live position limits,
fees, multipliers, lots and tradability, and changes to the smaller settlement
limits in closing. Required limit repairs bypass the turnover band. It returns
at most 200 exchange trades, with limit reductions first. There is no assumed
income added to the candidate's PnL and no external file access at runtime.

## Customer pricing

Quotes start at a configurable mixture of formula fair and exchange price,
plus fees and a small markup. Smart customers receive a small additional
charge. A cash allowance per order and a volatility-scaled allowance buy order
count and notional. The final default's cash term is `8 / quantity`, scaled by
the controller, rather than making the entire order allowance proportional to
volatility. Public winning outcomes train an affine model of **cash cost per
order versus volatility × quantity**, with separate side, type, base/derived
and exact-size buckets. Unlike a normalized spread-only model, it can distinguish
a fixed cash giveaway from a volatility giveaway. Observed competition can
justify bids beyond the initial allowance; the total funding budget still binds.

When available, the last rival-winning edge for the **same product, side and
size** takes precedence over the pooled estimate. It is adjusted for the current
fair-volatility scale. This limits mixing of unrelated product clearing prices.

A controller compares cumulative own orders and notional with the leading
rivals and adjusts quote aggression. The batch subsidy is capped by a fraction
of economic PnL after a two-SD reserve for current hidden-shock exposure, less
subsidies already spent. Economic PnL adjusts the exchange mark to formula fair.
When the budget cannot cover every competitive bid, a greedy allocator funds
complete bids by estimated order/notional benefit per subsidy dollar. Unfunded
orders receive the unsubsidized quote. It does not dilute every bid below the
estimated clearing requirement. The selected notional-benefit priority is 3;
this is an allocation proxy, not a change to the official 500/500 weights.

If no tradable formula gap exceeds three one-way exchange fees, the default
withdraws RFQ quotes and flattens tradable holdings. It does not invent a profit
source when the basis opportunity is absent. Zero PnL does not qualify for
customer points. This is a fallback, not a guarantee of positive PnL in every
regime: weak or static basis opportunities can still carry risk.
Final parameter selection and all attempted alternatives are in the evidence
files; performance tables are generated in `harsh_r4_results.md`.

Frozen defaults: risk aversion **0.0001**, horizon **12 ticks**, propagated shock
weight **0.05** during the session, closing risk multiplier **10**, **3** integer
coordinate sweeps, exchange/formula reference mixture **50/50**, cash order
allowance **8**, volatility allowance **0.4**, profit-spending fraction **40%**,
zero starting subsidy budget, affine and local clearing learners enabled,
complete-bid allocation, notional priority **3**, and no trend or flow forecast.
All constructor parameters remain defaulted and configurable.

Selection used 410 full-length paired training simulations: 96 inventory-screen,
72 quote-screen, 48 funding-finalist, 40 cash-allowance and 48 cross-field
confirmation sessions, followed by 54 affine-learning, 24 allocation/risk,
16 local-learning and 12 notional-priority sessions. Alternatives share seeds
within each screen. These are paired counterfactual runs, not 410 independent
historical observations. A prior 176-session prototype diagnostic suite exposed
the cash-copy weakness and was used for redesign; it is explicitly development
evidence for the final candidate. The final suite starts at seed **61000** and
uses no calibration seeds. The reserved provided-data holdout remains unused.

The first prototype scored 2,000 in its 100-session standard field, but only
1,369.57 in a tougher cash-subsidy copy field. This failure was retained, not
hidden. Affine learning improved the hard-field score to 1,565.22; local pricing
and allocation reached second place; notional priority 3 reached **first overall**
at **1,652.17 linear / 1,387.52 quadratic**, while preserving 2,000 in the
standard field. Its hard-field component ranks were 7/1/5: overall points,
rather than dominance of any single metric, selected the final configuration.
Flow alpha improved simulated PnL without improving linear points, so the weak
historical signal was not promoted to the production default.

After freezing, an additional 24 paired activity-budget ablations tested reducing
the funding fraction when standardized basis gaps shrink. These increased PnL
but did not improve linear points and reduced quadratic points in the small-gap
screen. They were rejected; the frozen source was not changed.

## Final frozen results

All cases use 23 dealers. The full round is **100 sessions × 100 intervals ×
50 RFQs** (500,000 RFQs). Other synthetic cells are 12-session diagnostics,
except the four-session cash-copy cell; development replay uses 45 intervals.

| Scenario | Sessions | Overall linear place | Linear / quadratic points | Mean PnL/session |
| --- | ---: | --- | ---: | ---: |
| Full-format round | 100 | 1 | 2,000 / 2,000 | 129,441.84 |
| Stronger customer effect | 12 | 1 | 2,000 / 2,000 | 129,845.71 |
| Volatility-scaled customer limits | 12 | 1 | 2,000 / 2,000 | 128,824.24 |
| Quarter gaps, 1.5× root volatility | 12 | 6 | 1,347.83 / 1,120.98 | 19,067.24 |
| True zero basis | 12 | 10, tied PnL group | 608.70 / 0 | 0.00 |
| Double root volatility, half gaps | 12 | 1 | 1,956.52 / 1,914.93 | 52,411.56 |
| Development replay | 12 | 1 | 1,869.57 / 1,756.14 | 52,742.28 |
| Cash-subsidy copies | 4 | Joint 1st, three-way tie | 1,608.70 / 1,325.14 | 108,109.23 |
| Static gaps, no innovations | 12 | 18 | 260.87 / 0 | −212.63 |

The cash-copy cell is second on quadratic total points: the competing order
leader earns 1,342.16. The attached results favor the linear rule, under which
the three leading profiles tie. No claim of an outright win under every rule
or every stressed regime is made.

The full round averaged **1,985.98 filled RFQs** and **10,089,536.74 customer
notional** per session. All 188 final sessions completed with **zero penalties,
rejected actions, crashes or timeouts**. Worst recorded callback: **91.96 ms**,
against the 1,000 ms limit. The source hash and each session's metrics are in
`analysis/harsh_r4_evidence/frozen_verification.json`; all 23-team leaderboards
are rendered in `harsh_r4_results.md`.

The weak/static-gap cells are material limitations. The strategy earns its
funding from recurrent basis opportunities; customer-rank spending can reduce
PnL rank when that opportunity is much smaller. The zero-basis fallback avoids
trading losses but earns no customer points. The final choice targets the
observed mean-reverting R4 data and robust competition, rather than claiming a
universal winner for markets without that opportunity.

## Competition and verification

Parameter alternatives run **separately on identical seeds**. They do not split
flow with one another. The preliminary mixed screen includes four real strategy
files plus 18 traditional rivals with explicit assumed side incomes. Those
fictional incomes make its absolute PnL ranks unsuitable as final evidence.

The adversarial field contains Raj v4, Kalp v2 and 20 independently implemented
barrier basis books, with varied entry thresholds, position capacity, reference
prices, subsidy sizes, profit budgets and factor hedging. Every rival's PnL in
that field comes from actual engine trades. Additional elite/self-play fields
use variants of the full portfolio strategies. The complete 23-team leaderboard
is retained, including rivals that beat the candidate.

The final suite has one **100-session full-length round**, six 12-session
full-length synthetic stress cells, a 12-session development replay diagnostic
(45 intervals, overlapping windows), and a four-session cash-copy diagnostic.
Short diagnostic cells are not presented as 100-session rounds. The 100-session
score also has a session-bootstrap diagnostic conditional on the model and field.

Stress naming correction: the original `gap_mult=0` test removed innovations
but retained the generator's fitted mean gaps. The prototype report's legacy
`zero_gaps` cell is therefore a **static-gap** test, not a true zero-gap test.
The final suite tests both: `static_gaps` retains those means; `zero_gaps`
explicitly removes means and innovations. The normal generator is unchanged.

The local organiser parser cannot read the released `rand()` formulas.
`preflight_harsh_r4.py` therefore checks a temporary copy with each rand replaced
by its mean and with training-only prices. The source kit and data are not
modified. Stochastic league runs retain actual independent per-session random
draws and their shared propagation. The frozen source passed all **11** contract
and accounting tests and the organiser preflight with **zero warnings**. Legal
subsidies can trigger money-losing-choice warnings under different check inputs;
they are explicit customer-acquisition costs, not API violations.

Reproduce from the repository root using Python 3.11 and the pinned packages:

```powershell
.venv_eval311/Scripts/python.exe round4/analysis/build_harsh_r4.py
.venv_eval311/Scripts/python.exe round4/analysis/test_harsh_r4.py
.venv_eval311/Scripts/python.exe round4/analysis/preflight_harsh_r4.py
.venv_eval311/Scripts/python.exe round4/analysis/verify_harsh_r4.py --jobs 8
.venv_eval311/Scripts/python.exe round4/analysis/report_harsh_r4.py
```

Synthetic prices are a train-fitted model, not an unseen live market. They assume
roughly independent Gaussian root returns, stable mean-reverting gaps and no
exchange market impact. Stress tests change these scales and customer effects,
but cannot establish a guaranteed win against unknown final submissions.
