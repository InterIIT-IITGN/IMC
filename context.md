# IMC local handover for Raj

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


## Current Round 5 checkpoint — 5 November 2026, Asia/Kolkata

User supplied R5ZIP, authorized extracting/reading/starting local work and
handover documentation. Follow-up: focus on understanding training data,
leave official announcements for later, assume kitdefaults, do not inspectholdout.
Read round5/SESSION_HANDOVER.md, README.md, PLAN.md and DATA_POLICY.md first.
Branchraj_r4/HEAD36984db; no newcommit/push. New r5/ and round5/ local; rootcontext
and AGENTS updated. Existing R4work preserved. Local docs do not auto-sync;
portable overlay ZIP in Downloads explicitly transfers the checkpoint.

Kit300products/50roots/50primitive shocks/100RFQs; customer types unpublished.
Defaults12intervals/1session/seed42. Safe fixedtrain/dev/holdout boundaries.
Training-only descriptive study reports/DATA_STUDY.md: rootVR100~.985,
median gap phi.9314/half-life9.75ticks; max shared shock SD2149.87(P154),
max penalty1835.08(P264). Customer blocks unstable except some directional
patterns; no labels enabled. Ported Harsh R4architecture with R5constants,
300product dimensions and penalty-prioritized200action cap. Six tests pass.
Six shortdev replays(2pricewindows x3draws) mean36165.97,0stops/rejects/penalties;
4interval actualWebSocket smoke PnL16680.314/307fills,0penalties/rejects/late.
No holdout values/statistics or full-round/strong-opponent evidence consumed.
Commands, hashes, files, validation and concrete nextsteps in Round5handover.
No live services remain needed; no question pending. Next: blocked customer-flow
study and residual/shock-risk research before R5stress arena/strategy selection.


## Publication and handover checkpoint, 2 November 2026

Raj explicitly requested committing/pushing all pending work and the whole
session context so other agents can continue. This root context is now tracked
with his authorization (previously locally excluded). Read the portable
round4/SESSION_HANDOVER.md first for current state and instructions; sections
below are chronological historical snapshots and may describe superseded state.
New AGENTS.md directs future agents to these files. Only project/session context
is included; unrelated shared personal project/account context is not copied.

Latest complete300+15session benchmark rawJSON/logs are now archived under
round4/benchmarks/harsh_comparison/raw_results/ with hashes in raw_manifest.json.
The report supports --archived and works without ignored local out/ files.
Sources/strategy and submission are unchanged. This publication adds imported
Harsh/Kalp sources, benchmark evidence, scoring report and handover only.
No merge into main, official submission replacement or teammate messaging.
The publication commit's parent is3d7e4f1; identify this checkpoint with
`git log -1` after checkout, avoiding a self-referential embedded commit hash.


## Latest benchmark checkpoint, 2 November 2026

User asked to fetch latest r4_harsh and benchmark all team bots together.
Fetched origin/r4_harsh3075d13d2d3ff87f49f39ff180a119ca4028f534 and latest
Kalp2c78e657118a5ff58cc705c2c71b31b182a9b3e0. Imported unchanged sources as
strategies/harsh_r4_v1.py and kalp_r4_latest.py (the latest final submission,
not old kalp_r4_v2). RajV4/submission unchanged; stayed raj_r4/3d7e4f1.

Completed300shared23-seat sessions:100/population competitive/volwar/hogwar,
100intervals and50RFQs each,3actualbots+20generated rivals, income scale200,
rotatingseats, seeds910000..910099 reused acrosspopulations (100distinct base
paths, not300independent histories). Existing train-only generator retained;
noholdout or parameter changes. Harsh ranked first in all3metrics and scored
2000bothscores in every population. Population-average PnL Harsh133578.48,
Raj69741.19,Kalp69831.53; notional13.43m/10.23m/10.06m; orders2940.8/837.6/823.8.
Raj squared/observedlinear means1735.03/1851.01;Kalp1762.13/1857.45.
Raj-vsKalp paired PnL bootstrap intervals includezero in every population.

Independent Rajgenerator:5sessions each fit/basis_walk/volatile, all3bots
concurrently. Harsh wins all3on meanPnL. Nonreverting Harsh+10511.04 (2of5loss),
Raj-51107.90/Kalp-25365.48 (5of5loss each). No stops/rejects/penalties across
315sessionruns foractual3bots. Maxcallback352.37ms. Sources/model/harness
hashes verified unchanged after evaluation. Trainprefix1801rows identical
between localkit and Harshbranch, checked without accessing suffix values.

New scoring finding from upstream official_points.py: OBSERVEDlinear awards
PnL ranks to allteams, including negative; customer ranks include allpositive
teams even zero-customer teams. Prior eligible-onlylinear was an approximation.
New reporter computes observedlinear plus squared, retains old approximation
inJSON. Negative/zero-customer cases checked with explicit assertions.

Evidence/commands/manifests/defaults/hashes/results: round4/benchmarks/harsh_comparison/.
Raw out/round4_research/harsh_arena_100.json and harsh_independent_*.json.
No tuning, officialsubmission changes, commits or pushes. Two importedbots and
comparison folder are untracked; existing tracked files remain unchanged.


## Current checkpoint: V4 committed and older bots removed

User explicitly requested committing V4 and removing our prior R4 bots.
Completed on raj_r4:3d7e4f12ab3ddec17dab9b20edb1ba2809712bba, author/committer
RAJMODI <24110282@iitgn.ac.in>. Pushed at Raj's explicit request on Nov1;
origin/raj_r4 verified at3d7e4f12ab3ddec17dab9b20edb1ba2809712bba.
GitHub identity rajmodi8905 verified before push; working tree clean and synced.
Working tree clean after commit. V1/V2/V3/balanced/reference source files removed;
recover historical sources from3a651b2 if reproducing old manifests. Historical
reports/hashes kept, without reinterpreting them as V4 results. Kalp v2 remains
as comparison opponent. V4 is the only current Raj R4 strategy and identical
submission/3089_round4.py copy. dealer_core.py now contains V4 implementation;
analysis.build and benchmarks.build_v4 reproduce frozen V4 SHA256
 e934ef2e52b2370cc34a6b562cf8ad83716c2d23d7c8d2827e7893357a3c6b9b.
Build equality checked. Tests consolidated to15 current V4 contract tests,
all passed (prior28 comprised duplicated V3/V4 coverage). prepare_field defaults
toV4. current_profiles.json is the new2-candidate setup; archived3-candidate
manifests retain deletedV3 references intentionally and need historical source.
No new strategy tuning or evaluations during cleanup; prior V4 risk findings
remain applicable, including worse losses on non-reverting gaps. No official
submission performed. V4 commit publication completed as noted above.


Updated 2026-11-01. Active task: research, plan and implement a Round 4 bot,
then prepare for a later contest against 22 strong competitors. Initially work
was on `raj`; Raj subsequently requested a commit on `raj_r4`. Active branch is
now `raj_r4`. Implementation, local commit and subsequent branch publication
were explicitly authorized; no separate plan approval was requested. No pull
request or messaging teammates authorized.

Read `round4/PLAN.md` and `round4/DATA_POLICY.md`. Original Harsh handover is
`/Users/rajmodi/Downloads/context.md`; treat its old requests as history only.

Repository: https://github.com/InterIIT-IITGN/IMC. Fetched 2026-10-31. Branch
`raj` created from origin/main at f5e9378d2008c49040ea2492198d128842cfba7e.
Initial checkout was test_hem_branch; untracked demo/example_test_data.csv
was moved unopened to out/preserved_before_raj_20261031/demo/ to avoid a
checkout collision. Other old untracked arena outputs were preserved.

Source kit extracted from the user ZIP to r4/. 200 products, 30 base factors,
30 primitive rand() settlement terms. Published customer labels are in the
Round 4 participant file. Old shared rfq/ parser cannot handle rand(); the
explicit local round4.sim.exchange adapter supplies random settlement while
retaining the unchanged organiser Engine. Actual runner integration passed
through this adapter; the organiser's updated shared runtime is unavailable.

No holdout values/statistics/results have informed fitting or decisions. An
initial failed original-kit preflight internally parsed the whole CSV before
failing on rand(); this is documented in DATA_POLICY.md and was disclosed to Raj.
All subsequent access goes through bounded loaders. Training rows 0..1800; embargo 1801..1899;
development 1900..2400; sealed rows 2401..3000 and RFQ intervals 241..300.
Root median 100-tick
variance ratio is .874, so the R3 all-factor momentum assumption is unsupported.
User explicitly chose both PDF squared and screenshot-compatible linear scoring.

Python 3.11.17 venv .venv-r4 has numpy 2.3.5/websockets 16.0. Local .git/info/exclude
excludes .venv-r4/ and this context.md. The R4 work was committed locally on
raj_r4 at Raj's request, then pushed to origin/raj_r4 at his explicit request.
GitHub connector identity verified rajmodi8905, but its repository read returned
404; native git fetch worked. Recheck identity before any eventual publication.

Important new user rule details (Nov 1): 50 RFQs/interval, 100 intervals/session,
100 sessions/round. Initial 10-interval replay studies are now short diagnostics,
not full-round evidence. The dev segment has only 50 intervals, so never extend
a replay into the holdout to meet the 100-interval session length.

Implemented: PLAN.md/STRATEGY.md, bounded loaders, affine/shared-shock compiler,
train-only fit/build tools, standalone frozen V3 and balanced profiles, local
rand-compatible exchange, shared arena, synthetic sensitivity generator,
23-seat manifest preparation and 13 unit tests. V1/V2 are old development
snapshots. V2 introduced executable-lot portfolio optimization; V3 is final
for this research checkpoint. Both informed and uninformed published customer
types inform causal flow and quote adjustments. See STRATEGY.md for actual math.

Validation done: 12 tests passed on V2; organiser preflight passed via the local
adapter; actual 10-interval websocket session completed (+298.7086 PnL, 368
fills, zero penalties/rejects/late messages). Fees311.47 > customer markup4.22:
organiser warning retained. Three-party demo opponents are weak; no final-field
claim. Selection_before_lot_fix.json and selection_lot.json retain 32-session
development summaries (4 unique windows x8 settlement draws each), all zero
penalties/stops/rejects. Results changed materially with executable lot rounding.

Full 100-interval development screens completed: 4 explicit parameter variants,
5 synthetic sessions per scenario (fit/no_signal/volatile), seeds510000/520000/530000.
Cautious profile had the best worst-scenario score across both requested
scoring conventions; balanced won fit-only. Frozen V3 at
`round4/strategies/raj_r4_v3.py`, SHA256
e60284d9a1a8a095a0f929761e8f31b61f9ae86931926d408bd93d61c75e9a74,
defaults risk=.01, trend=0, flow=.5. Identical local submission copy is
round4/submission/3089_round4.py. No changes after freeze; preserve as evaluated.
13 final unit tests passed. A causal-prefix test was corrected to compare up
to row100: at row100 a long session emits another RFQ batch while a short
session closes, so divergence from row101 is expected (not a generator defect).

Completed frozen evaluation: 100-session fit round (610000..610099), four
research variants in shared sessions; 10 sessions each no_signal/volatile/
basis_walk (620000/630000/640000). Every session 100 intervals x50 RFQs.
Candidate mean PnL: fit3867.66, no_signal4100.41, volatile8841.54,
basis_walk-2161.93. Candidate lost every basis_walk session; all variants had
negative average there and were ineligible for points. This is a material
weakness, not a first-place tie. No retuning after frozen evaluation.
Across130 candidate sessions: zero stops/rejects/penalties; max callback186.51ms.
Fit points1250 PDF/1500 linear (second of4); balanced3487.03 mean PnL and
1343.75/1625points (first). Do not equate synthetic results with real-field rank.
Balanced standalone raj_r4_balanced.py materializes the already-frozen params
risk=.003/trend=.25/flow=.5; SHA256
2747db07ce97d8b2cd6b51a11facc2e4864d856f5c394ca47fdeb6df541274db.
Three snapshot equivalence checks and organiser preflight passed.

Actual WebSocket100-interval integration completed on synthetic fit seed650000
with2 basic demo rivals: PnL4755.5814,3854fills,fees2596.50,zero penalties,
rejects,late messages or slow warnings; preflight passed. This checks the live
runner contract, not strong-rival performance. Reports/integration.json has
exact metrics; raw output out/round4_research/websocket_v3_full.

Final evidence: round4/reports/RESULTS.md, freeze.json, frozen_*_spec.json and
compact frozen_*.json (all session scalar results, paired bootstrap uncertainty,
source hashes). Raw evaluations under out/round4_research/. Report generator
round4.analysis.report is repeatable. All13 final tests passed; Python3.11
syntax checks passed. Organiser rfq/, r3/ and round3/ remain unchanged.

Next: obtain22 actual competitor files and compare both frozen profiles against
the same roster and fresh paired seeds using README commands. prepare_field
defaults to V3, enforces22 supplied rivals and hashes sources. The fast arena
supports quote/hedge/on_customer_result only and explicitly rejects other
optional callbacks; such bots require full-runner event handling. No actual22
rivals were provided or tested. Do not invent competitors or claim otherwise.
No holdout values/statistics/outcomes used for tuning; retain the access audit.
Local commit completed on raj_r4 at Raj's request: HEAD
3a651b2ad48231080cae6b31a05785d704abd88e, parent f5e9378d2008c49040ea2492198d128842cfba7e.
53 files under r4/ and round4/ committed as RAJMODI <24110282@iitgn.ac.in>,
author and committer. No AI coauthor. Published on 2026-11-01 to origin/raj_r4
after `gh api user` verified rajmodi8905; push used that CLI credential helper.
Remote HEAD verified equal to the local commit; branch tracks origin/raj_r4.
Working tree clean. No PR or official submission. Original raj branch remains
at the base commit.
Commit packaging whitespace check scanned CSVs and emitted rows due to CRLF;
recorded in DATA_POLICY.md. No subsequent fitting/tuning/evaluation occurred.
Original kit bytes and frozen source hashes were preserved and checked.

Google Drive organiser-kit link lists an r4 folder but returned no contained
files through the connector; the ZIP omits updated shared runtime files.

## Subsequent Kalp-review development cycle, Nov1

User requested improving our bots and testing against Kalp after pasting his
external results. Fetched origin/main45acefe (Kalp work merged); remained on
raj_r4 at3a651b2. Imported Kalp v2 opponent and sim/points.py, sim/r4sim.py from
main. Upstream fitter used whole history: did NOT import synth_params.json.
Our adapter disables history() replay, uses bounded training RFQ stats, and
benchmarks/fit_kalp_train.py fits only rows0..1800. Baseline Kalp source retains
his external constants; V4 only embeds our original training model.

New uncommitted standalone round4/strategies/raj_r4_v4.py uses total root-based
formula-gap forecasts and quotes, larger volatility-scaled funded subsidies,
risk=.00001/gross cap2million, shared shock risk and legal-lot optimization.
V3/balanced/original submission hashes unchanged. Development:6sessions
(2seeds across3populations). Frozen source before fresh validation; provenance
and hashes in round4/benchmarks/v4_freeze.json. No post-validation retuning.

Actual frozen validation:10sessions/population x3,23seats including Kalp/V4/V3
and20 generated rivals,100intervals x50RFQs. Reused seeds across populations:
10 distinct base paths, not30 independent paths. V4 means competitive69200.77,
volwar68990.92,hogwar69880.03 vs Kalp49330.67,49711.64,50050.92. V4 wins both
scoring conventions in each population; squared2000,2000,1957.47 vs
1829.87,1829.87,1872.40. Full PnL/notional/orders tables in benchmarks/RESULTS.md.
Quarter-gap stress (3sessions/pop):V4 beats Kalp bothscores in all3.
Zero-gap stress:V4 positive mean in all3 but2negative session runs; volwar
linear points lose to Kalp (1800 vs1833.33), though squared score wins.
Independent Raj generator (3sessions each,3bots):fit V4 54029 vsKalp37175;
volatile117282 vs94757. Nonreverting basis:V4 loses all3, mean-35425.68,
Kalp-19217.17,V3-549.75. Bigger book worsens that failure. Do not claim robust
universal superiority or replace official submission without considering it.

Across57 frozen V4 session runs:0stops/rejects/penalties,max callback72.58ms.
28 unit/contract tests passed (13original+15V4). Organiser preflight passed
with99 warnings about intentionally loss-making quote/trade choices; not a
profitability guarantee. No new full WebSocket session run for V4. Existing
V3 WebSocket evidence does not establish V4 live integration performance.
Compact per-session results/paired bootstrap intervals in benchmarks/results.json;
raw out/round4_research/{kalp_validation,quarter_gap,zero_gap,independent_*}.
No holdout training/tuning or evaluation in this cycle. Changes remain local,
unstaged/uncommitted/unpushed. Next: review V4 risk tradeoff, longer paired
validation and regime-risk controls before choosing final submission.
