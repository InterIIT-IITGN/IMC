> Historical V1–V3 document. Current V4 documentation: [benchmarks/README.md](benchmarks/README.md). Superseded bot sources are in Git commit `3a651b2`.

# Round 4 research and implementation plan

Prepared on Raj's `raj` branch, starting from remote main `f5e9378` on
2026-10-31. This plan precedes strategy implementation. Harsh's Round 3 source
and all organiser engine code stay unchanged.

## Objective and evidence

The supplied leaderboard shows team 3089 fourth in R3 (1497.04 points) and
fourth overall (1724.46). R3 customer-notional and order points were 477.27 and
454.55, while PnL points were 565.22. Flow was already strong; increasing
subsidies without improving trading PnL is not the obvious next step. These are
user-provided official-result screenshots, not reproduced simulation results.

The screenshot does **not** match the squared-rank scoring used in the prior
handover. PnL steps are 1000/23; customer-category steps appear to be 500/22.
Rank/denominator interpretation cannot be fully established from a cropped
table. Raj explicitly requested both scoring modes (no updated announcement):
report PDF squared ranks over all participants, and linear ranks over eligible
participants as the screenshot-compatible interpretation. Include raw metrics
and ranks so neither model can hide a weak result.

## Verified Round 4 changes

- The supplied kit has 200 products: 30 LAST_PRICE roots and 170 affine
  descendants, with 30 primitive uniform random settlement terms. Formula
  dependencies are recursive; inherited shocks must remain shared.
- Published customer labels: smart AU3P/WX2F/ZE1K; dumb CJ4N/DQ2W/RT3B;
  the six other labels are normal. These replace R3's inferred customer IDs.
- Fifty RFQs per history interval, sizes 2/4/10. Live specifications control
  ticks, lot sizes, fees, multipliers and asymmetric limits. Interval limits
  are twice final limits in the kit. Boundary penalties precede matching;
  fills carry one price move before the next hedge.
- Python 3.11, numpy 2.3.5, standard library and rfq.sdk; one self-contained
  Dealer file, no I/O, callback below 1 second, at most 200 actions/callback.
- PDF schedules R4 for 2 November 2026, end of day; changes may be announced
  externally. Raj supplied the round details on 1 November: **50 RFQs per
  interval, 100 intervals per session, 100 sessions per round**. This supersedes
  the initial 10-interval research assumption. The 50-interval development
  prefix cannot provide a full session; short replay checks are diagnostics
  only. Full-length comparisons use explicit training-fitted synthetic models.
- Existing shared kit cannot parse rand(). Implement a clearly identified
  local replay adapter with the stated uniform law. Do not silently replace
  shocks with means or alter matching/fees to improve results.

## Research choices

1. **Factor and settlement risk first.** Compile each product as
   S_i = W_i S_roots + c_i + N_i z, with independent unit-variance uniform
   primitive shocks z. Descendants share the same z coordinates. Price the
   mean but constrain the whole portfolio's factor and random-shock exposure.
   A random mean is not a guaranteed payoff. P132 alone has settlement-shock
   SD about 448.33 per unit under the independent-shock model.
2. **Conditional forecasts, not universal max-limit momentum.** Training rows
   0..1800 have median root variance ratios about .997 at 10 ticks, .981 at
   50 and .874 at 100, unlike R3. Estimate conservative root momentum and
   mean-reversion coefficients, require consistent signs across training
   blocks, and shrink toward zero. Model each published formula's local
   price residual with a bounded AR(1), then propagate forecasts through the
   graph. Use covariance shrinkage and no-trade bands for estimation error
   and execution costs.
3. **Causal customer flow.** Use signed counts weighted by the published type
   and projected through factor loadings, once per RFQ. Fit a pooled small
   coefficient using training-only forward returns; never expose future
   prices to the bot. Account for all RFQs, including those we do not win.
   Quote smart flow with a risk charge and allow tighter dumb-flow quotes,
   subject to measured markouts and a bounded budget.
4. **Constrained portfolio allocation.** Approximately maximize
   alpha^T q - gamma/2 q^T Sigma q - transaction_cost(q-current)
   under live per-product limits. Coordinate descent over a shrunk covariance
   captures offsetting baskets without treating each name independently.
   At closing, remove temporary residuals, include full settlement-shock
   covariance, and enforce the smaller limits immediately. Use lot-safe
   rounding, a gross exposure cap, and risk-first action scheduling.
5. **Competitive quotes with a spending limit.** Quote against next-tick
   liquidation value, including fees and flow, not an unconditional terminal
   value during the session. Retain R3's useful order/notional incentive and
   censored rival-price learning, but cap aggregate proposed concessions and
   reduce them when conservative PnL weakens. Own wins do not reveal the
   runner-up. Do not claim a positive-profit guarantee.

Relevant primary research:

- [Avellaneda and Stoikov (2008)](https://math.nyu.edu/~avellane/HighFrequencyTrading.pdf):
  inventory-dependent reservation prices; its Poisson/LOB assumptions do not
  directly describe this all-or-nothing shared RFQ contest.
- [Bergault and Guéant, Size matters for OTC market makers](https://arxiv.org/abs/1907.01225):
  factor reduction and size-dependent RFQ pricing, directly relevant to 200 names.
- [Bergault et al., Closed-form approximations in multi-asset market making](https://arxiv.org/abs/1810.04383):
  interpretable multi-asset approximations rather than a huge dynamic program.
- [Cartea, Jaimungal and Ricci; author's research page](https://utstat.toronto.edu/sjaimung/research.htm):
  distinguish influential order flow and model uncertainty. We use a modest
  causal approximation, not a claimed reproduction of their optimal strategy.

An end-to-end RL policy is deferred: 180 training intervals are too little
independent information to justify a high-dimensional learned policy. An
unshrunk 200-name optimizer or automatic max-limit R3 port would also conceal
substantial estimation/concentration risk.

## Checkpoints and acceptance

1. Fit and document only the training prefix; development/embargo/holdout are
   fixed in DATA_POLICY.md. Record fit hashes and all candidate parameters.
2. Implement a standalone candidate, a deterministic reference baseline and
   ablations for flow, basis and directional components.
3. Use the unchanged organiser Engine for replay, matching, fees and penalties;
   test random settlement propagation independently and integrate through the
   actual websocket runner with a bounded development-only export.
4. Check malformed/partial markets, duplicate versions, repeated RFQs, live
   limits, missing/nontradable names, tick/lot rounding, action limits,
   closing exposure and runtime. Test missing/weak flow and volatile/reverting
   paths without feeding those results back as final holdout evidence.
5. Compare small declared candidate sets on development sessions, report both
   scoring conventions, PnL distribution, flow, fees, penalties/rejections and
   stop reasons. Poor results stay in the record.
6. Freeze a candidate and prepare a reproducible 23-seat arena accepting actual
   competitor files. Invented rivals are explicitly simulated; no claim that
   they are the real 22 strong competitors. The sealed holdout and final
   tournament remain for the subsequent frozen evaluation requested by Raj.
