# Three-team shared-arena comparison, 2 November 2026

Exact sources and SHA256 hashes: manifest.json. Read RESULTS.md for the outcome.
Harsh comes from r4_harsh3075d13. Kalp is the latest final submission at
kalp_r4/2c78e65, not the older kalp_r4_v2 reference bot. Raj is the frozen V4.
All three compete concurrently using their published constructor defaults.
No model or strategy parameter is fitted or selected during this comparison.

The main experiment uses the existing training-only Kalp-compatible simulator:
100sessions x100intervals x50RFQs in each of competitive/volwar/hogwar,23seats,
3actual team bots plus20generated rivals. Synthetic rival side income scale200.
Seats rotate. The populations reuse the same100seeds; do not treat these as
300independent price histories. Bots may have correlated performance because
their strategies are similar. Starting-price/gap/RFQ fits read only our fixed
training prefix. The local and Harsh-branch first1801price rows match exactly.
Whole-history replay remains disabled; no reserved holdout data are accessed.

Independent fit/non-reverting-basis/volatile diagnostics use our separate
synthetic generator and5sessions per scenario with all3actual bots. No filler
rivals. These are short diagnostics, and points are sensitive to field size.

Scoring: observed linear follows the upstream official_points.py functions at
3075d13: all23teams receive PnL rank points; all positive-PnL teams enter customer
rankings, including zero-customer teams. Squared scoring uses the positive-PnL
gate and23-team denominator. The previous eligible-only linear approximation
is also retained in results.json; it is not the observed linear formula.

```sh
.venv-r4/bin/python -m round4.benchmarks.compare \
  --profiles round4/benchmarks/harsh_comparison/profiles.json \
  --sessions 100 --seed 910000 --jobs 6 \
  --output out/round4_research/harsh_arena_100.json
.venv-r4/bin/python -m round4.sim.arena \
  --spec round4/benchmarks/harsh_comparison/fit_spec.json --jobs 2 \
  --output out/round4_research/harsh_independent_fit.json
.venv-r4/bin/python -m round4.benchmarks.harsh_comparison.report
```

Repeat the second command with basis_walk or volatile replacing fit in both
paths. Report JSON includes all23teams' aggregate metrics, both scores, paired
bootstrap PnL differences, stops/rejections/penalties, callback times and losing
session counts. Full raw outputs are also committed as gzip JSON under raw_results/, with logs
and original/compressed SHA256 values in raw_manifest.json. Local originals
remain under out/. A bootstrap interval measures
uncertainty conditional on these simulated opponents and models, not live rank.
Imported bot sources are unchanged. Raj's strategy and submission are unchanged.

On a fresh checkout, regenerate the exact report without rerunning sessions:

```sh
.venv-r4/bin/python -m round4.benchmarks.harsh_comparison.report --archived
```

Read the repository `context.md` and `round4/SESSION_HANDOVER.md` to resume the
whole task, including earlier decisions, data-access audit and unresolved work.
