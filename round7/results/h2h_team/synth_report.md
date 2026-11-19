round7/results/h2h_team/synth.json: 300 sessions, 9 dealers in each
| bot | mean PnL | se | P(loss) | fills | notional | edge vs fair | inventory | fees | impact | penalties | breaches | errors | mean PnL rank |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| kalp_final | 30,980 | 2,081 | 0.21 | 1,141 | 3.94M | -24,049 | 280,569 | 19,275 | 205,724 | 541 | 0.49 | 0 | 3.75 |
| raj_kA_end | 31,750 | 2,083 | 0.20 | 1,142 | 3.97M | -24,111 | 280,990 | 18,658 | 205,966 | 505 | 0.48 | 0 | 3.54 |
| sayeed_r7 | 107,384 | 2,205 | 0.00 | 4,699 | 11.54M | -36,378 | 387,993 | 31,199 | 213,033 | 0 | 0.00 | 0 | 1.00 |
| r0 | -55,289 | 759 | 1.00 | 4,973 | 8.67M | -59,281 | 27,140 | 1,246 | 21,902 | 0 | 0.00 | 0 | 8.02 |
| r1 | -54,481 | 796 | 1.00 | 4,968 | 8.64M | -59,147 | 27,706 | 1,238 | 21,801 | 0 | 0.00 | 0 | 7.93 |
| r2 | -55,181 | 808 | 1.00 | 4,975 | 8.66M | -59,282 | 27,146 | 1,241 | 21,803 | 0 | 0.00 | 0 | 7.98 |
| r3 | 23,287 | 2,086 | 0.27 | 1,700 | 3.72M | -23,022 | 239,399 | 13,369 | 179,707 | 14 | 0.00 | 0 | 4.35 |
| r4 | 23,841 | 2,156 | 0.29 | 1,689 | 3.69M | -22,908 | 239,034 | 13,326 | 178,944 | 15 | 0.00 | 0 | 4.24 |
| r5 | 24,513 | 2,047 | 0.24 | 1,694 | 3.70M | -22,854 | 237,654 | 13,237 | 177,035 | 15 | 0.01 | 0 | 4.19 |

Paired differences (row - column), PnL mean (se, t):
  kalp_final - raj_kA_end: -770 (924, t -0.8); kalp_final ahead in 47% of sessions
  kalp_final - sayeed_r7: -76,404 (1,294, t -59.0); kalp_final ahead in 0% of sessions
  raj_kA_end - sayeed_r7: -75,633 (1,320, t -57.3); raj_kA_end ahead in 0% of sessions

Among the three candidates: share of sessions ranked 1st on PnL / notional / fills
  pnl       kalp_final 0%, raj_kA_end 0%, sayeed_r7 100%
  notional  kalp_final 0%, raj_kA_end 0%, sayeed_r7 100%
  n_fill    kalp_final 0%, raj_kA_end 0%, sayeed_r7 100%

Expected points, anchor relative (kalp_final = E46 F1): baseline PnL 36,881, fills 576, notional 1.74M (R6 table, others fixed, quadratic rule; R6 actual 3,381). Bootstrap: 4000 draws of 100 sessions.
| bot | x PnL | x fills | x notional | PnL pts | volume pts | orders pts | **total** | bootstrap mean | 5-95 % | P(0 points) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| kalp_final | 0.84 | 1.98 | 2.26 | 1,890 | 945 | 945 | **3,781** | 3,856 | 3,781-3,974 | 0.000 |
| raj_kA_end | 0.86 | 1.98 | 2.27 | 1,890 | 945 | 945 | **3,781** | 3,875 | 3,781-4,071 | 0.000 |
| sayeed_r7 | 2.91 | 8.15 | 6.62 | 2,500 | 1,250 | 1,250 | **5,000** | 5,000 | 5,000-5,000 | 0.000 |

Expected points, anchor absolute (E46 R6-settings bot, 400 int): baseline PnL 101,200, fills 1,647, notional 3.96M (R6 table, others fixed, quadratic rule; R6 actual 3,381). Bootstrap: 4000 draws of 100 sessions.
| bot | x PnL | x fills | x notional | PnL pts | volume pts | orders pts | **total** | bootstrap mean | 5-95 % | P(0 points) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| kalp_final | 0.31 | 0.69 | 0.99 | 1,706 | 532 | 683 | **2,921** | 2,750 | 2,278-3,105 | 0.000 |
| raj_kA_end | 0.31 | 0.69 | 1.00 | 1,706 | 532 | 683 | **2,921** | 2,799 | 2,278-3,105 | 0.000 |
| sayeed_r7 | 1.06 | 2.85 | 2.91 | 2,084 | 1,042 | 945 | **4,071** | 4,121 | 4,071-4,275 | 0.000 |
