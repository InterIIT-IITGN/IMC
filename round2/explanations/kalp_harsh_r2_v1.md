# kalp_harsh_r2_v1 (strategies/kalp_harsh_r2_v1.py; first written as harsh_r2_v2)

`harsh_r2_v1` ([explanation](harsh_r2_v1.md)) plus four optional features. Every one is off by default, and with no options the
bot is designed to reproduce `harsh_r2_v1`. Written by Kalp in a separate session. The evidence is the 2026-10-24 entry in
`round2/experiments_log.md`; the numbers below are copied from there, not re-measured.

| Option (default) | What it does | Verdict from the log |
| --- | --- | --- |
| `marginal` (False), `marg_h` (1.0) | Prices a fill by its effect on the hedged book (hedge fees, arb capacity), not only edge vs fair | Rejected: orders 34 -> 13 (competitive), PnL change not significant |
| `adaptive` (False), `risk_lo` 1.5, `risk_hi` 2.5, `guard_edge` 0.02 | Estimates root volatility against exchange-gap size online. When vol is high relative to the gaps (thin arb cushion), scales the order/notional bonuses to 0 and raises `min_edge` | Adopt as insurance: never fires on replay or normal populations; in stress (vol x2, gaps x0.5) PnL sd 114 -> 69 and P(100-session average <= 0) 0.33 -> 0.01. Costs some volume/order points when it fires needlessly |
| `learn_limit` (False), `limit_min_obs` 40, `explore` 0.0, `explore_step` 0.1 | MAP fit of the customers' hidden uniform price limit from RFQs we quoted; `explore` probes above the estimate | Optional, low value: identical where limits never bind; +67 orders in the "sleepy" field |
| `taper` (0) | Shrinks the arb book to the settlement limits over the last `taper` intervals instead of at the close | Rejected: PnL -1.5 to -3.8 per session |

Candidate setting from the log: `adaptive=True` (optionally `risk_lo=1.25, risk_hi=2.0`), everything else at defaults.

## Running it

Paired against harsh_r2_v1, one variant at a time (cmd syntax; each variant in its own pit keeps the comparison clean):

    python round2/sim/arena.py round2/strategies/harsh_r2_v1.py "round2/strategies/kalp_harsh_r2_v1.py:{\"adaptive\":true}" --field tight,medium,wide,mixed,smart,r1 --sessions 200 --source synth:uncertain

Price scenarios (`synth:uncertain`, `synth:stress`, `synth:calm`) come from `round2/sim/synth_data.py`; the web Arena has them in
the Prices dropdown.

## Status and caveats
- Not yet tested on the synthetic-scenario arena at 200+ sessions; the log's runs used the `points.py` populations.
- That the defaults reproduce harsh_r2_v1 exactly has not been checked here. Confirm with a paired run before relying on it.
- Needs numpy (v1 does not use it). Check against the submission rules (standard library + numpy + `rfq.sdk`) before submitting.
