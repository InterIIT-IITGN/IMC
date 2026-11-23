
## solo: 30 sessions, each variant alone in the mixed6 crowd
| bot | PnL (se) | vs kalp_final (se) | fills | notional | gross exposure | limit use | crowd PnL | check |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ks_fade | 122.7k (7.2k) | +0.0k (0.0k) | 5,064 | 12.44M | 1.97M | 58% | -9.1k | 0 |
| ks_both | 122.6k (7.7k) | +0.0k (0.0k) | 5,043 | 12.39M | 1.97M | 58% | -9.8k | 0 |
| ks_fade_m2 | 125.6k (6.5k) | +0.0k (0.0k) | 5,236 | 12.75M | 1.98M | 58% | -10.1k | 0 |

Attribution per session (k): units traded, impact/edge at execution, move over the 4-interval horizon, holding beyond it; fees and penalties
| bot | source | units | at exec | alpha 4 int | hold | net |
|---|---|---:|---:|---:|---:|---:|
| ks_fade | book | 431,567 | -174.5 | 363.3 | -20.5 | 168.3 |
| ks_fade | hedge_lim | 91,796 | -33.6 | 51.2 | 4.5 | 22.1 |
| ks_fade | hedge_mkt | 2,368 | -0.3 | -0.9 | -0.1 | -1.4 |
| ks_fade | cust | 25,263 | -37.5 | -5.6 | 11.1 | -32.0 |
| ks_fade | fees / penalties | | -34.3 | | | -0.0 |
| ks_both | book | 427,039 | -172.4 | 360.0 | -14.3 | 173.3 |
| ks_both | hedge_lim | 93,362 | -34.1 | 52.6 | 0.0 | 18.5 |
| ks_both | hedge_mkt | 2,346 | -0.3 | -0.9 | -0.2 | -1.4 |
| ks_both | cust | 25,123 | -37.3 | -6.2 | 9.8 | -33.6 |
| ks_both | fees / penalties | | -34.1 | | | -0.0 |
| ks_fade_m2 | book | 424,668 | -173.7 | 361.4 | -8.0 | 179.8 |
| ks_fade_m2 | hedge_lim | 123,047 | -34.6 | 54.3 | -4.1 | 15.6 |
| ks_fade_m2 | hedge_mkt | 2,378 | -0.3 | -0.9 | -0.1 | -1.4 |
| ks_fade_m2 | cust | 26,050 | -38.2 | -5.7 | 11.2 | -32.7 |
| ks_fade_m2 | fees / penalties | | -35.7 | | | -0.0 |
