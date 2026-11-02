# Round 4 data boundary, fixed before numerical inspection

Created 2026-10-31. Supplied archive: `drive-download-20261031T165822Z-1-001.zip`.
The archive contains the public Round 4 history and kit, not a separately named
holdout. Header/row-count inspection found 3001 prices and 15000 RFQs.

Zero-based price rows (CSV header excluded):

| Use | Price rows inclusive | RFQ history intervals |
| --- | --- | --- |
| Parameter fitting | 0–1800 | 1–180 |
| Embargo, not fitted/evaluated | 1801–1899 | 181–190 |
| Development, model/parameter selection | 1900–2400 | 191–240 |
| Reserved holdout, no statistics/results used | 2401–3000 | 241–300 |

Development is not final out-of-sample evidence. Full sessions must fit inside
their split including the final hedge ticks. A sample whose forecast label
crosses a split endpoint is excluded. Fitting never opens the development or
holdout suffix; the only loader modes are `train` and `dev`.

Raj's Nov1 details specify 100 intervals per session. Neither the 50-interval
development segment nor the 60-interval reserved holdout can supply a full
session. Do not concatenate them, repeat them or pad them with frozen prices
and call that independent full-session evidence. Full-length work uses an
explicit fitted synthetic generator; a later holdout check must be labeled a
short-window diagnostic unless a larger untouched history is supplied.

Existing `demo/*holdout*`, `demo/example_test_data.csv`, R1 result sessions and
previous synthetic validation seeds are excluded. The old untracked demo test
file was moved unopened to `out/preserved_before_raj_20261031/demo/` to avoid a
checkout collision. Old untracked arena outputs remain untouched.

Only published formulas/specifications/customer labels may be compiled in full.
Those are rules, not observed future price data. A simulator may draw hidden
settlement shocks; no bot gets those draws, customer limits, or future prices.

Before the later 23-seat evaluation: freeze source hashes, parameters, rival
roster and scoring modes. Use new synthetic paths/fields and, if requested,
the sealed suffix once. Do not retune after opening it and call it independent.

## Access audit

The first attempt to run the unmodified organiser `r4_demo.py --check-only`
failed on rand(). Code review afterwards established that its inherited
ReplayPrices.from_csv had internally parsed the full price file before parsing
the rules and failing. No holdout values, statistics, plots, fit results or bot
outcomes were displayed or consumed in development. This was a whole-file
preflight access, so do not describe the suffix as literally never opened.
All fitting and evaluation results use the bounded train/dev loaders. The
local compatibility config now uses those loaders even when invoked by the
organiser runner. A sentinel-stream unit test checks the training read boundary.

During the user-authorized commit on 2026-11-01, `git diff --cached --check`
scanned the staged CSVs and emitted data lines because their original CRLF
endings were flagged as whitespace. This packaging check occurred after all
model and strategy freezes and evaluations; no values from it were used for
training, tuning or performance analysis. The original kit bytes are preserved;
the subsequent whitespace check treats carriage returns as line endings.

## Subsequent Kalp comparison

Upstream main45acefe's simulator fitter uses the full history. Its fitted
synth_params.json was not imported. The comparison adapter refits all price
parameters on rows0..1800 and RFQ frequencies on intervals1..180, and disables
whole-history replay. The fixed Kalp opponent retains its externally fitted
constants solely as an opponent; V4 embeds Raj's original training-only model.
The V4 development screen and later frozen validation use distinct synthetic
seeds. Previous V3 evidence motivated this new development cycle and is not
independent validation of V4.

## Access audit, V5 session (2 November 2026)

Before this session had read the data policy, it ran the organiser's original `r4/r4_demo.py --check-only` twice on
`main` (once with the kit rules, failing on rand(), and once with a copy of the rules where each rand() is replaced by
its mean). The kit's `ReplayPrices.from_csv` parses the whole price file internally, as in the earlier audit
entry. The only values displayed were the pre-flight's sample-quote warnings at start row 0 (training rows). Nothing
from that run was used for fitting, tuning or evaluation. All V5 work afterwards reads data only through
`round4.analysis.data` (`train` rows 0..1800 for every fitted number in `round4/v5/local_params.json` and the
`raj_r4_v5.py` MODEL; no `dev` or holdout rows) and evaluates only on train-fitted synthetic generators
(`round4/v5/scenarios.py`). The V5 pre-flight uses the bounded `round4.sim.exchange` adapter.
