# Kalp comparison and challenger plan

Source reviewed: main 45acefe, Kalp v2. Preserve frozen V3/balanced and submission.
The pasted 30-session results are external evidence, not reproduced measurements.

1. Import Kalp's simulator and fixed opponent, preserving provenance. Replace
   full-history fit and RFQ frequencies with rows0..1800 / RFQs1..180. Disable
   history replay in this adapter. Never import upstream synth_params.json.
2. Correct the challenger hypothesis: total formula gaps rather than propagated
   local exchange gaps; quote from expected formula settlement; larger but
   profit-funded order/volume subsidies; lower risk aversion with shared random
   shock covariance and executable-lot risk optimization retained.
3. Screen on fresh development seeds810000+, 100 intervals and50RFQs, shared23
   seats, competitive/volwar/hogwar. Rotate seats. Rival side income is synthetic
   and must be reported. Baseline Kalp constants are fixed external opponent
   constants, not fitted into Raj's candidate.
4. Freeze chosen challenger before new seeds. Compare both point modes, raw
   PnL/volume/orders, rejection/penalty/callback health. Stress smaller/zero gaps
   and test on Raj's independent generator. Do not promise a live win.

This is another development cycle: previous frozen synthetic evaluation has
now informed new work and must not be reused as independent validation for V4.
