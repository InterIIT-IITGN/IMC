# Round 2 rival bots

Eight rivals for the Round 2 simulator (`round2/sim/run.py`), each a normal `Dealer` file for products A-E.
They read limits from `market["products"]` (including `interval_max_long/short`) and are modelled on the
Round 1 field (`round1/POSTMORTEM.md`) and the R1 sim-arena personas (`round1/sim_arena/`).
Edges are scaled by each product's volatility relative to A: A 1.0, B 0.62, C 2.0, D 1.24, E 2.33.

| File | Archetype | Behaviour |
| --- | --- | --- |
| [`op_r1_lossleader.py`](op_r1_lossleader.py) | R1 flow buyer (teams 5624, 8511, ...) | quotes through the exchange mid by -0.14/-0.10/-0.06 per unit for size 2/4/10; flattens every fill |
| [`op_mid_fixed.py`](op_mid_fixed.py) | organisers' starter | exchange mid +/- 0.05 x vol; flattens every fill |
| [`op_formula_tight.py`](op_formula_tight.py) | smart, formula-priced | fair = settlement formula, edge 0.02 x vol; hedges C/D/E factor exposure with A and B |
| [`op_skew_mm.py`](op_skew_mm.py) | inventory-skew market maker | formula fair, skews quotes against position (never through fair), same-side fill budget; trims to end limits only in the closing window |
| [`op_gap_arb.py`](op_gap_arb.py) | R1 winner style | quotes wide (0.4 x vol); trades C-2A, D-2B, E-(C+D) gaps on the exchange (15/15/10 units), flips on sign, holds to settlement |
| [`op_learner.py`](op_learner.py) | clearing-price learner | EWMA of the winning edge per product and side from `on_customer_result`; quotes one tick inside it, floor 0.01 x vol; flattens |
| [`op_random_edge.py`](op_random_edge.py) | demo example dealer | random edge U(0, 0.15) x vol off the mid; flattens |
| [`op_wide_passive.py`](op_wide_passive.py) | wide, never hedges | 0.25 x vol off the mid; same-side fill budget against the interval limit; holds to settlement |

## Use

```bash
python round2/sim/run.py round2/opponents/op_learner.py --sessions 20 --field none          # one rival alone
python round2/sim/run.py round2/opponents/op_*.py --arena --field none --sessions 20       # all eight together
python round2/sim/run.py round2/strategies/<ours>.py round2/opponents/op_*.py --arena --field none
```

All eight pass `demo/run_demo.py --check-only` on the R2 data. Alone (no field, 20 sessions) none stops or
gets rejected. In the 8-bot arena, `op_r1_lossleader` takes ~90% of the flow and loses ~400 per session,
as its Round 1 counterparts would at Round 2 volume.

`hem_r2_v1.py` is an unmodified research reference from `origin/hem` commit
`2a49258c2ebd384162922d5d18daa6e3ef580584`, copied from
`round2/strategies/hem_r2_v1.py`. See the [v2 comparison](../explanations/harsh_r2_v2.md)
for provenance, corrected R2 benchmarks, and ablations. It is separate from the
eight archetypes above.
