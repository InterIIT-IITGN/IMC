# Signal agent (R8): signal quality, the eligibility cliff, customer learning

Bot: `signal_bot.py` = `round8/final_submission/3089_round8.py` (v2) + three switches, all off by default. With them off
the bot is the baseline: identical PnL, fills and notional in a 40-interval arena run (`ident.txt`, also with the
diagnostic trace on).

| switch | what it does | why |
| --- | --- | --- |
| `cust_mix` (+ `theta_lag` 1, `mix_pi` 0.8) | every customer's accuracy is modelled as x_c = 0.5 + theta (roster_c - 0.5); theta is estimated from all scored RFQs at once; two-component prior: the kit holds (theta ~ N(1, 0.133^2), the spread the per-customer prior 600 already implies; weight `mix_pi`) or not (theta ~ N(0, 1)); the per-customer prior is centred on 0.5 + theta_eff (roster - 0.5), theta_eff = posterior mean of theta | uninformed, weaker and reversed customers are all "theta != 1"; the pooled hit-rate statistic pins theta down far faster than the gate's leg regression |
| `bridge` | each RFQ's remaining predicted move is conditioned on its product's fair move since the RFQ: amp sqrt((h-a)/h) exp(-X^2 / (2 (h-a) vp)) instead of amp (h-a)/h | the conditional expectation under the customers' pure sign model; same mean as the linear decay |
| `cust_lag` 1 | per-customer hit rates scored against the fair one interval before the RFQs arrived, dilution undone | the baseline scores against the fair at the RFQ interval's own open, which faster dealers have already pushed |

## 1. Offline: how fast can a session see that customers carry no information? (`theta_offline.py`)

True fair prices of r8train sessions (no bots), 60 sessions x 300 intervals, theta_hat = sum_c d_c (hits_c - n_c/2) /
sum_c d_c^2 n_c with d_c = train roster - 0.5:

| scored intervals | 10 | 20 | 30 | 50 | 100 | 290 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| kit (theta 1) | 0.97 +- 0.33 | 0.98 +- 0.24 | 0.96 +- 0.18 | 0.96 +- 0.13 | 0.99 +- 0.08 | 0.99 +- 0.05 |
| acc_mult 0.5 | 0.49 +- 0.32 | 0.48 +- 0.23 | 0.45 +- 0.17 | 0.45 +- 0.13 | 0.48 +- 0.08 | 0.49 +- 0.05 |
| acc_mult 0 | 0.01 +- 0.29 | -0.01 +- 0.24 | -0.03 +- 0.17 | -0.03 +- 0.13 | -0.01 +- 0.08 | -0.01 +- 0.05 |
| reversed | -0.99 +- 0.27 | -1.02 +- 0.23 | -1.02 +- 0.18 | -1.03 +- 0.14 | -1.01 +- 0.08 | -1.01 +- 0.06 |

- sd ~ 1.05 / sqrt(intervals), variance inflation over independent RFQs ~1 (RFQs of one interval barely share hits).
  theta = 1 vs 0 is ~3 sd apart after 10 scored intervals (interval 16). The ratio gate's own information (gate 0.45 at
  interval 50, 0.25 at 100 without information) separates them at ~2.4 sd after 50 intervals: ~10x less information per
  interval.
- Scoring against the fair one interval before the RFQs (lag 1) dilutes theta_hat by 0.75 (= 2/pi asin(sqrt(6/7)),
  sign agreement of a 6- and a 7-interval Gaussian move) with the same sd: unbiased after dividing by 0.753.
- Mixture posterior mean theta_eff, 40 sessions, lag 1 (what the bot uses), mean per interval range:

| | pi | 1-15 | 16-30 | 31-60 | 61+ | mean (theta_eff - 1)^2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| kit | 0.8 | 0.98 | 0.99 | 1.00 | 1.00 | 0.0010 |
| acc_mult 0 | 0.8 | 0.71 | 0.20 | 0.05 | -0.01 | |
| reversed | 0.8 | 0.10 | -0.90 | -0.96 | -1.01 | |
| acc_mult 0.5 | 0.8 | 0.89 | 0.77 | 0.72 | 0.59 | |

## 2. Crowding biases customer scoring (`probe.py`, `probe_inf_s23.txt`)

Informed customers, our seat 23 of 23 (live-like fixed order), 150 intervals: theta_hat scored at lag 0 (the baseline's
customer scoring: fair at the RFQ interval's own open) settles at **0.33-0.44**; at lag 1 (fair before the RFQs, /0.753)
at **0.90-1.04**. Faster dealers' book trades on the RFQs are already in the fair of the RFQ interval's open, so every
customer looks ~0.4x as informed as it is. Consequences: the mixture must use lag 1 (at lag 0 it would read a crowded
informed session as weak customers); the baseline's per-customer learning (prior 600, lag 0) shrinks every accuracy
toward 0.5 from a late seat as live data outweighs the prior (switch `cust_lag`).

## 3. Offline: the bridge rule (`bridge_offline.py`)

True fair prices, roster accuracies, 16 sessions x 300 intervals. Share of the realised leg moves explained by the
predicted remaining move:

| | linear decay (baseline) | bridge | ratio |
| --- | ---: | ---: | ---: |
| next interval | 1.153 % | 1.351 % | 1.17 |
| next 3 intervals | 3.185 % | 3.497 % | 1.10 |
| next interval, 3 bps noise on our fair | 1.150 % | 1.346 % | 1.17 |

(arena results below)
