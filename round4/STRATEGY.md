> Historical V1–V3 document. Current V4 documentation: [benchmarks/README.md](benchmarks/README.md). Superseded bot sources are in Git commit `3a651b2`.

# What the frozen dealer actually does

The goal is positive round-average PnL plus customer order/notional ranks.
Buying more flow is useful only when its cost does not destroy PnL eligibility.
Round 4 adds a different problem from R3: many products share the same
underlying price and random settlement risks, even when their names differ.

## Settlement and risk

The public formulas compile to

`settlement = W @ final_root_prices + c + N @ z`.

W is 200 by 30. N contains 30 primitive random risks, scaled so each component
of z has mean zero and variance one. A uniform rand(a,b) has mean (a+b)/2 and
variance (b-a)^2/12. Each occurrence gets one draw per session in the local
simulation; descendants inherit exactly the parent's draw. The primitive
draws are assumed independent in the simulator.

For example P034 settles at 2*P031. Holding +1 P034 and -2 P031 cancels both
their base-price and inherited random risk. Pricing those products with
independent random draws would invent a risk that the formula does not have.
Conversely a small unmatched fraction of P132 can carry substantial risk:
its primitive uniform term has SD about 448.33 per product unit.

The bot knows the distribution and mean, not the hidden draws. Offline
compilation places constants inside the Python file; the live bot reads no
CSV, file, network endpoint or persistent session state.

## Forecasts

At each new price version the dealer updates a 15-tick EWMA of root log
returns, accounting for skipped versions. The frozen default **disables the
root-trend term**; a balanced challenger retains a quarter weight. This choice
comes from the full-length scenario screens, not from a claim that momentum
can never work.

Each smart RFQ adds its signed direction, each dumb RFQ subtracts it, and a
normal RFQ adds zero. The impulse is projected onto the root factors according
to the traded product's risk loadings and decays with a 20-tick half-life.
Orders are counted once, regardless of re-quotes or who wins. The pooled
training coefficients were .01130 and .00651 in two blocks; the fitted
coefficient is half the smaller one, .003254, and the frozen default applies
a further .5 weight. These are weak forecasting coefficients, not customer
type probabilities. Types come directly from the published participant file.

For a derived product the current local residual is its exchange price minus
the formula evaluated on its direct parents' exchange prices and the uniform
term's expected value. Training-only AR(1) estimates, shrunk toward .94 and
bounded to [.5,.995], forecast that residual. Parent forecasts are propagated
in formula order. During the final hedge window residuals are removed from
the terminal expectation, consistent with settlement rules.

## Inventory

The target holdings approximately maximize

`alpha @ q - risk_aversion/2 * q @ Sigma @ q - fees @ abs(q-current)`.

Alpha is the predicted six-tick price change during the session; in closing
it uses the terminal formula and a two-tick root forecast. Sigma combines
shrunk training root covariance translated into price units, shared random
settlement covariance, and a diagonal allowance for local residual risk.
The full random covariance applies in closing; a .05 weight is used during
the session. This is a risk heuristic, not a guarantee against loss or an
exact solution of a market-making dynamic program.

Five coordinate-descent sweeps solve the continuous problem approximately.
Targets obey live interval/final long and short limits, multipliers and
tradability. A gross marked-notional cap of 180,000 applies to planned holdings.
Targets are rounded to executable lots, then three more coordinate sweeps
choose legal lot positions that improve the same objective. This second step
matters: separately rounding offsetting legs can create an unintended random
settlement bet. The fixed frozen risk aversion is .01.

The hedge callback sorts necessary limit reductions first and returns at most
200 product trades. A two-unit band reduces small rebalances; it never delays
a required limit correction or a closing trade. Customer fills may briefly
breach limits under the organiser rules and carry one price move before the
batch hedge. Missing price snapshots cause explicit quote withdrawal and
flattening of known tradable inventory rather than valuation on stale data.

## Customer prices

Quotes use next-tick expected liquidation value plus exchange fees and a
small edge. Smart customers receive a risk charge; dumb customers receive a
smaller favorable adjustment. This is separate from the aggregate flow
forecast and is deliberately modest.

Order and notional incentives can reduce the edge. The aggregate proposed
concessions across the active batch are limited by a small initial budget
(2 currency units) plus .12 of positive conservative marked PnL, less recorded
negative-edge spend. Conservative PnL uses expected settlement value and
deducts one SD of the portfolio's shared random-shock exposure. Spending is
not an enforceable positive-profit guarantee; model error, inventory losses
and asynchronous fills can still lose money.

Public winning prices on RFQs we lose update a censored clearing-price
estimate, pooled by root/derived type, customer type, side and size. Own wins
do not reveal a runner-up price. Public order/notional totals adjust the
subsidy level gradually. The bot never observes rival inventories or PnL.

## Limits of the evidence

Only 180 training intervals and four short development price windows are
available under the reserved split. Full-sized sessions therefore use fitted
synthetic models. These share assumptions with the bot, and success on them
does not establish competition rank. The basis-walk stress tests failure of
intraday reversion; unknown relation dynamics, hidden customer acceptance
limits, runtime congestion and stronger rival prices remain material risks.

The frozen source, actual scenario results and both scoring interpretations
are recorded under reports/. The real 22-opponent comparison is a separate
next step. No submission, commit or push is implied by the local candidate.
