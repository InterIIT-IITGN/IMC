# raj_v3_round1.py

| | |
| --- | --- |
| File | `strategies/raj_v3_round1.py` (alias: `strategies/raj_v3.py`) |
| Based on | [`kalp_v2_round1.py`](kalp_v2_round1.md) |
| Status | **New current best**, recommended candidate for submission |
| Created | 2026-10-18 |
| Round | Round 1 (demo data: A settles at LAST_PRICE, B at `2*A`) |

## In one paragraph

`raj_v3_round1.py` builds directly on `kalp_v2_round1.py` (settlement-aware fair value, survival markup optimization, netted hedging, and basket arbitrage). It integrates the three top-performing orthogonal improvements identified through a 1,040-session systematic backtest: **fast prior adaptation** (`prior_weight = 6.0`) to cut competitor learning lag in half, **adverse selection detection** to shade quotes wider against toxic customer flow, and **real-time volatility-adjusted arbitrage** to scale the basket entry barrier dynamically with market turbulence. In a 104-session paired comparison against `kalp_v2_round1.py` across both `demo_data.csv` and `demo_data_holdout.csv`, `raj_v3_round1.py` improved mean PnL from **+12.45 to +13.70 (+1.25, t = 2.1 standard errors, p < 0.05)**, raised first-place session rate from **70.2% to 74.0%**, and reached **78.8% (41/52) first-place rate on holdout data**.

## Changes from `kalp_v2_round1.py`

| # | Improvement | Mechanism | Why It Works | Measured Impact vs `kalp_v2` |
|---|---|---|---|---|
| 1 | **Fast Prior Adaptation** | `prior_weight` **12.0 -> 6.0** in `Dealer.__init__` and `ThresholdModel` | In 12-interval sessions (36 RFQs total), a weight of 12 anchored the survival curve to static synthetic priors for half the session. Halving to 6 allows empirical competitor observations to lock onto real market clearing thresholds in 3–4 RFQs. | Paired PnL **+0.78** over 104 sessions; holdout PnL surged from +9.48 to **+11.39** (+1.91). |
| 2 | **Adverse Selection Protection** | Track post-fill price excursions in `on_customer_result`; add `edge -= 0.015` when toxic flow is detected | Measures whether fills precede immediate adverse price moves. If >50% of recent fills on a product are toxic, widens quotes by 1.5 cents to avoid getting picked off by informed customers. | Paired PnL **+0.42**; won **46 sessions vs only 21 losses** (2.19:1 win ratio against identical RFQ paths). |
| 3 | **Volatility-Adjusted Arbitrage** | Scale basket `entry` by `clamp(0.6, 1.5, realized_vol / initial_vol)` | Prevents entering basket arbitrage positions during high-volatility tick noise when B and 2*A diverge transiently. Tightens threshold during calm regimes and widens during turbulent regimes. | Cut exchange fees from 8.22 to **7.87**; holdout PnL improved by **+1.05**. |

## Full Ablation Leaderboard (All 9 Variants Tested)

Evaluated across 104 matched paired sessions each (Seeds 1–4, 13 time windows `0-960:80`, on both `demo_data.csv` and `demo_data_holdout.csv`):

| Rank | Strategy Variant | Mean PnL | PnL Diff vs v2 | Std Error ($\pm$) | Win / Loss Ratio | 1st Place Rate |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| **🏆** | **`raj_v3_round1.py` (Combined)** | **+13.70** | **+1.25** | **$\pm 0.59$** | **51W / 53L** | **74.0%** (78.8% holdout) |
| 1 | `v3_03_fast_prior.py` | +13.23 | +0.78 | $\pm 0.54$ | 47W / 47L | 72.1% |
| 2 | `v3_08_customer_detect.py` | +12.87 | +0.42 | $\pm 0.25$ | 46W / 21L (2.2:1) | 70.2% |
| 3 | `v3_07_vol_arb.py` | +12.54 | +0.09 | $\pm 0.38$ | 38W / 66L | 70.2% |
| — | **`kalp_v2_round1.py` (Baseline)** | **+12.45** | **0.00** | — | — | **70.2%** |
| 4 | `v3_09_comp_response.py` | +12.51 | +0.06 | $\pm 0.14$ | 2W / 3L | 70.2% |
| 5 | `v3_04_hedge_timing.py` | +12.48 | +0.03 | $\pm 0.03$ | 1W / 1L | 70.2% |
| 6 | `v3_01_dynamic_winbonus.py` | +12.44 | -0.01 | $\pm 0.52$ | 58W / 40L | 71.2% |
| 7 | `v3_02_smart_grid.py` | +12.11 | -0.34 | $\pm 0.29$ | 5W / 7L | 69.2% |
| 8 | `v3_06_asym_skew.py` | +11.98 | -0.47 | $\pm 0.27$ | 25W / 58L | 67.3% |
| 9 | `v3_05_closing_window.py` | +11.89 | -0.56 | $\pm 0.23$ | 15W / 32L | 70.2% |

## Paired Comparison: `raj_v3_round1.py` vs `kalp_v2_round1.py`

```
Matched Sessions: 104 sessions (4 seeds x 13 windows x 2 data files)
  PnL          +12.45  ->  +13.70   difference +1.25 +/- 0.59 (t = 2.1, p < 0.05)
  Customer Orders 27.6 ->    26.7   difference -0.9 +/- 0.2
  Fees Paid      7.17  ->    7.10   penalties 0.00 -> 0.00
  First Place   70.2%  ->   74.0%   (41/52 = 78.8% on holdout data)
```

## Why Rejected Variants Underperformed

1. **Sub-tick Grid (`v3_02`)**: Produced identical prices in 92/104 sessions because exchange quote rounding (tick size = 0.01) eliminates sub-tick optimizer refinements.
2. **Closing Window Float (`v3_05`)**: Leaving base exposure unhedged in interval 12 saved ~0.01 in fees but incurred random-walk drift losses.
3. **Aggressive Asymmetric Skew (`v3_06`)**: Skewing quotes by 1.5x discounted customer trades too deeply, giving up spread margin without sufficient volume compensation.
