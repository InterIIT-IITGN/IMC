# Book sizing and execution (agent "book", 2026-11-23)

Direction: the exchange book's sizing and execution, on top of the Round 8 baseline v2
(`round8/final_submission/3089_round8.py`, book gamma 2.0).

STATUS: draft, results being filled in.

## The bot: `book_bot.py`

A copy of the baseline with four switches. Every default reproduces the baseline exactly (checked: same PnL, fills and
impact on a 40-interval arena session, `b0_identity*.txt`).

| switch | default (= baseline) | what it does |
|---|---|---|
| `gamma_crowd`, `gamma_ref`, `gamma_lo`, `gamma_hi`, `gamma_src`, `gamma_from` | 0 (off) | crowding-adaptive size: gamma_eff = book_gamma x clip((gamma_ref / gate)^gamma_crowd, gamma_lo, gamma_hi) |
| `book_floor` | None (the gate) | the BOOK's signal gate uses this floor (x b_info, as the gate) instead of `gate_floor`; quotes and the flow budget keep the floored gate. 0 = the book follows the raw ratio estimate |
| `own_w` | None (= gap_w 1.5) | weight of our OWN residual impact in the book's gap term (the rivals' part keeps gap_w) |
| `diag` | False | records gate, raw gate, b_info, gamma, desired / sent book lots per interval (no effect on decisions) |

Tools: `probe.py` (one arena session with the diagnostics, our seat chosen), `peek.py` (paired per-session table from a
bench checkpoint, with seats), `stylized.py` (single-pulse model of persistent impact).
