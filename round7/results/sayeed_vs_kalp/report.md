
## solo: 30 sessions, each variant alone in the mixed6 crowd
| bot | PnL (se) | vs kalp_final (se) | fills | notional | gross exposure | limit use | crowd PnL | check |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| kalp_final | 75.6k (6.4k) | +0.0k (0.0k) | 1,902 | 6.06M | 1.62M | 48% | -0.1k | 0 |
| sayeed | 126.7k (7.0k) | +51.1k (4.2k) | 5,402 | 13.22M | 1.91M | 56% | -9.9k | 0 |
| sayeed_target | 32.8k (7.0k) | -42.8k (3.8k) | 2,880 | 6.08M | 2.09M | 62% | 7.0k | 0 |
| kalp_accum | 77.1k (6.7k) | +1.5k (2.9k) | 2,003 | 6.47M | 2.02M | 59% | 1.8k | 0 |
| sayeed_nogap | 36.7k (7.6k) | -38.8k (4.4k) | 2,916 | 7.03M | 2.06M | 61% | -8.9k | 0 |
| sayeed_noflow | 174.1k (9.1k) | +98.5k (5.3k) | 310 | 1.29M | 1.93M | 56% | -11.5k | 0 |
| sayeed_lsfair | 120.7k (7.2k) | +45.1k (3.6k) | 5,142 | 12.50M | 1.90M | 55% | -11.2k | 0 |

Attribution per session (k): units traded, impact/edge at execution, move over the 4-interval horizon, holding beyond it; fees and penalties
| bot | source | units | at exec | alpha 4 int | hold | net |
|---|---|---:|---:|---:|---:|---:|
| kalp_final | book | 232,764 | -142.3 | 244.3 | -23.2 | 78.8 |
| kalp_final | hedge_lim | 176,571 | -12.3 | 52.8 | 11.0 | 51.6 |
| kalp_final | hedge_mkt | 3,181 | -0.3 | -2.1 | -0.6 | -3.0 |
| kalp_final | close | 52 | -0.0 | -0.1 | 0.0 | -0.1 |
| kalp_final | cust | 10,469 | -33.8 | -1.2 | 6.7 | -28.3 |
| kalp_final | fees / penalties | | -22.9 | | | -0.6 |
| sayeed | book | 483,092 | -198.3 | 405.5 | -16.6 | 190.6 |
| sayeed | hedge_mkt | 2,117 | -0.3 | -0.8 | -0.1 | -1.2 |
| sayeed | cust | 26,953 | -40.6 | -5.4 | 15.8 | -30.2 |
| sayeed | fees / penalties | | -32.5 | | | -0.0 |
| sayeed_target | book | 198,647 | -170.0 | 236.2 | -9.4 | 56.8 |
| sayeed_target | hedge_mkt | 1,943 | -0.5 | -0.4 | 0.0 | -0.9 |
| sayeed_target | cust | 13,869 | -16.9 | -0.5 | 5.1 | -12.2 |
| sayeed_target | fees / penalties | | -10.8 | | | -0.0 |
| kalp_accum | book | 204,556 | -119.5 | 215.3 | -23.2 | 72.6 |
| kalp_accum | hedge_lim | 187,198 | -31.8 | 75.3 | 13.3 | 56.8 |
| kalp_accum | hedge_mkt | 5,204 | -0.3 | -4.4 | 0.7 | -4.0 |
| kalp_accum | close | 38 | -0.0 | -0.0 | 0.0 | 0.0 |
| kalp_accum | cust | 11,036 | -35.5 | -1.3 | 11.1 | -25.6 |
| kalp_accum | fees / penalties | | -22.1 | | | -0.6 |
| sayeed_nogap | book | 471,192 | -349.8 | 441.4 | -12.9 | 78.7 |
| sayeed_nogap | hedge_mkt | 2,384 | -0.2 | -1.1 | -0.2 | -1.5 |
| sayeed_nogap | cust | 14,421 | -19.0 | -1.9 | 9.3 | -11.6 |
| sayeed_nogap | fees / penalties | | -28.9 | | | -0.0 |
| sayeed_noflow | book | 481,720 | -195.7 | 403.6 | -1.3 | 206.6 |
| sayeed_noflow | hedge_mkt | 2,172 | -0.3 | -0.8 | -0.2 | -1.4 |
| sayeed_noflow | cust | 1,905 | -0.9 | 1.0 | 1.2 | 1.2 |
| sayeed_noflow | fees / penalties | | -32.3 | | | -0.0 |
| sayeed_lsfair | book | 483,827 | -202.9 | 403.0 | -12.9 | 187.1 |
| sayeed_lsfair | hedge_mkt | 2,092 | -0.3 | -0.8 | -0.1 | -1.3 |
| sayeed_lsfair | cust | 25,653 | -38.3 | -4.8 | 10.7 | -32.4 |
| sayeed_lsfair | fees / penalties | | -32.8 | | | -0.0 |

## shared: 30 sessions, kalp_final and sayeed in the same sessions with the crowd
| bot | PnL (se) | vs kalp_final (se) | fills | notional | gross exposure | limit use | crowd PnL | check |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| kalp_final | 42.2k (6.5k) | +0.0k (0.0k) | 1,294 | 4.47M | 1.61M | 48% | -15.5k | 0 |
| sayeed | 116.6k (6.9k) | +74.4k (3.2k) | 5,030 | 12.22M | 1.90M | 55% | -15.5k | 0 |

Attribution per session (k): units traded, impact/edge at execution, move over the 4-interval horizon, holding beyond it; fees and penalties
| bot | source | units | at exec | alpha 4 int | hold | net |
|---|---|---:|---:|---:|---:|---:|
| kalp_final | book | 202,878 | -140.2 | 207.6 | 7.1 | 74.5 |
| kalp_final | hedge_lim | 165,751 | -41.2 | 70.4 | -16.3 | 12.8 |
| kalp_final | hedge_mkt | 3,715 | -0.5 | -2.5 | -0.1 | -3.1 |
| kalp_final | close | 29 | -0.0 | -0.0 | 0.0 | -0.0 |
| kalp_final | cust | 7,396 | -27.2 | -0.6 | 6.0 | -21.7 |
| kalp_final | fees / penalties | | -19.7 | | | -0.6 |
| sayeed | book | 471,675 | -207.7 | 399.5 | -11.9 | 179.9 |
| sayeed | hedge_mkt | 2,141 | -0.3 | -0.9 | -0.1 | -1.2 |
| sayeed | cust | 25,164 | -37.8 | -4.4 | 12.1 | -30.1 |
| sayeed | fees / penalties | | -31.9 | | | -0.0 |
