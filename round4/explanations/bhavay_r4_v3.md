# bhavay_r4_v3

`round4/strategies/bhavay_r4_v3.py` = Harsh's R4 engine with Raj's three hx settings and my two v2 changes as defaults.

| Default | Harsh v1 | v3 | Source |
| --- | ---: | ---: | --- |
| exchange_weight | .5 | 1.0 | Raj hx: customers' hidden limits are measured from the exchange price (`rfq/engine.py`), a fill is hedged back there |
| risk | 1e-4 | 1e-5 | Raj hx: bigger gap book |
| flow_weight | 0 | .005 | Raj hx: smart/dumb customer-impact drift on |
| spend_fraction | .4 | .3 | v2: avoids the slow-gap PnL-rank cliff |
| adapt_phi | n/a | on | v2: in-session gap-persistence estimate (+-.15) |

## Evidence (quadratic rule, N = 23, 12 fresh-seed sessions per regime, adversarial field, seed 81000)

| Regime | Harsh | v2 | Raj hx | v3 (candidate A) |
| --- | ---: | ---: | ---: | ---: |
| Training-like | 2000 | 2000 | 2000 | 2000 |
| Slow gaps | 988 | 1371 | 2000 | 2000 |
| Small gaps | 1425 | 1399 | 2000 | 2000 |
| Heavy volatility | 1834 | 1834 | 2000 | 2000 |
| Fast gaps | 2000 | 2000 | 2000 | 2000 |
| Non-reverting gaps | 2000 | 2000 | 2000 | 2000 |

Mean PnL (k): hx 171, v3 177. v3 vs hx: slow gaps 80.7 vs 67.5, non-reverting 31.2 vs 10.6 (worst session -10k vs -43k), other
regimes level. Risk 3e-5 (candidate D) lost PnL in small gaps (174k vs 231k) and heavy volatility, so it was dropped; spend .4
(candidate B) matched .3.

## Limits

- Points saturate at 2000 for hx and v3, so only PnL separates them, with 12 sessions per cell and one seed set.
- Rival fields and customers are assumptions. Raj's V5 failed his non-reverting `basis_walk`; v3 inherits hx's lower-risk book, so
  that regime (eligibility) is the one to watch.
- A harder run (no gaps, 10-interval sessions, volume limits, elite/selfplay/clones fields; seed 84000) was still running when this
  was pushed; results will be added to `round4/experiments_log.md`.
- Checks: organiser pre-flight (rand replaced by its mean, local only) passed; 11 contract tests pass.
