# Raj R4: V5 research and the final bot

**Final bot: `round4/strategies/raj_r4_v6.py` (= `round4/submission/3089_round4.py`, sha256 `7eced250...`).**
V6 = V5.1's gap book + Harsh v1's flow engine with exchange-referenced quotes. Best mean - sd of points in both
independent seed blocks of the fresh analysis; see `round4/v5/ANALYSIS.md` (protocol, all candidates, decision).
Fallback with less new code: `round4/strategies/raj_r4_hx.py` (Harsh v1 + three defaults). Earlier checkpoint: frozen V5.

## V5 (frozen checkpoint): strategy, evidence and reproduction

Bot: `round4/strategies/raj_r4_v5.py` (built from `round4/v5/dealer_v5.py` + a train-only MODEL by `round4/v5/build.py`).
Frozen before validation: `round4/v5/freeze.json` (sha256 `ab381ccf3033d0535b069f77b88eec841c441eb86b62c14c6b283a33ec3c7a5c`).
Plan: `round4/v5/PLAN.md`. Validation results: `round4/v5/RESULTS.md`.

## Why a new bot

The three-team arena on this branch (Harsh v1, V4, "Kalp latest") was really Harsh against two copies of V4:
`kalp_r4_latest.py` differs from `raj_r4_v4.py` only in its docstring. Harsh led because of a stronger exchange
book (V4's 2M gross cap binds: the full during-session limit book is 4.44M of notional) and much more flow.
Train-only diagnostics (rows 0..1800) found two things the earlier bots did not use:

1. **The independent mispricing is the local residual**: exchange price minus the product's own formula on its direct
   parents' exchange prices. Innovation cross-correlation is 0.019 mean / 0.095 max for local residuals and
   0.039 / 0.92 for total-formula gaps; AR(1) ~0.93 for both. Kalp's simulator draws independent total gaps, a
   mis-specification; Raj's generator (`round4/sim/synthetic.py`) has the right structure.
2. **Customers' hidden limits are one-sided** (`rfq/engine.py`): any price better for the customer is eligible,
   so flow is a pure price war. Our cost of a fill is the next exchange price +- the fee (we trade it back), not
   the formula value (V4 pays the gap away) or Harsh's 50/50 blend (pays half of it).

## What V5 does

1. **Gap book.** p = M (roots, constants + local residuals) with M = (I - A)^-1 from the published direct-parent
   formulas. Expected move of every product over h ticks = M ((phi^h - 1) e); at the close the whole residual chain
   closes (settlement = formula). Executable-lot coordinate descent maximises alpha.q - risk/2 q'Sigma q - fees|dq|
   inside the live during-session limits (end limits in the closing window), no gross cap, risk 1e-6 (near
   risk-neutral: the ranking is on the 100-session average). Sigma = root factor loads + shared rand() shocks +
   diagonal gap variance.
2. **Online reversion guard.** phi is re-estimated from the session's own residuals (pooled shift + per-product
   shrinkage to the train phi, 300-tick prior); a shrunk session mean is removed from the residual. If gaps stop
   reverting, intraday alpha goes to ~0 (no churn) and only the convergence at settlement is held; a persistent
   offset (e.g. an exchange that already prices the true rand draw) is not traded as a gap.
3. **Customer-impact forecast.** Smart / dumb RFQs (published labels) push their product's formula value their way /
   against them (train rows: about 0.05 of an interval sd after 30 ticks, 0.08-0.09 after 50; the problem statement
   says so too). Each typed RFQ adds 0.06 x the product's interval sd, spread over the legs by variance share,
   realised over ~25 ticks. The book trades it fully on the base products and at half weight on formula products
   (half weight keeps ~90% of the simulated gain and halves the loss when there is no impact at all).
4. **Exchange-referenced quotes.** Break-even = expected next exchange price +- (fee, or -fee for units that move the
   book toward its target) + smart charge / dumb discount + 0.01. The best rival price is predicted by an online
   ridge regression of public winning prices on [1, product vol, signed gap] per (size, customer class), plus a
   per-product residual; quote one tick inside it when that clears break-even (free volume).
5. **Priced flow.** Other RFQs are funded only when their cost is below kappa_o per order + kappa_v per 1k notional;
   the controller scales each kappa per ranking from the public order / notional tallies of every dealer (up while a
   rival leads, down when well ahead; orders are given up when behind by > 40% after 15 intervals). Spending is capped
   by 40-50% of a blend of marked PnL (less a 1-sd rand reserve) and the book's expected earnings net of fees. Large,
   expensive products buy notional most cheaply; size-2 RFQs buy orders most cheaply.
6. **Safety.** Same-side batch caps, breach corrections first, <= 200 actions, try/except in every callback, quotes
   withdrawn and positions flattened on a partial price snapshot. 11 contract tests (`round4/v5/test_v5.py`).

## Data boundary

All fitted numbers (MODEL: root vols, local-residual phi / variances, total-gap variances; `local_params.json` for
the generator) come from `round4.analysis.data.prices('train')`, rows 0..1800; a test patches the loader and checks
that the build reads `train` only. No dev or holdout row was read for V5. The organiser pre-flight is run through the
bounded `round4.sim.exchange` adapter. See the V5 audit entry in `round4/DATA_POLICY.md`.

## Reproduce (Python 3.11, numpy 2.3.5)

```sh
uv venv --python 3.11 .venv-r4
uv pip install --python .venv-r4/bin/python -r requirements.txt
.venv-r4/bin/python -m round4.v5.fit_local          # local_params.json (train only)
.venv-r4/bin/python -m round4.v5.build              # rebuilds raj_r4_v5.py byte-identically
.venv-r4/bin/python -m unittest round4.v5.test_v5 -v
bash round4/v5/validate.sh                          # the frozen validation (writes out/v5/val/)
```

Arena tools: `python -m round4.v5.run` (shared sessions, squared + observed-linear points, PnL decomposition) and
`python -m round4.v5.sweep` (paired parameter sweeps). Scenarios: `round4/v5/scenarios.py`.
