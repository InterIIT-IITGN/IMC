# Round 5 initial checkpoint

Read [SESSION_HANDOVER.md](SESSION_HANDOVER.md), [PLAN.md](PLAN.md) and
[DATA_POLICY.md](DATA_POLICY.md) before continuing. Kit files are unchanged in
`r5/`. Current initial bot is `round5/strategies/raj_r5_v1.py`, a port of Harsh's
R4 architecture at3075d13 using R5training-only constants. It is not a selected
final submission. Current work is on Raj's `raj_r5` branch, published at his request.

R5 has300products/50roots/50shared primitive shocks and100RFQs/interval.
Customer types are not given. Session length/count remain unconfirmed; generic
repo guide gives6November2026,23:59IST deadline. Callback200action/1second caps
still apply. No stale R4customer labels or fixed200product/30factor arrays.

## Actual validation

- Six contract tests pass, including sentinel training read boundary,300x50
  exposure/shared-shock correctness, tick validity, nontradability,200action
  cap and prioritised penalty repairs, and engine/split endpoint checks.
- Six10interval development replays:2distinct windows x3settlement draws.
  MeanPnL36165.97, minimum32140.44,4969total customer fills; zero stops,
  rejects and penalties. Largest measured callback8.00ms. Starter mean-866.38.
- Actual WebSocket runner:4interval training replay,seed950100,2basic demo
  rivals. PnL16680.314,307fills,fees1674.21,zero penalties/rejections/late
  messages; preflight passed. Short integration, not full-session validation.
- No numerical holdout inspection, fitting or evaluation. All numeric model
  constants come from price rows0..1800; customer labels remain neutral.

Results: reports/training.json, development.json, websocket_results.json and
logs. Observed-linear scoring uses the corrected R4report helper; squared and
legacy eligible-only linear are also retained with distinct names. Only2bots
play the short arena, so its points do not predict23-team standings.

## Commands from repository root

Use the existing Python3.11 `.venv-r4` with numpy2.3.5/websockets16.0.

```sh
.venv-r4/bin/python -m round5.analysis.build
.venv-r4/bin/python -m unittest round5.tests.test_round5 -v
.venv-r4/bin/python -m round5.sim.arena \
  --spec round5/reports/development_spec.json --jobs 2 \
  --output out/round5_research/development.json
RFQ_R5_SPLIT=train .venv-r4/bin/python r5/r5_demo.py \
  --exchange round5.sim.exchange --bot round5/strategies/raj_r5_v1.py \
  --intervals 4 --rfqs 100 --opponents 2 --seed 950100 --port 8885 \
  --output out/round5_research/websocket_initial
```

Do not invoke the kit's original whole-history configuration for preflight;
it uses the inherited whole-file parser. Always select the bounded adapter.
R5arena currently supports bounded replay only; its explicit failure on an
unsupported synthetic source is intentional until an R5generator is validated.
Current contract tests reuse the safe affine compiler and corrected linear
scorer from existing round4modules; start from repository base36984db or newer.
These local changes are not automatically synced to GitHub or other machines.

User steering on5November: leave competition announcements for later; focus on
understanding training data and use kit defaults. Verified CLI defaults:
12intervals, one session, seed42; R5wrapper overrides RFQcount to100. These
are local demo defaults, not a confirmed official evaluation format. The data
study is reports/DATA_STUDY.md and data_study.json. No customer types enabled.

## Publication and draft research status (6 November)

All local R5files are included on raj_r5, including additional research and a
V2draft. V1 is the initial validated baseline; V2 has syntax validation only.
Read the latest SESSION_HANDOVER publication checkpoint for known research
issues (missing constant in gap study, invalid RFQ-based penalty extraction,
approximate depth and naive customer significance). These draft reports must
be reconciled before they drive strategy selection. The original kit and
evaluated sources are preserved. No official submission has been made.
