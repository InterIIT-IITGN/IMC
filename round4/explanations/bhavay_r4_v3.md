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
- The harder run is below. It does NOT support calling v3 the best bot: Raj's V6 is much stronger in the crowded rival fields.
- Checks: organiser pre-flight (rand replaced by its mean, local only) passed; 11 contract tests pass.

## Harder run (quadratic points, 10 fresh-seed sessions per cell, seed 84000; mean PnL in k)

| Cell | Harsh | Raj hx | v3 | Raj V6 |
| --- | ---: | ---: | ---: | ---: |
| adversarial, zero gaps | 0 (-1.1k) | 0 (-11.4k) | 0 (-10.2k) | 0 (-17.9k) |
| adversarial, 10-interval sessions | 2000 (13.0k) | 1834 (16.2k) | 1834 (16.3k) | 1874 (13.8k) |
| adversarial, volume-scaled limits | 2000 (131.8k) | 2000 (156.9k) | 2000 (155.1k) | 2000 (152.2k) |
| clones_cash field | 1283 (109.7k) | 1382 (128.8k) | 1266 (137.8k) | 2000 (127.4k) |
| elite field | 2000 (112.2k) | 2000 (137.8k) | 2000 (140.7k) | 2000 (131.9k) |
| selfplay field | 1342 (109.6k) | 1300 (128.7k) | 1318 (137.6k) | 2000 (127.4k) |

- With no gap at all every bot scores 0 (negative PnL, so no points); Harsh loses least (-1k against about -10k for hx/v3).
- In the clones_cash and selfplay fields v3 has the highest PnL of the four but only PnL rank 7-8 and weak volume/orders ranks
  (620 and 1211 orders against 3021 for V6), so it scores about 1300 against 2000 for V6. v3 does not fix hx's weakness there.
- Over all 12 cells: v3 mean 1702, hx 1710, V6 1796 on the quadratic rule (V6 is weaker than v3 in slow gaps, 1682 vs 2000).
