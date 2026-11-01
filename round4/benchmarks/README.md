# V4 challenger versus Kalp

V4 is `round4/strategies/raj_r4_v4.py`. V4 is now the submission copy too. The previous Raj bot sources were removed
at Raj's request; their results and frozen hashes remain historical evidence.
Retrieve old sources from Git commit `3a651b2` when reproducing an old manifest. See PLAN.md, v4_freeze.json and RESULTS.md.

The baseline `kalp_r4_v2.py`, `sim/points.py`, and `sim/r4sim.py` originate from
main commit45acefe (Kalp's work). r4sim.py is locally adapted to disable whole
history replay and use training-prefix RFQ frequencies. Its synth_params.json
is regenerated using training rows0..1800 only, not copied from main. The
unchanged Kalp opponent embeds its author's historical constants; Raj's new
bot embeds only Raj's existing training-prefix model. This does not reproduce
Kalp's pasted exact run, which used different fitted parameters and seeds.

## Change rationale

V3 forecast each derived product through its parents' current exchange prices.
V4 instead predicts decay of the total gap to the root-based expected settlement
formula. Quoting also uses that formula as its reference. Published random
settlement terms enter at their means for pricing; their shared covariance is
retained in portfolio optimization, including the closing phase.

Risk aversion .00001 (from .01), gross planned notional cap2million (from180000),
three coordinate sweeps plus discrete-lot refinement. Intraday shock covariance
weight .1; closing weight1. These larger exposures are intentional and can
produce much larger losses if the gap forecast fails. They are not a guarantee
of arbitrage or risk-free profit.

Flow subsidies scale with product tick volatility, comprising2/quantity plus
.35, multiplied by the competition controller. A300 initial budget and50% of
conservative apparent profit fund them; realised subsidies consume the budget.
Smart-customer charges remain; learned winning prices constrain spending.
This is a cumulative spending budget, not a hard realised loss bound.

No future observations, settlement shock draws or hidden customer limits are
visible to the bot. Runtime imports remain math/numpy/rfq.sdk only. The existing
contract suite is applied to V4. Its no-subsidy spread test explicitly disables
the initial budget; funded crossing RFQ quotes are intentional.

## Reproduction

From the repository root, using .venv-r4/bin/python:

```sh
.venv-r4/bin/python -m round4.benchmarks.fit_kalp_train
.venv-r4/bin/python -m unittest round4.tests.test_round4 -q
.venv-r4/bin/python -m round4.benchmarks.compare \
  --profiles round4/benchmarks/current_profiles.json --sessions 10 --seed 860000 \
  --output out/round4_research/current_comparison.json
.venv-r4/bin/python -m round4.benchmarks.report
```

Stress calls use --gap .25 /0, seeds830000 /840000 and3sessions per population.
Independent generator specs are independent_fit.json, independent_basis_walk.json
and independent_volatile.json; run with round4.sim.arena. The report retains
raw scalar outcomes, both point conventions, callback health and paired PnL
bootstrap intervals. Tiny stress samples cannot establish tail-loss safety.

The V4 work and cleanup are being committed at Raj's request. No push or official submission is implied. Do not rebuild
a frozen candidate and associate the changed source with old evidence.

Historical screen_profiles.json and independent_*.json retain the exact evaluated
three-bot rosters, including removed V3. They require its source from commit
3a651b2 to reproduce. current_profiles.json runs V4 against Kalp plus21 generated
rivals; its results must not be labeled as the earlier three-candidate comparison.
