# Raj R4 V5: plan (2 November 2026, deadline 23:59 IST)

Goal: a new Raj bot (`round4/strategies/raj_r4_v5.py`) that beats Harsh's `harsh_r4_v1` and V4
(`raj_r4_v4` = Kalp's final submission) on competition points in shared sessions, and that holds up
across different synthetic price models, rival fields and stress scenarios. No holdout data is used.

## What the handover and the diagnostics established

| Finding | Evidence | Consequence |
| --- | --- | --- |
| "Kalp latest" is V4 | `kalp_r4_latest.py` and `raj_r4_v4.py` differ only in the docstring | The three-team arena was Harsh against two copies of V4 splitting the flow |
| Harsh's lead is the gap book | one shared session (seed 12345): exchange-book PnL Harsh +155k vs V4 +48k; customer orders 3,611 vs 1,150 | PnL rank (weight 1,000) is decided by gap-book efficiency |
| V4's gross cap binds | the full during-session limit book is 4.44M of notional (train row 0) vs V4's 2M cap | V4 runs about half the gap capacity |
| The independent mispricing is the local residual | train rows 0-1800: innovation cross-correlation 0.019 mean / 0.095 max for residuals against direct parents, 0.039 / 0.92 for total-formula gaps; AR(1) 0.93 for both; total gap variance 1.8x local for chained products | Kalp's simulator (independent total gaps) is mis-specified; Raj's generator (local residuals) has the right structure |
| Hidden limits are one-sided | `rfq/engine.py` `eligible`: an ask only has to be <= exchange + offset | A generous quote is always eligible; flow is a pure price war against the best rival |
| Fills are hedged at the exchange price | a fill moves the book away from its target; the bot trades back at the next exchange price plus fee | Our cost basis for a quote is the expected next exchange price +- fee. V4 quotes off the formula value and pays the gap away; Harsh's 50/50 blend pays half of it |

## V5 design

1. **Gap book (PnL engine).** Executable-lot coordinate descent (as in V4 and Harsh) on
   `alpha.q - risk/2 q'Sigma q - fees|q - pos|`, with the full during-session limits (no gross cap) and the
   end limits in the closing window. Alpha = total gap x (1 - phi^h) during the session, the full gap at close.
   Sigma = low-rank root factors + shared rand shocks + diagonal residual variance.
2. **Online reversion guard.** Estimate phi from the live session's own local residuals (pooled, then per
   product with shrinkage toward the training phi) and use it in alpha. If gaps stop reverting (phi -> 1) the
   intraday alpha goes to zero: no churn, positions are only built for the final convergence at settlement.
   Same for a persistent offset (an exchange price that tracks the true rand draw): it shows up as phi ~ 1 for
   that product.
3. **Exchange-referenced quoting.** Reservation price = expected next exchange price
   (p + (1 - phi) gap + customer-impact term) +- fee, using the fee-saving side when the fill moves the book
   toward its target. Smart customers get a small charge, dumb ones a small discount.
4. **Flow controller.** Learn the best rival price per bucket (product, side, size) from public winning prices.
   Fund the RFQs with the best (order + notional benefit) / cost ratio up to a budget. The budget is a share of
   the marked PnL and rises when a rival leads on orders or notional (all public via `on_customer_result`).
   Keep PnL safely above the best rival's estimated PnL. PnL rank is worth twice each customer rank.
5. **Safety.** Same-side batch caps, priority ordering of limit corrections, at most 200 actions per call,
   try/except everywhere, quote withdrawal on missing data, callbacks well under 1 s.

## Evaluation (round4/v5/run.py)

Generators (all fitted on train rows 0-1800 only):
- `kalp_total`: the existing `round4/sim/r4sim.py` synthetic (independent total gaps), with rival populations.
- `local`: the same simulator with the train-fitted local-residual structure (the realistic one).
- Stress (on `local`): `gap_small` (x0.4), `gap_large` (x2), `fast` (phi 0.85), `slow` (phi 0.98), `walk` (no
  reversion during the session, settles by formula), `reveal` (exchange tracks the true rand draw),
  `vol2` (2x root vol), `strong_cust` (strong smart/dumb impact), hidden limits in `vol` mode.
- Raj's independent generator (`round4/sim/synthetic.py`: fit / volatile / basis_walk), all bots together.

Fields: `team` = V5 + Harsh v1 + V4 + 20 rivals (competitive / volwar / hogwar); `solo` = V5 + 22 rivals;
`strong` = V5 + Harsh v1 + V4 + perturbed copies of Harsh and V4 as rivals (an arb-aware field).

Scores: squared PDF rule and observed linear rule, PnL, orders, notional, losing sessions, stops, penalties,
max callback time.

Seeds: selection 1,000,000+ (all tuning); validation 2,000,000+ (fresh, after freeze, no retuning).
Dev replay (rows 1900-2400, at most 49 intervals) only as a short diagnostic. Holdout rows 2401-3000 are never read.

## Acceptance

V5 must beat Harsh v1 and V4 on mean squared and linear points in the `team` field for the `local` and
`kalp_total` generators, and keep positive mean PnL with points >= Harsh in most stress cells. It must have no
stops or penalties and a max callback under 300 ms. If it does not beat Harsh, report that honestly and say
which component falls short.

## Timeline (IST)

13:00-15:00 harness and generators; 15:00-19:00 V5 build and selection; 19:00-21:30 freeze and validation;
21:30-22:30 preflight, tests, docs and handover, push.
