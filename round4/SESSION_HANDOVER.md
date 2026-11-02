# Raj Round 4 session handover

## V5 checkpoint (2 November 2026, afternoon; branch `raj_v4_final`)

- New bot `round4/strategies/raj_r4_v5.py` (frozen, sha256 `ab381ccf...`), built by `round4/v5/build.py` from training
  rows 0..1800 only. Strategy, data boundary and reproduction: `round4/v5/README.md`; plan `round4/v5/PLAN.md`;
  frozen validation on fresh seeds: `round4/v5/RESULTS.md` (V5 beats Harsh v1 and V4 in the team, stress and strong
  fields; fails Raj's non-reverting `basis_walk` cell: mean -0.9k, ineligible; per-session PnL sd 16-30k vs Harsh 2-6k).
- Finding: `kalp_r4_latest.py` == `raj_r4_v4.py` except the docstring (Kalp's final submission adopted V4).
- Tools: `round4/v5/run.py` (shared arena, both scores), `sweep.py` / `raj_sweep.py` (paired variants),
  `scenarios.py` (local-residual and stress generators), `test_v5.py` (11 contract tests), `validate.sh`.
- The official submission file `round4/submission/3089_round4.py` is unchanged (still V4).
- Next (requested by Raj): fresh analysis targeting high mean points with low sd, using Harsh's best bot as the base
  and adding V5's validated components; do not overfit (separate selection / validation seeds, broad generators).

Updated 2 November 2026, Asia/Kolkata. This is a project/session summary and
continuation guide, not a verbatim chat transcript. The full accumulated project
checkpoint history is in the repository root `context.md`. Current user requests
and actual source/results take precedence over historical assistant reports.

## Start here

- Work on `raj_r4`. Repository: https://github.com/InterIIT-IITGN/IMC.
- Raj is the user; intended GitHub account is `rajmodi8905`. Use Raj's existing
  Git author/committer identity; do not add AI coauthors. Verify identity before
  publishing. Native Git/gh worked when the connector lacked repository access.
- Current request explicitly authorizes committing and pushing all pending
  benchmark work and this session context. It does not authorize merging into
  main, replacing the official team submission or messaging teammates.
- The working strategy and local submission remain Raj V4. Latest evidence says
  Harsh's imported bot is stronger in these simulations. Do not claim Raj wins.
- No sessions remain running and no permission question is pending.

## Current source map

| Role | File | Source checkpoint |
|---|---|---|
| Raj V4 | `strategies/raj_r4_v4.py` | `3d7e4f1` |
| Local Raj submission copy | `submission/3089_round4.py` | Identical to V4 |
| Harsh latest tested | `strategies/harsh_r4_v1.py` | `r4_harsh` at `3075d13d2d3ff87f49f39ff180a119ca4028f534` |
| Kalp latest tested | `strategies/kalp_r4_latest.py` | final submission on `kalp_r4` at `2c78e657118a5ff58cc705c2c71b31b182a9b3e0` |
| Older Kalp reference | `strategies/kalp_r4_v2.py` | Earlier comparison baseline; different from latest |
| Current shared core/builder | `strategies/dealer_core.py`, `analysis/build.py` | Reproduce V4 |

Paths in this table are relative to `round4/`. Exact evaluated hashes and
constructor defaults are in `benchmarks/harsh_comparison/manifest.json` and
`constructor_defaults.json`. V4 SHA256 is
`e934ef2e52b2370cc34a6b562cf8ad83716c2d23d7c8d2827e7893357a3c6b9b`.

Raj explicitly requested removal of old R4 bots. V1/V2/V3/balanced/reference
sources were removed in `3d7e4f1`. They remain recoverable from `3a651b2`.
Historical reports and manifests intentionally retain their old paths/hashes.
Do not regenerate an old result using V4 under an old label. No old Raj bot was
restored for the latest comparison. Root `raj` stayed at the initial base.

## Rules, environment and data boundary

Raj supplied the confirmed settings: 50 RFQs/interval, 100 intervals/session,
100 sessions/round, 23 dealers. The kit has 200 products, 30 base factors and
30 primitive random settlement terms. Uniform primitive draws occur once per
session; inherited terms must share their draws/covariance. Public customer
labels distinguish smart, dumb and normal customers. Use live product specs.

Python 3.11.17 and numpy 2.3.5 were used, with websockets 16.0 for the real runner.
Runtime bots use math/numpy/rfq.sdk and read no external files. Local `.venv-r4`
is excluded from Git. From the repository root:

```sh
uv venv --python 3.11 .venv-r4
uv pip install --python .venv-r4/bin/python -r requirements.txt
.venv-r4/bin/python -m unittest round4.tests.test_round4 -v
```

Fixed zero-based price rows: train0..1800, embargo1801..1899,
development1900..2400, holdout2401..3000. RFQ intervals1..180 are training,
191..240 development,241..300 holdout. Bounded loaders allow only train/dev.
No holdout values/statistics/outcomes informed fitting or tuning. Read the
whole access audit in DATA_POLICY.md: an initial failed original-kit preflight
internally parsed the whole CSV, and a later Git whitespace check emitted CSV
rows because CRLF endings were flagged. These were not training/evaluation;
do not claim the suffix was literally never opened. Kit bytes were preserved.

Dev contains only50intervals and holdout60; neither supports a full100interval
session. Do not extend a replay into holdout, concatenate, repeat or freeze
prices and call it independent full-session evidence. Full-length evaluations
here use explicitly labelled training-fitted synthetic generators.

The inherited organiser parser lacks rand() support. Our explicit
`sim/exchange.py` adapter uses the unchanged organiser Engine with random
settlement. This is not evidence that the unseen organiser runtime matches
all local stochastic assumptions. The separate Kalp-compatible `sim/r4sim.py`
has whole-history replay disabled and training-only RFQ statistics.
`benchmarks/fit_kalp_train.py` generated its parameters from the training prefix;
upstream full-history synth_params.json was not imported. Harsh-branch and local
training prefixes were compared and all1801price rows match.

## Work history and previous evidence

1. Started from origin/main `f5e9378`, created exact `raj` branch, later created
   `raj_r4` at Raj's request. Initial unrelated untracked data/output was preserved
   under ignored out/; do not publish unrelated old files or local environments.
2. Researched factor-based inventory control, informed flow and RFQ pricing.
   Initial plan/source explanations remain in PLAN.md/STRATEGY.md, now clearly
   marked historical. R3's fourth-place result motivated balancing all metrics.
3. V3 cautious/balanced profiles were frozen and tested. Cautious mean PnL3867.66
   over100 fitted sessions; balanced won combined points. Non-reverting basis
   broke every variant. Reports under reports/ retain this evidence.
4. V3 completed a real100interval WebSocket integration: PnL4755.58,3854fills,
   zero penalties/rejections/late messages against2basic demo rivals. This is
   V3 evidence, not V4/Harsh live integration evidence.
5. Kalp's review exposed our small flow budget and weak gap exploitation. V4
   changed to total root-formula gaps, formula-based quotes, larger funded
   volatility-scaled subsidies, risk.00001 and gross planned notional2million.
   Shared shock covariance and executable-lot optimization remain. V4 beat old
   Kalp v2 in30 main development-validation sessions, but lost more in
   non-reverting basis (-35425.68 versus old Kalp-19217.17). V4 was frozen before
   validation; no post-validation tuning. Evidence is benchmarks/RESULTS.md.
6. V4 and old-bot cleanup committed/pushed as `3d7e4f1`. Fifteen current contract
   tests pass. The earlier28-test count included duplicated V3/V4 coverage.
   Builder output and submission copy match V4 exactly. V4 organiser preflight
   passed with99 warnings about intentionally money-losing quote/trade choices;
   no new full WebSocket session for V4 was run.
7. Latest request fetched Harsh and latest Kalp, copied sources unchanged, and
   completed the shared comparisons below. No tuning or submission changes.

## Latest completed three-team comparison

Read `benchmarks/harsh_comparison/RESULTS.md`, `results.json`, `summary.json`,
`manifest.json` and README.md for full numbers, provenance and commands.
Main run: 100sessions each competitive/volwar/hogwar,100intervals x50RFQs,
3actual bots plus20generated rivals, rotating seats, rival side-income scale200.
Seeds910000..910099 are reused across populations:100distinct base paths,
not300independent price histories. The rival populations are assumptions.

Population averages:

| Bot | Mean PnL/session | Notional/session | Orders/session | Observed linear | Squared |
|---|---:|---:|---:|---:|---:|
| Harsh V1 | 133578.48 | 13.43m | 2940.8 | 2000.00 | 2000.00 |
| Kalp latest | 69831.53 | 10.06m | 823.8 | 1857.45 | 1762.13 |
| Raj V4 | 69741.19 | 10.23m | 837.6 | 1851.01 | 1735.03 |

Harsh ranked first in PnL, notional and orders in every main population.
All3actual bots were positive in every main session. Raj/Kalp paired PnL
bootstrap intervals include zero in every population; no meaningful PnL
advantage for either was established. Bootstrap intervals are conditional on
these models/rosters and do not establish live rank.

Independent Raj generator: all3bots together,5sessions each fit/basis_walk/
volatile, without filler rivals. Mean PnL (Raj/Harsh/Kalp):
- Fit:58030.95 /112120.27 /58760.83.
- Basis walk:-51107.90 /10511.04 /-25365.48. Harsh lost2of5; Raj/Kalp5of5.
- Volatile:133662.01 /278604.90 /133262.20.

Across315shared session runs for the actual team bots: no stops, rejected
orders/trades or penalties; maximum callback352.37ms versus1000ms limit.
Source/model/harness hashes matched after evaluation. These are simulator
checks, not a live organiser competition or full latency qualification.

## Scoring correction

New evidence from upstream eval/points/official_points.py distinguishes:
- Observed linear: all teams get PnL rank points, including negative-PnL teams.
  Customer rankings contain all positive-PnL teams, including zero-customer
  teams, with positive-team count as denominator.
- PDF squared: positive average PnL gates every component; customer rankings
  also require a trade; denominator is total teams.

The old eligible-only linear approximation in sim/arena.py differs from the
observed formula. Do not silently relabel old results. The latest report
computes observed linear and squared, retaining legacy linear in JSON. Explicit
negative-PnL/zero-customer examples were checked against expected points.

## Published artifacts and reproduction

Latest full raw results are committed as gzip JSON with logs under
`benchmarks/harsh_comparison/raw_results/`. raw_manifest.json records original
and compressed hashes. This includes all300main sessions and15independent
sessions, not only aggregates. Local originals remain under ignored out/.
To regenerate on a fresh checkout without rerunning the arena:

```sh
.venv-r4/bin/python -m round4.benchmarks.harsh_comparison.report --archived
```

The README in that folder has exact commands to rerun simulations. Previous
V4 evidence is already committed under benchmarks/results.json; its raw local
outputs are under out/round4_research. Historical V3 reports are under reports/.

## Unresolved work / sensible continuation

Harsh is currently the strongest tested candidate. Before another tuning cycle,
inspect his clearing-price learning, cash-per-order subsidy, allocator, basis
opportunity guard and integer inventory book against Raj's implementation.
Use ablations to attribute gains; the current results alone do not prove which
component causes the advantage. Keep evaluation seeds separate from selection.

No live results or actual22external rival submissions exist here. No guarantee
of live profitability/rank is justified. Larger unseen risks, different customer
behavior and broken price relations remain possible. Preserve the holdout.
The official team submission decision/merge into main remains unresolved; this
handover does not authorize either. Current task only publishes branch evidence.
