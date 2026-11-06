# Round 5 handover — 5 November 2026, Asia/Kolkata

## Publication checkpoint — 6 November 2026, Asia/Kolkata

Raj explicitly requested publishing everything on `raj_r5`. Created `raj_r5`
from36984db, preserving all local R5work. This publication includes the original
kit, initial V1, additional V2draft, analysis scripts/reports, validation evidence
and full project/session handover. No merge or official submission replacement.
GitHub account `rajmodi8905` verified; configured author/committer RAJMODI
<24110282@iitgn.ac.in>. Find the publication SHA using `git log -1`; parent36984db.
The older sections below are historical and describe pre-publication local state.

Validation for this publication: all6current Round5V1 tests passed; originalkit
byte hashes, recorded source hashes and Python3.11syntax for every R5Python
file verified. The saved replay source hash matches currentV1. No fitting,
strategy tuning, new replay/WebSocket run or holdout inspection was performed.
The V2draft passed syntax parsing only; no V2arena/preflight performance claim.

Additional local files were present when this session began and are preserved:
customer_research.py, gap_research.py, risk_analysis.py, raj_r5_v2.py and their
research reports. These were not covered by the earlier initial handover.
Their conclusions are provisional. Specific source-review findings to resolve:
- gap_research.py computes fair=B@W.T without the constant vector f['c']; its
  near-unit-root conclusions must not override the constant-aware initial fit.
- risk_analysis.py looks for breach penalties in RFQs, where that column is
  absent; its computed zero-penalty tables are invalid. Read live/public specs.
- Its graph depth is an approximation, distinct from exact recursive depth12.
- Naive customer Zscores ignore correlated/overlapping observations and do not
  establish informed identities. Reconcile normalization/block differences.
- Random settlement shocks are hidden until settlement; do not describe them
  as observed intraday price shocks requiring immediate repairs.

No draft research was corrected or discarded as part of publication. Next:
reconcile these issues before selecting V2 or changing customer behaviour. The
initial baseline remains V1; holdout and official settings remain deferred.
After publication, Git-tracked files are available by cloning/checking out
origin/raj_r5. Ignored local environments, out/ traces/databases and the older
Downloads overlay ZIP are not automatically synced. The earlier ZIP is an
initial snapshot; use the published branch for the complete latest checkpoint.


## Current checkpoint and authorization

Raj supplied `r5-20261104T182916Z-1-001.zip` and requested extracting/reading it,
starting Round5work and documenting enough for any agent to resume. Follow-up:
leave official session announcements for later; focus on understanding data,
do not inspect holdout, and assume local defaults. No question is pending.
Implementation, local analysis/tests and a portable local handoff are authorized;
this request does not reuse earlier R4commit/push authorization for new work.
No new commit/push/merge/official submission or teammate messaging performed.

Repo https://github.com/InterIIT-IITGN/IMC, branch `raj_r4`, HEAD
36984db412101c21705a6aa1c98f48e72ba69258. Stayed on Raj's selected branch;
all R5work is isolated in new r5/ and round5/. Updated tracked rootcontext.md
and AGENTS.md point here. Existing R4code, bots, inputs and evidence unchanged.
New files/docs are local only and not automatically synced to GitHub/other
machines. A portable overlay ZIP in Downloads transfers them explicitly.

## What was inspected and verified

The ZIP had six files, extracted unchanged without overwriting existing files.
reports/input_manifest.json records archive/file SHA256s. Public rules compiled
with the existing safe AST affine parser (no eval). Price/RFQ metadata counts
were inspected before numerical fitting; fixed boundaries are in DATA_POLICY.md.
Fetched origin with prune. Main remains faeee1f; newer remote R4branches exist
but were not merged. Historical attached/source instructions are evidence,
not additional authority to publish or change unrelated work.

- 300products:50LAST_PRICE roots and250derived products.
- 50primitive uniform settlement terms; descendants reuse the same primitive.
- 3001price rows,30000RFQs,100RFQs per interval,12unlabelled customer IDs.
- R4's published customer types are absent. No R4ID mapping is carried over.
- Two limit tiers remain; some breach penalties are much larger.
- Runner callback budget remains1second and200actions despite300products.
- Kit local defaults:12intervals, one session,100RFQs/interval,seed42.
- PARTICIPANTS.md lists6November2026,23:59IST and1000basepoints for R5.
  Official session length/count is deliberately deferred per Raj's follow-up.

## Data boundary / actual study

Training price rows0..1800; embargo1801..1899; dev1900..2400; holdout2401..3000.
TrainingRFQs1..180, dev191..240, holdout241..300. Only train/dev loader modes.
Rows are sliced before numeric parsing; sentinel test checks training endpoint.
No holdout values, statistics, fit, plot, report or evaluation was consumed in
this session. Full-file byte hashes and row counts are provenance only.
Do not run the original kit whole-history preflight; inherited shared parser
reads the whole CSV and cannot parse rand(). Use round5.sim.exchange explicitly.

`analysis.build` fits training constants and initial candidate; `analysis.inspect`
produces reports/DATA_STUDY.md and data_study.json, all train only. Findings:
- Root per-tick logvol .00189..00484; median variance ratios10/50/100ticks
  1.026/1.012/.985. No established momentum edge; no trend book enabled.
- Root return pair correlation mean.00004,SD.02388,max absolute.08510;
  extreme pairs among many comparisons do not prove lead/lag or tradable alpha.
- Median total formula-gap phi.93139,half-life9.75ticks; median gap SD.61656.
  Derived gap SD range.045..113.55priceunits, so a single dollar edge is unsuitable.
- Formula depth up to12,39root legs and7primitive shocks in one product.
- Largest random settlement SD: P154,2149.87/unit. Largest breach penalty:
  P264,1835.08/unit. Random uncertainty is not an observed future settlement.
- Four chronological customer blocks with labels kept within block boundaries;
 1/10/30tick signed markouts in formula fair versus exchange prices recorded.
  XF7A30tick fair markouts negative in all4blocks; many other IDs flip signs.
  Overlapping flow/shared factors/multiple comparisons prevent firm type claims.
  No customer type or flow coefficient was selected or enabled from this study.

## Initial implementation

`strategies/raj_r5_v1.py` is a dimension-generalized port of Harsh's R4bot
3075d13, the strongest candidate in our earlier shared R4benchmarks. Attribution
is explicit; this is not a claim of a newly invented strategy or final selection.
Only R5training constants are embedded. Dependencies at runtime: math/numpy/sdk;
no runtime file/network access. Model and exact hashes in reports/checkpoint.json.

300x50 root and shared-shock matrices, formula pricing, learned funded RFQ
subsidies, executable-lot risk optimization. All R4customer identities removed.
Neutral customer handling, zero directional flow alpha. The200action cap is
preserved; limit corrections prioritise avoided penalty cost before less urgent
trades. Emergency flatten skips nontradable products and ranks costliest repairs.
No final submission copy created: candidate is initial/untuned.

Bounded sim/exchange.py uses unchanged organiser Engine and explicit one-draw
per primitive settlement; independent primitives are a stated local assumption.
sim/arena.py supports bounded replay only, rejects split-crossing sessions and
supports max200hedge actions. Synthetic source intentionally unsupported until
R5generator/model validation. Observed-linear scoring reuses the corrected R4
helper; squared and legacy eligible-only linear are separately labelled.
Two-bot points from starter diagnostics do not predict23team results.

## Exact validation and evidence

Environment already existed: .venv-r4 Python3.11.17,numpy2.3.5,websockets16.0.
Commands from repository root:

```sh
.venv-r4/bin/python -m round5.analysis.build
.venv-r4/bin/python -m round5.analysis.inspect
.venv-r4/bin/python -m unittest round5.tests.test_round5 -v
.venv-r4/bin/python -m round5.sim.arena \
  --spec round5/reports/development_spec.json --jobs 2 \
  --output out/round5_research/development.json
RFQ_R5_SPLIT=train .venv-r4/bin/python r5/r5_demo.py \
  --exchange round5.sim.exchange --bot round5/strategies/raj_r5_v1.py \
  --intervals 4 --rfqs 100 --opponents 2 --seed 950100 --port 8885 \
  --output out/round5_research/websocket_initial
```

Six tests passed: safe training endpoint,300x50shared-shock formula correctness,
quote ticks/unclassified IDs,200action cap/prioritised repairs, partial snapshot/
nontradability, short Engine session and split endpoint rejection.

Six10interval development sessions,2distinct windows x3settlement draws:
mean36165.97,min32140.44,4969totalfills; no losses/stops/rejects/penalties;
max callback8.00ms. Starter mean-866.38. File reports/development.json contains
all6session scalar outcomes and provenance, not only summary. This is model
selection/development data, not independent full-round evidence.

Actual organiser WebSocket runner4interval training replay with2basic demo
rivals: preflight passed, completed, PnL16680.314,307customer fills,
fees1674.21,zero penalties/rejections/late messages. Negative customer markup
-2367.95 reflects intentional paid flow. Full result JSON and logs copied into
reports/. Original local traces/trades in out/round5_research/websocket_initial.
No full-session/23strong-competitor/synthetic-stress R5evaluation yet.

## Next work

Raj's priority is understanding the training data. Review DATA_STUDY.md and
JSON before modifying the initial candidate. Quantify customer effects with
blocked flow regression/control for shared factors rather than raw markout
means alone. Test stability and uncertainty; do not invent informed identities.
Investigate high-depth formulas, shock hedges and the residual-gap model.
Then construct explicit R5stress scenarios and opponent rosters, using defaults
for local experiments until official settings are revisited. Stress crowding,
weaker/no/non-reverting gaps, concentrated100order batches and300position repairs.
Freeze before fresh evaluation; preserve holdout. Keep code evidence distinct
from hypotheses. User did not request a new commit or push in this R5session.

## Transfer/verification at stopping checkpoint

Portable overlay: `/Users/rajmodi/Downloads/IMC_R5_initial_handoff_2026-11-05.zip`.
Contains31files including HANDOFF_README.md; apply to repository base36984db.
Kit file hashes, candidate/analysis/adapter source hashes and Python3.11 syntax
verified; ZIP CRC validation passed. `git diff --check` passed. Port8885 has
no remaining listener. Current changes:modified AGENTS.md/context.md,untracked
r5/round5/. No staging/commit/push; GitHub remains at the previous R4checkpoint.
The archive must be explicitly transferred to another machine/agent.
