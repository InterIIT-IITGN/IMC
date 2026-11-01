# Round 4 on Raj's branch

Rules supplied by Raj on **1 November 2026**: **50 RFQs per interval, 100
intervals per session, 100 sessions per round** (500,000 RFQs per evaluated round).
The supplied kit has 200 products and explicit smart/dumb/normal customer IDs.

Read [PLAN.md](PLAN.md), [DATA_POLICY.md](DATA_POLICY.md) and
[the frozen evaluation report](reports/RESULTS.md) before interpreting scores. Research files distinguish
short development replays, full-length fitted-model simulations, and actual
websocket integration. None is the official hidden competition.

Frozen candidate: **`round4/strategies/raj_r4_v3.py`**. Its default risk
aversion is .01, root trend weight is zero, and the training-shrunk flow
forecast receives a further .5 weight. It was chosen for the strongest
worst-scenario score across the two requested scoring conventions. See
`reports/freeze.json` for source/model/engine hashes and the exact selection
record. The balanced challenger uses risk .003, trend .25 and flow .5.
It is also materialized as `round4/strategies/raj_r4_balanced.py` so both
already-frozen profiles can be compared against the real 22-opponent field
in separate paired 23-seat runs. This is not a parameter change after testing.

In the completed 100-session fitted-model round, the cautious candidate earned
mean PnL 3867.66, while the balanced challenger earned 3487.03 and won combined
points under both scoring modes by capturing more customer flow. All four
variants lost money in the non-reverting-basis stress. These results support
keeping both profiles for the real rival comparison; they do not establish
either profile as universally best. The local submission copy
`round4/submission/3089_round4.py` matches the cautious candidate exactly.

## Environment

From this repository root:

```sh
uv venv --python 3.11 .venv-r4
uv pip install --python .venv-r4/bin/python -r requirements.txt
.venv-r4/bin/python -m unittest round4.tests.test_round4 -v
```

The initial Round 3 strategy remains unchanged. The Round 2 web dashboard does
not run this Round 4 engine; use the CLI below.

## Reproduce training and research

```sh
.venv-r4/bin/python -m round4.analysis.fit
.venv-r4/bin/python -m round4.analysis.build --name raj_r4_v3 \
  --trend-default 0 --risk-default .01 --flow-default .5
.venv-r4/bin/python -m round4.sim.arena \
  --spec round4/reports/long_screen_fit_spec.json \
  --output out/round4_research/reproduced_screen.json --jobs 4
```

`fit` can only load rows 0..1800. All forward labels remain inside the training
prefix. `model.json` contains embedded model constants; no submission reads it
at runtime. `build` generates a self-contained file. Do not rebuild a frozen
candidate and reuse its old validation manifest.

The old organiser runtime lacks rand() parsing. `round4.sim.exchange` is an
explicit local compatibility adapter, using the unchanged `rfq.engine.Engine`
for matching, fees, risk checkpoints and cash accounting. Each independent
uniform primitive is drawn once per session and is shared through its formula
descendants. Distinct primitives' independence is a local assumption, not an
independently verified organiser implementation detail.

## Shared arena

JSON specs list one real source file and explicit parameters per seat. Every
dealer plays in the same session. Seat order rotates; prices, RFQs and settlement
draws do not depend on the lineup. Both PDF squared scoring and linear scoring
over eligible teams are reported, alongside raw PnL, notional, RFQ fills, fees,
penalties, stops, rejected items and callback times.

`source: "synth"`, `intervals: 100`, `rfqs: 50`, `repeats: 100`, and
`starts: [0]` run one full-sized synthetic round. Scenarios:

- `fit`: training-fitted covariance, local basis reversion and causal type flow.
- `no_signal`: root directional/flow return signals removed; basis remains.
- `volatile`: twice the innovation and basis noise amplitude.
- `basis_walk`: the local basis stops reverting during the session; it still
  settles by the published formulas. This deliberately challenges the main
  intraday basis forecast.

The synthetic generator is intentionally simple and shares assumptions with
the candidate. It cannot establish real competition rank. In particular it does
not test arbitrary relation breaks, unknown live latency or a different hidden
customer process. The reserved holdout is not available through this CLI.

`source: "replay"` supports only `train` or `dev`. The development segment is
only 50 intervals. A 100-interval replay there is rejected instead of crossing
into holdout or freezing prices. Repeated settlement draws of the same four
short windows are **four price paths**, not 32 independent histories.
The reserved holdout itself has only 60 intervals, also shorter than one full
session. A later real-data holdout check must therefore be reported separately
as a short-window diagnostic, or use a larger untouched history.

## Later 22-opponent comparison

Pass exactly 22 supplied rival files to prepare a 23-seat full-sized manifest:

```sh
.venv-r4/bin/python -m round4.sim.prepare_field \
  path/to/rival01.py path/to/rival02.py ... path/to/rival22.py \
  --candidate round4/strategies/raj_r4_v3.py \
  --output out/round4_research/field23.json
.venv-r4/bin/python -m round4.sim.arena \
  --spec out/round4_research/field23.json \
  --output out/round4_research/field23_results.json --jobs 4
```

Replace the ellipsis with actual paths. The tool refuses missing/duplicate
paths, incorrect seat counts or changed source hashes. No rival filler bots
are invented. The fast arena supports `quote`, `hedge`, and
`on_customer_result`. It rejects bots with other optional callbacks instead
of silently ignoring their behavior; those need the full organiser runner or
a separately verified event-compatible harness.

## Integration through the organiser runner

The local adapter can generate a full-length synthetic session for the real
websocket runner. Set `RFQ_R4_SOURCE=synth RFQ_R4_INTERVALS=100`, then invoke
`r4/r4_demo.py --exchange round4.sim.exchange --intervals 100 --rfqs 50` with
the desired bot. For example:

```sh
RFQ_R4_SOURCE=synth RFQ_R4_INTERVALS=100 .venv-r4/bin/python r4/r4_demo.py \
  --exchange round4.sim.exchange --bot round4/strategies/raj_r4_v3.py \
  --intervals 100 --rfqs 50 --opponents 2 --seed 650000 \
  --output out/round4_research/websocket_v3_full
```

The two bundled example opponents are basic smoke-test bots;
winning against them says little about the real field.

Do not invoke the original whole-history replay while developing. See the
access audit in DATA_POLICY.md for the initial failed preflight and its fix.
