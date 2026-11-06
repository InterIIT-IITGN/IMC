# Round 5: Harsh's two strategies (branch `r5_harsh`)

Live spec (organisers): **100 intervals, 150 RFQs per interval, 1,000 sessions**, 300 products (50 base P001-P050, 250 formula),
P = 1,000 (PnL 1,000, customer notional 500, customer orders 500; quadratic PS rule, positive average PnL gate).

| File | What |
| --- | --- |
| `harsh_r5_v2.py` | **Strategy A**: alpha book + rank-aware shadow-price flow buying (fills undone at once) |
| `strategy_r5_v2.py` | **Strategy B**: alpha book + alpha-priced flow; aligned fills held past the limit until just before the next check |
| `*.template.py`, `build_constants.py`, `build_bots.py` | sources; constants (rules, base tick sd, gap sd) from TRAIN rows 0-1800 only |
| `flow_study.py`, `flow_base.py`, `flow_map.py`, `flow_fit.py`, `flow_profile.py` | customer-impact analysis (train; dev for confirmation) |
| `synth.py` | synthetic sessions at the live spec with causal customer impact |
| `evalr5.py` | evaluation: solo / arena (with teammates' bots), 23-team points under weak / mixed / strong rival-PnL scenarios |
| `ref_alpha.py` | frozen early alpha book (20-tick impact model) used as the "strong rival" PnL reference |

Data policy (`round4/DATA_POLICY.md` split): fit on rows 0-1800, select on dev rows 1900-2400, **rows 2401-3000 (test) never used**.
Simulator: Kalp's `round5/sim/engine.py` (cross-checked against the organisers' engine to the cent) and his R4-calibrated field.

RESULTS_PLACEHOLDER
