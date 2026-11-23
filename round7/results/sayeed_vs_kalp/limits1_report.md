
## solo: 30 sessions, each variant alone in the mixed6 crowd
| bot | PnL (se) | vs kalp_final (se) | fills | notional | gross exposure | limit use | crowd PnL | check |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ks_cap1 | 126.1k (7.4k) | +0.0k (0.0k) | 5,380 | 13.24M | 1.95M | 57% | -10.4k | 0 |
| ks_exp | 118.9k (6.8k) | +0.0k (0.0k) | 5,339 | 13.76M | 1.93M | 56% | -10.8k | 0 |
| ks_exp_m15 | 123.6k (7.3k) | +0.0k (0.0k) | 5,317 | 13.75M | 1.93M | 56% | -11.2k | 0 |
| ks_exp_cap1 | 121.2k (6.9k) | +0.0k (0.0k) | 5,552 | 14.15M | 1.97M | 58% | -10.3k | 0 |

Attribution per session (k): units traded, impact/edge at execution, move over the 4-interval horizon, holding beyond it; fees and penalties
| bot | source | units | at exec | alpha 4 int | hold | net |
|---|---|---:|---:|---:|---:|---:|
| ks_cap1 | book | 509,955 | -215.7 | 438.8 | -38.7 | 184.4 |
| ks_cap1 | hedge_mkt | 24,083 | 13.5 | -27.6 | 26.7 | 12.6 |
| ks_cap1 | cust | 26,895 | -40.4 | -4.7 | 11.0 | -34.1 |
| ks_cap1 | fees / penalties | | -36.9 | | | -0.0 |
| ks_exp | book | 483,386 | -201.6 | 406.9 | -17.8 | 187.5 |
| ks_exp | hedge_mkt | 3,328 | 0.5 | -2.3 | 2.2 | 0.4 |
| ks_exp | cust | 26,974 | -40.8 | -3.2 | 11.2 | -32.8 |
| ks_exp | fees / penalties | | -32.7 | | | -3.5 |
| ks_exp_m15 | book | 483,729 | -199.0 | 406.0 | -8.8 | 198.1 |
| ks_exp_m15 | hedge_mkt | 2,938 | 0.3 | -1.7 | 1.2 | -0.2 |
| ks_exp_m15 | cust | 26,850 | -41.0 | -4.2 | 6.0 | -39.1 |
| ks_exp_m15 | fees / penalties | | -32.7 | | | -2.5 |
| ks_exp_cap1 | book | 510,661 | -213.9 | 439.4 | -34.6 | 190.9 |
| ks_exp_cap1 | hedge_mkt | 23,548 | 12.9 | -26.7 | 24.4 | 10.6 |
| ks_exp_cap1 | cust | 27,676 | -42.4 | -2.6 | 7.8 | -37.2 |
| ks_exp_cap1 | fees / penalties | | -36.9 | | | -6.3 |
