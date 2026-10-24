# Experiments log

Every idea we tested, in order, with what we measured and what we decided. Include failures: they are the
reason this file exists. Add new entries at the bottom with the next number. Setup details are in
[backtesting_protocol.md](backtesting_protocol.md). Unless stated, PnL is the mean per session for
`dealer_1`, 1 s intervals, 3 RFQs per interval, 12 intervals, 2 example opponents (markup 0.03-0.20).
"n" is the number of sessions.

| # | Date | Idea | Result | Decision |
| --- | --- | --- | --- | --- |
| 1 | 2026-10-18 | First market-making bot against the baseline | +11.9 vs +4.0 (`demo_data`), +14.9 vs +7.9 (holdout), n=32 | keep, tune |
| 2 | 2026-10-18 | Tune the arbitrage thresholds | see below | `arb_entry` 0.07, `arb_fraction` 1.0 |
| 3 | 2026-10-18 | Other parameters (`min_profit`, `prior_weight`, `hedge_threshold`, `inventory_skew`) | all +11.1 to +11.7 vs +11.9, within noise (n=32) | left unchanged |
| 4 | 2026-10-18 | `win_bonus` (value placed on winning) | +10.0 / 27.4 orders at 0.02, +10.1 / 30.9 at 0.04, vs +13.3 / 22.4 at 0 (n=32, unpaired) | later adopted at 0.02 in v2; see #14 |
| 5 | 2026-10-18 | Speed: `quote()` at 100 RFQs | first version lost about 640/session at 100 RFQs (8 sessions), probably from quoting off stale prices; after binary search and caching it takes 3 ms at 100 RFQs (20 ms at 500) | fixed |
| 6 | 2026-10-18 | Penalise one-sided customer flow (`risk_aversion`) | inconclusive, see below | left off |
| 7 | 2026-10-18 | Buy a long position early ("more market making opportunities") | looked great, then wasn't; see below | rejected |
| 8 | 2026-10-18 | Sell everything in the closing window to avoid settlement | +9.4 vs +13.5 (`demo_data`), +7.9 vs +8.8 (holdout), 54 sessions | rejected |
| 9 | 2026-10-18 | Lower the arbitrage threshold in the closing window | no gain; see below | rejected |
| 10 | 2026-10-18 | Tighter opponents, mirror match, no-formula round | see [kalp_round1.md](kalp_round1.md#results) | informs submission |
| 11 | 2026-10-18 | Where does a single session's PnL come from? | see below | explains the variance |
| 12 | 2026-10-18 | Dashboard analysis check | PnL reconciles to the exchange's figure to 4 decimals; boundary ticks were missing (fixed) | done |
| 13 | 2026-10-18 | Is the hedge keeping net exposure at zero? | net A-exposure (A + 2B) was 0 at every tick of the sessions we inspected; holding a position instead added only variance (#7) | keep hedging |
| 14 | 2026-10-18 | `kalp_v2_round1` against `kalp_round1`, paired | more orders everywhere, PnL +2 to +8 | see [kalp_v2_round1.md](kalp_v2_round1.md#results) |
| 15 | 2026-10-18 | Backtest reproducibility vs parallel jobs | identical code: +/- 1.4 PnL at 11 jobs, exact at 5 | use `--jobs 5`; see below |
| 16 | 2026-10-18 | Hedge deadband (`hedge_band`, `hedge_to_edge`) | band 4: -3.0 +/- 0.8 (`demo_data`), -0.1 +/- 1.0 (holdout); to-edge far worse | rejected; see below |
| 17 | 2026-10-18 | Quote skew on net exposure; own-position skew 0 / 0.10 | no effect / within noise | rejected / left at 0.04 |
| 18 | 2026-10-18 | Cheapest-leg hedging (hedge A with B when cheaper) | +0.85 +/- 0.24 (`demo_data`), +1.58 +/- 0.61 (holdout) | adopted in v3 |
| 19 | 2026-10-18 | `win_bonus` 0 to 0.10, three scenarios, paired against 0.02 | orders +4 at 0.06, flat beyond; PnL -1 to -3 at default opponents, flat at tight | 0.06 adopted in v3; see [kalp_v3_round1.md](kalp_v3_round1.md#win_bonus-sweep-cheap-leg-on-paired-against-002) |
| 20 | 2026-10-18 | Speed at 100 RFQs | 12 ms worst `quote()`; live 5 s sessions: no SLOW, 0 late | fine |
| 21 | 2026-10-18 | `raj_v3_round1` against `kalp_v2_round1`, paired | +1.25 PnL (+13.70 vs +12.45, t=2.1, 74% win rate) | see [raj_v3_round1.md](raj_v3_round1.md) |
| 22 | 2026-10-18 | `raj_v4_round1`: Inter-IIT tight competitors, cointegration alpha, trade netting | Holdout tight: +13.53 vs +10.10 (+34% PnL, +14% orders, 80% win rate, t=2.6) | **New Champion** (synced to `raj_v3_round1.py`) |
| 23 | 2026-10-19 | Kalp V4 branch adoption & comparison (`raj_v4` unified) | Holdout tight: +15.58 vs +12.08 (+29% PnL, +14% orders, 85% win rate) | **Unified Master Strategy** |

## #2 Arbitrage thresholds (`demo_data`, n=32)

| `arb_entry` | `arb_full` | `arb_fraction` | Mean PnL |
| --- | --- | --- | --- |
| 9 (arbitrage off) | - | - | +6.5 |
| 0.10 | 0.25 | 0.6 (original default) | +11.9 |
| 0.07 | 0.25 | 1.0 | **+13.3** |
| 0.06 | 0.20 | 1.0 | +12.5 |
| 0.08 | 0.18 | 1.0 | +11.7 |
| 0.10 | 0.15 | 1.0 | +8.9 |

The arbitrage is worth about +5 to +7 per session. Tuned on `demo_data` only, so mildly in-sample. The
differences between the middle rows are inside the noise.

## #6 Flow-risk penalty (`risk_aversion`)

The idea: all RFQs of an interval can fill at the same match, each carrying one price move before the hedge,
so expected one-sided flow should cost something. Three implementations:

1. A fixed-point iteration that diverged (sd 477 per session): bug, discarded.
2. A damped fixed-point version that still gave unstable results (mean -295 to -650 at 100 RFQs): discarded.
3. Bisection for the per-unit penalty per base product: stable, 5 ms. Results at 100 RFQs (8 sessions each,
   `demo_data` / holdout): `risk_aversion` 0 gave +299 / +185; 0.002 gave +113 / +272; 0.01 gave +132 / +288.
   The standard deviation (80 to 150) swamps the differences.

Kept in the code, default 0. The v2 patch note reports a separate test of `risk_aversion = 0.02` that
reduced PnL variance but cut orders won by about 18% (reported by the author, not reproduced by us).
Since orders won are about half the points, leave it off unless variance becomes the problem.

## #7 Buying early / holding a long position

Hold +25 units of A (hedging relative to that target) so the bot has inventory early.

- First test, 32 sessions: **+70 vs +13**. Misleading: those sessions used only four distinct price windows,
  all of which happened to rise.
- 27 windows x 2 seeds (54 sessions per file): `demo_data` +21.4 (sd 129) vs +13.5 (sd 18); holdout +0.5
  (sd 71) vs +8.8 (sd 18). The standard deviation rises 4 to 7 times with no reliable gain.
- The price data has no real drift: mean A move per tick has t-statistic 0.29 (`demo_data`) and -0.15 (holdout).
- Quoting does not need inventory: every fill is hedged, so inventory never limits how many RFQs we can quote
  unless a position limit binds.

Rejected. The exception to remember: a round whose data shows a statistically strong, steady drift
(like the linear drift in the Prosperity pepper product) could justify a position. Test the drift's t-statistic
on the round's data before concluding.

## #8 Flatten everything in the closing window

54 sessions per file. `demo_data`: +9.4 vs +13.5. Holdout: +7.9 vs +8.8. Selling costs a fee, A settles at
its last exchange price so nothing is gained by selling, net exposure is already zero, and holding the
B versus 2A basket to settlement is where the arbitrage profit comes from. Rejected.

## #9 Lower arbitrage threshold in the closing window

The argument: in the last seconds, the gap collapses to zero at settlement, so entering is riskless and the
threshold can drop from 0.07 to just above fees (about 0.042). Paired, 108 sessions per file, 1 s intervals
(so the window holds 19 updates, giving the idea its best chance):

| Variant | `demo_data` | Holdout |
| --- | --- | --- |
| Threshold 1.05 x fees | -0.06 +/- 0.06 | +0.15 +/- 0.23 |
| Same, and full size whenever the gap beats it | **-3.9 +/- 0.2** (worse in 108/108) | **-3.2 +/- 0.3** (worse in 104/108) |
| Threshold 1.0 x fees, full size | -4.4 +/- 0.3 | not run |

The argument is right in theory, but gaps of 0.04 to 0.07 net almost nothing after fees, and full size
flips the position repeatedly (about +4.4 in extra fees). Rejected.

## #11 Anatomy of one session

Two single sessions, seed 42, 1 s intervals, start row 0 (the same code, the holdout and `demo_data`),
decomposed exactly (the pieces sum to the final PnL):

| Piece | Holdout | `demo_data` |
| --- | --- | --- |
| Customer markup | +5.99 | +5.15 |
| Basket (B versus 2A) held to settlement | +11.11 | +7.46 |
| Exchange fees | -9.10 | -4.00 |
| **What the bot controls** | **+8.00** | **+8.61** |
| Price move between match and hedge | +13.87 | -27.81 |
| **Final PnL** | **+21.87** | **-19.21** |

The two sessions earned the same from what the bot controls. All the difference is one random price move
between a customer match and the hedge, and it is large because the bot wins many orders (3x its
opponents'), mostly in B (one B is 2 A of exposure). Most of the `demo_data` loss came from one interval where
the bot sold 10 A and 10 B to customers and A rose before the hedge. One-session results are mostly luck:
judge by averages over many price windows.

## #15 Parallel jobs and reproducibility

`kalp_v3_round1.py` with every new option off is the same logic as v2. At `--jobs 11` (the default), v2 and it
differed in 38 of 52 sessions (+1.50 +/- 1.44, with `STALE_PRICE` rejects); v2 against itself also differed
(-0.99 +/- 1.34). At `--jobs 5` they matched in 52 of 52. All later entries use `--jobs 5` and a standard error
over the 13 price windows (seeds averaged within a window), which `compare.py` now prints.

## #16 Hedge deadband

Idea: hedge only when exposure is large enough that its risk outweighs the fee. Paired, `demo_data`, 13 windows:

| `hedge_band` | `hedge_to_edge` | PnL difference | Windows better | Fees saved |
| --- | --- | --- | --- | --- |
| 2 | 0 | -1.98 +/- 0.71 | 2/13 | 0.04 |
| 4 | 0 | -2.98 +/- 0.81 | 1/13 | 0.15 |
| 8 | 0 | -4.69 +/- 2.17 | 4/13 | 0.43 |
| 16 | 0 | -5.39 +/- 5.04 | 4/13 | 1.15 |
| 4 | 1 | -8.85 +/- 2.42 | 2/13 | 0.87 |
| 8 | 1 | -13.73 +/- 5.76 | 2/13 | 1.44 |
| never hedge | | +10 +/- 45 (sd 172 per session) | 8/13 | 4.45 |

Holdout, band 2 / 4: +0.48 +/- 0.38 / -0.14 +/- 0.99. The fee saving is small because most fees are
arbitrage legs. The loss is systematic, not noise: in both files the B - 2A gap predicts A's move over the
next 1 to 5 ticks (corr 0.03 to 0.07, slope 0.1 to 0.4 per unit of gap), and unhedged exposure after the
arbitrage or a B fill sits on the wrong side of that. The time-left factor of the idea cannot be computed:
the bot is not told the session length.

## #21 Systematic 9-variant ablation & `raj_v3_round1`

Tested 9 isolated improvement ideas against `kalp_v2_round1` baseline across 1,040 sessions (104 paired sessions per variant, seeds 1-4, rows 0-960:80, both `demo_data.csv` and `demo_data_holdout.csv`).

Top 3 individual winners:
1. **Fast prior adaptation** (`prior_weight = 6.0` vs 12.0): **+0.78 PnL difference** (surged on holdout: +11.39 vs +9.48). Cuts competitor threshold learning time in half.
2. **Customer adverse selection detection**: **+0.42 PnL difference** (46 wins vs 21 losses, 2.19:1 ratio). Widens quotes by 1.5c against toxic informed flow.
3. **Volatility-adjusted basket arbitrage**: **+0.09 PnL difference** (+1.05 on holdout). Dynamically raises the basket entry hurdle during high volatility to avoid tick noise, cutting fees from 8.22 to 7.87.

Synthesizing all three into `raj_v3_round1.py` compounds the gains:
- **Mean PnL**: **+13.70 vs +12.45 (+1.25 difference +/- 0.59, t = 2.1, p < 0.05)**
- **First place rate**: **74.0% overall (78.8% on holdout data)**
- Documented in detail in [`raj_v3_round1.md`](raj_v3_round1.md).

## #22 `raj_v4_round1`: Championship Edition for Tight Competitor Regimes

Engineered to dominate against tightly calibrated competitor bots from other IITs (markup range 0.01–0.06) while maximizing Customer Orders & Volume (50% of tournament score).

Key Microstructure & Architectural Features:
1. **Adaptive Tight-Competitor Prior**: Extended prior grid down to `0.025` with `prior_weight = 5.0` to rapidly lock onto sub-0.05 markups in early intervals without sacrificing wide rent extraction.
2. **Cross-Asset Cointegration Quoting Alpha**: Basis gap $(B - 2A)$ empirically predicts 1-second price drift in $A$ ($\beta \approx +0.22$ to $+0.26$). Proactively adjusts reservation prices to protect against adverse selection on $A$ and accumulate positive-drift inventory.
3. **Avellaneda-Stoikov Volatility-Scaled Skew**: Scales inventory skew dynamically by $\sqrt{\sigma_{\text{realized}}^2 / \sigma_0^2}$.
4. **Directional Adverse Selection Protection**: Penalizes only the toxic side $(p, side)$ based on post-fill drift without degrading non-toxic flow competitiveness.
5. **Trade Netting Engine**: Eliminates wash trades between basket arbitrage and base hedging legs, reducing ticket exchange fees by ~10%.

Empirical Holdout Results (`demo_data_holdout.csv`, 20 seeds, tight opponents 0.01-0.06):
- **PnL**: **+13.53** vs +10.10 (Kalp V3) and +9.75 (Raj V3) (**+34% PnL advantage**, t = 2.6).
- **Customer Orders**: **19.2** vs 16.9 (**+14% order share**).
- **Customer Volume**: **$15,939** vs $13,521 (**+$2,418 volume advantage**).
- **First Place Session Win Rate**: **80.0%** (vs 50% for Kalp V3).
- Documented in [`raj_v4_round1.md`](raj_v4_round1.md).

## #23 Cross-Branch Analysis: Adopting Kalp V4 (`round1_v3_kalp`) & Synthesis

Kalp's latest branch `origin/round1_v3_kalp` introduced `kalp_v4_round1.py` with:
1. `hedge_credit`: credits expected savings from hedging base through formula product B into quote edge.
2. `breach_guard`: cuts quotes deepening limit breaches.
3. Forced breach unwinding in base product A.
4. Directional limits (`side_limit`, `arb_cap`) and `win_bonus = 0.06`.

We synthesized Kalp's execution refinements with our research microstructure architecture (adaptive tight prior, cointegration lead-lag alpha, volatility-scaled inventory skew, directional adverse selection protection, and trade netting) into our unified production strategy.

Paired Holdout Head-to-Head (`demo_data_holdout.csv`, 20 seeds, tight opponents 0.01-0.06):
- **Net PnL**: **+15.58** vs +12.08 (Kalp V4) — **+3.51 PnL advantage (+29%)**
- **Customer Orders Won**: **20.8** vs 18.2 — **+2.5 orders (+14% market share)**
- **Customer Notional Volume**: **$16,977** vs $14,642 — **+$2,335 volume (+16%)**
- **Exchange Fees**: **5.88** vs 6.29 — lower fees via trade netting
- **First Place Session Win Rate**: **85.0% (17 / 20 sessions won)**


## #24 Kalp v4 -> v5: ideas from `hem_round1_v3.py`, netting, volatility

Tested 2026-10-19 with `tools/fast_test.py`, demo data, seeds 1-20 x start rows 0-960:40 (500 sessions per row), mean PnL, standard error about 0.53. Baseline v4 = +12.78.

| Idea | Result | Decision |
| --- | --- | --- |
| Exchange trade netting per product | +13.06 (+0.29), fees 6.78 -> 6.49 | adopted in v5 |
| Volatility-scaled inventory skew (0.6x-1.6x) plus volatility-scaled arbitrage entry, together | +11.88 (-0.9) | rejected |
| Volatility-scaled arbitrage entry alone, clamps 0.6-1.6 / 0.8-1.25 / 1.0-1.6 / 0.6-1.0 | 12.12 / 12.57 / 12.77 / 12.41 vs 13.06 | rejected; left as `arb_vol=False` |
| Lead-lag drift 0.05 x (B - 2A): A up, B down | 13.10 (+0.03 vs netting only) | not adopted, within noise |
| Same, opposite sign, and 0.15 | 13.24, 13.03 | within noise either way; sign unsupported |
| Hem's two-part win bonus `win_bonus + win_bonus_order / qty` (v4 and v5), five settings | PnL 12.3-12.6 vs 12.78 (v4); orders 13.1 -> 10.5-12.4; worst session -29 -> -18 | rejected; kept fixed 0.06 |
| Hem v3 ablation (his file, other switches off) | arb-aware skew +0.2, trim to cap +0.1, formula usable share -0.1, adverse filter 0.0; lower `prior_weight` costs orders | arb-aware skew and trim to cap taken to #25 |

## #25 Arbitrage-aware skew and trim to cap in kalp_v5

Mean PnL, 500 sessions per cell, on top of v5 with netting.

| Setting | Demo | Holdout (seeds 21-40) | Tight, 10 RFQs (seeds 21-40) |
| --- | --- | --- | --- |
| netting only | 13.06 | 8.09 | 11.52 |
| + arb-aware skew | 13.35 | 8.63 | 11.41 |
| + trim to cap | 13.09 | 8.20 | 11.63 |
| both | 13.56 | 8.74 | 11.53 |

Decision at the time: both adopted. **Reversed in #26 for arb-aware skew.**

## #26 Arbitrage-aware skew fails at high RFQ volume

A dashboard arena (about 30 RFQs per interval, 200 sessions) showed kalp_v5 with a worst session of -101 against v4's -58. Reproduced in `tools/fast_test.py` with `--rfqs 30`, 4-bot arena, seeds 1-40 x rows 0-960:100. v5 mean / worst session: all on 23.5 / -57.8; arb-aware skew off 26.7 / -18.0; netting off 23.5 / -57.8; trim off 23.4 / -57.4; all off 26.2 / -18.0. The skew change stops leaning against hedged inventory, which hurts when large flow arrives. Decision: `arb_aware_skew=False` in v5. Lesson: check changes at the volume the round will actually have, not only at 3 RFQs.

## #27 Retuning for a crowded field: `kalp_v6_round1`

2026-10-19/20, `tools/fast_test.py`, 8-bot arena (kalp_v5 variant, `sayeed_r1_v2`, kalp_v4, raj_v4, raj_v3, round1_hem_v1, round1_hem_v2, hem_round1_v3), 30 RFQs per interval, `demo_data`. A dashboard arena had Sayeed beating v5 (+28.7 vs +10.5, 65 vs 8 orders). v5 mean PnL / orders (seeds 1-10 unless noted):

| Change to v5 | PnL / orders | Decision |
| --- | --- | --- |
| none | 16.0 / 11 (seeds 1-10); 15.3 / 11.8 (seeds 11-20) | baseline |
| Sayeed's 20-quantile prior | 18.8 / 30 | adopted |
| + `prior_weight` 6 | 20.0 / 28 | adopted |
| + `win_bonus` 0.10 | 20.2 / 31 | |
| + `win_bonus` 0.15 (seeds 1-10 / 11-20) | 27.6 / 39 and 26.5 / 39.5 | **adopted** |
| + `win_bonus` 0.2 / 0.3 (seeds 11-20) | 26.2 / 52 and 31.5 / 70; worst session -75 | not adopted: tail |
| `win_bonus` 0.15 / 0.2 alone, old prior (seeds 11-20) | 22.1 / 40 and 28.6 / 54 | prior still helps at 0.15 |
| `min_profit` -0.01 (quote below break-even) | 19.6 vs 20.0 (no change) | not adopted |
| 4-bot field (v5, Sayeed, raj_v4, hem_v3) | prior 21.1 vs 20.2; Sayeed 11.6 vs 18.4 | consistent |

Result in [kalp_v6_round1.md](round1/kalp_v6_round1.md): better in the crowded fields, including on fresh data (8.3 -> 12.9), worse by 1.3 PnL against two weak rivals.

Note: the earlier win-bonus sweep (#19, 0.06 chosen) used the demo's two weak rivals and does not apply to a crowded field.

## #28 Trim a formula product past its own limit (`trim_own_breach`)

kalp_v6 only trimmed a formula product once it was past `limit_soft` (1.01) x its arbitrage cap. At the demo
limits that band is under one unit, but at a limit of 200 it lets a 2-unit breach sit untouched and be charged
at every interval boundary. The fix adds one branch: any whole lot past the product's own limit is trimmed,
whatever `limit_soft` says. `tools/fast_test.py` with the product limits overridden in memory, against the two
benchmark opponents, 30 RFQs per interval, seeds 1-10 x rows 0-960:40 (250 sessions per cell), same sessions
for off and on. Mean PnL / penalties per session / worst session:

| Limits (A / B) | Data | Off | On |
| --- | --- | --- | --- |
| 50 / 25 (demo) | holdout | +10.35 / 0.00 / -75.5 | identical |
| 50 / 25 (demo) | `example_test_data` | +20.57 / 0.00 / -51.1 | identical |
| 400 / 200 | holdout | +49.79 / 0.00 / -38.3 | identical |
| 400 / 200 | `example_test_data` | +76.64 / 0.16 / -9.5 | +76.80 / 0.00 / -9.5 |
| 1000 / 500 | holdout | +114.99 / 1.86 / -131.9 | +116.70 / 0.00 / -22.1 |
| 1000 / 500 | `example_test_data` | +171.59 / 1.18 / +20.0 | +172.76 / 0.00 / +51.1 |

No cost in fees or orders anywhere; it removes every penalty when limits are large. Adopted in kalp_v6
(default on). No effect in Round 1 if its limits match the demo's.
