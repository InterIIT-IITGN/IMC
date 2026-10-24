# harsh_r2_v2: Hem comparison and Round 2 optimization

Created 2026-10-24 on `r2_harsh`. The standalone submission is
`round2/strategies/harsh_r2_v2.py`. Existing strategies and the final submission
are preserved. Hem's reference is an unmodified copy in
`round2/opponents/hem_r2_v1.py`, from refreshed `origin/hem` commit
`2a49258c2ebd384162922d5d18daa6e3ef580584`.

## What Hem changes, and what actually helps

Hem inherits Harsh v1's joint neutral integer optimizer, censored survival
learner, reference-frame selection, and exact knapsack allocation. These are
shared architecture, rather than explanations for the performance difference.
The substantive changes are:

| Parameter / behavior | Harsh v1 | Hem v1 |
| --- | ---: | ---: |
| Order bonus | 0.10 | 0.20 |
| Notional bonus | 0 | 0.015 |
| Trading-cost multiplier | 3.0 | 2.8 |
| Product-inventory reservation shading | 0 | 0.05 |

The published Hem benchmark uses 50 sessions, 10 RFQs per interval, three bots,
and `tools/fast_test.py`. That harness imports the demo product specifications
and the R1 `Engine`: B has limit 25 and fee 0.02, C/D/E receive default demo
specifications, and there is no R2 interval-limit tier. These are materially
different from the released R2 rules. Its +3.48 PnL/session advantage should not
be treated as established R2 dominance.

We reran six ablations in each of competitive and tight fields: 100 paired
sessions each, seeds 88001–88100, 20 intervals, 50 RFQs, correct R2 limits and
fees, and 22 fixed rival bots. Results relative to Harsh v1:

| Change | Competitive PnL delta | Competitive RFQs delta | Tight PnL delta | Tight RFQs delta |
| --- | ---: | ---: | ---: | ---: |
| All Hem changes | -5.87 | +5.79 | +2.59 | +1.51 |
| Bonuses only | -2.33 | +7.69 | -3.53 | +8.53 |
| Shading only | -0.86 | -0.88 | +6.62 | -11.57 |
| Cost multiplier only | -0.25 | -0.44 | +1.39 | -2.04 |

The bonus-only RFQ improvements have paired approximate 95% confidence
intervals [+6.66,+8.72] and [+6.50,+10.56]. Thus the additional flow is real in
these fields. Shading alone reduces flow; it saves about 1.20/session in fees
in the tight field, rather than generating the claimed broad increase in flow.
Lowering the trading threshold adds about 2.23–2.25/session in fees, with no
clear mean-PnL advantage. Hem's overall competitive PnL delta has a paired 95%
interval [-10.35,-1.38]; its tight-field interval is [-3.41,+8.60].

The useful lesson is to price the value of orders and notional explicitly while
accounting for their economic cost. A zero edge against formula fair does not
mean zero cost after hedging. Product inventory from a neutral arbitrage book
also does not directly measure factor risk.

## What v2 adds

**Economic continuation pricing.** Let `s=+1` for a customer BUY, `q` be size,
`m` the current exchange price, and `x` the current portfolio. Define

`V(x) = max_neutral_target[-gap·target - actual_fees·abs(target-x)]`.

A fill changes inventory to `x' = x - s*q*unit_product`. Its immediate economic
edge per unit is `s*(price-m) + (V(x')-V(x))/q`. Quotes use this continuation
value, with a small retained inventory shade, in the survival-model objective.
The calculation considers alternative neutral hedges across all five products,
including quantity-dependent transaction costs and capacity constraints.
It is a current-price continuation estimate, not a forecast or guaranteed
realized fill profit. Subsequent matching and the first move before hedging
still create market risk. Multiple RFQs can also share hedge capacity, so their
individual continuation values are a pricing approximation, not a jointly
additive batch-PnL guarantee.

**Soft customer-capacity reserves.** The exchange objective subtracts
`capacity_value * max(position-(long_limit-reserve),
-position-(short_limit-reserve), 0)` for each product. Ordinary opportunities
leave room for RFQs; larger gaps can justify using that room. This improves
on shrinking every arbitrage limit permanently. The solver includes all new
capacity breakpoints and remains an exact integer optimizer for its stated
objective. Closing disables the capacity charge and uses actual fees and the
settlement limits.

**Flow incentives and safety.** The quote objective uses an order bonus of 0.60
and notional bonus of 0.030. Formula edge remains nonnegative at quote time.
Every RFQ is indivisible, and side budgets cover acknowledged positions, the
next hedge target, and the previously issued target. All root exposure is
neutralized after hedging; neutrality does not remove the first-move risk
between customer matching and the next hedge.

| Parameter | Frozen default |
| --- | ---: |
| `arb_fraction` | 1.0 |
| `hysteresis` | 3.0 |
| `order_bonus` / `notional_bonus` | 0.60 / 0.030 |
| `kappa_skew` | 0.05 |
| `cost_weight` | 1.0 |
| `reserve_units` / `capacity_value` | 8 / 0.04 |
| `min_edge` / `quote_fraction` | 0 / 1.0 |

## Selection, independent validation, and reproducibility

Initial ablations: 288 sessions, seeds 85001–85024. Broad mechanism screen:
1,092 sessions, 13 configurations, seeds 86001–86028, competitive/tight fields
and a direct three-bot field. Fresh selection: 1,920 sessions, 12 configurations,
seeds 87001–87040, a different rival population (seed 17), competitive/tight,
heavy-toxic, and doubled-volatility/half-gap fields. The separate 1,200-session
Hem ablation confirmation above explains the mechanisms; it does not tune v2.

The selected `economic_reserve` configuration has equal-field averages of
40.56 PnL, 161.76 customer RFQs, and 93,068.74 customer notional per session. Its
177.91 average points is highest in selection. It is on the measured three-metric
Pareto frontier; the other frontier profiles retain more PnL or more notional.
This is an empirical tradeoff, not a proof of a global optimum over all possible
bots or opponent populations.

Defaults were frozen before the final validation. Source SHA256:
`b62b593c6f84b7f4332041b8d654fe5c73132244dc822d36ac408ada40349fd8`.
Final validation uses fresh seeds 95001–95100, unseen rival parameters (population
seed 73), 14 fields, 100 sessions per field, and all three bots sharing the same
RFQs with 21 rivals (24 teams). Replay windows begin at
`800 + (seed*37) % 197`, outside the first 800 calibration rows. These windows
overlap; replay confidence intervals reflect customer randomness conditional
on those price windows, rather than independent market paths.

Plans and summaries are retained in `round2/reports/harsh_r2_v2_tuning.json` and
`round2/reports/harsh_r2_v2_results.json`. Raw local sessions are under
`out/harsh_r2_v2/`. To reproduce any stage, extract its `plan` to JSON and run:

```powershell
python round2/analysis/harsh_r2_v2_research.py --plan PLAN.json --output RESULT.json
python round2/analysis/harsh_r2_v2_report.py RESULT.json REPORT.json
python round2/analysis/test_harsh_r2_v2.py
python round2/analysis/harsh_r2_v2_research.py --audit
python round2/analysis/harsh_r2_v2_live_check.py
python demo/run_demo.py --bot round2/strategies/harsh_r2_v2.py --data round2/data/r2_data.csv --rules round2/data/r2_settlement_rules.csv --check-only
```

The optional research shortcut skips intermediate private quote replacements
for explicitly audited bots, while preserving all exchange hedges, first/last
quotes, results, and relevant v7 observations. Eight paired checks on the frozen
v2 and Hem verify exact all-team PnL, fills, positions, fees, penalties, rejects,
and stops against the full schedule. Set `fast=false` for full scheduling.
The submission itself always uses the normal callback schedule.

Tests include exhaustive small asymmetric books with the new capacity objective,
known-fee economic continuations, quote/rebalance race safety, worst-case
simultaneous fills, rejected-batch recovery, ticks, bounded history, and neutral
replay positions. Simulator and arena suites pass. Organizer preflight passes.
Testing runs on Python 3.13.4; the preflight also verifies Python 3.11 syntax,
but a Python 3.11 runtime was not installed locally.

The released sample and synthetic generator do not identify the true opposing
strategies or customer process. Positive average PnL is an eligibility cliff,
and high-volatility/small-gap regimes remain a separate stress case. The final
benchmark report records the observed tradeoffs and bootstrap uncertainty.

## Frozen validation outcome

Across 14 equally weighted fields, v2's observed mean PnL / RFQs / customer
notional per session is 49.44 / 137.21 / 80,940.34, versus Hem's
42.00 / 96.38 / 67,042.91 and Harsh v1's 41.46 / 80.84 / 53,826.26. V2 is the
sole empirical aggregate Pareto frontier member among these three bots.
It beats Hem on points in 11 fields, ties two, and loses the extreme stress.

All 1,400 v2 sessions have zero penalties, rejected actions, or stops. Positive
average PnL holds in 13/14 fields. The extreme doubled-volatility/half-gap case
averages -10.76 ± 11.02 PnL/session, and its conditional bootstrap eligibility
estimate is only 16.85%, versus Hem's 96.10%. V2 is not a universal improvement
across market regimes. Full tables and confidence intervals are in the
[frozen benchmark](../reports/harsh_r2_v2_benchmark.md).

The actual 20-interval WebSocket check also passes: +59.0954 PnL, 330 customer
RFQs, and zero penalties, rejected actions, or stops. This operational run uses
the R2 engine, seed 99023, replay row 800, and both incumbents as opponents.
