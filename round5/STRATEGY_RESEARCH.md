# How to maximise points against a strong field: R5 strategy research (2026-11-06)

Question (Kalp): if every IIT fields a bot like ours, our PnL points shrink and we are already behind in volume / orders. Is it better to
sacrifice one of the three rankings to win the other two? End goal: maximum points, unconventional methods allowed.

## 1. What won points in R4 (official `r4/scoring.csv`, quadratic rule)

| Style | Teams | Mean points | Best | Example |
| --- | ---: | ---: | ---: | --- |
| balanced (PnL points >= 300 and real flow) | 4 | **1,099** | **1,362** | 5709: PnL rank 6 (484) + volume 378 + orders 500 |
| arb-only (< 2,000 orders) | 12 | 574 | 1,289 | 7669: PnL 1st (1,000) + 213 + 77 |
| flow-heavy (PnL points < 300) | 7 | 724 | 1,036 | 7882: 121 + 457 + 457; us (3089): 68 + 417 + 417 = 902 |

- The top 5 took 53% of their points from PnL, 23% from volume and 24% from orders.
- **No team that gave up PnL scored above 1,036.** The cap for a pure-flow team is ~1,000 (two firsts) plus whatever PnL rank its tiny PnL buys.
- The most efficient team was **5624**: near-top PnL (226k, rank 3, 682 points) plus 42k orders bought on cheap products for ~11.5k/session
  (306 points), giving up volume (242). It shows the cheap-orders route: orders cost ~18 each on low-priced products; notional is expensive.
- Rival behaviour per team is now modelled (`round5/sim/fit_rivals.py`, 105k R4 RFQs, per-team fills / cost / price mix reproduced at r > 0.99):
  2259 = volume sniper (57% of its wins on the top price bin, ~30 bps), 2792 / 5624 = order farmers (cheap products only), 5709 / 7882 = buy
  everything, 7669 / 4389 / 9786 / 2152 = arb only.

## 2. The points frontier in R5 (simulated)

Setup: synthflow sessions (history-like customer flow and its price impact), the R4 team-model field. Rival PnL = arb_mult x R4 arb strength x the
session's reference arb, and **arb_mult 1.506 puts the best rivals at about our own PnL (≈ "everyone copies our bot")**; 2.4 and 3.2 = rivals 50%
and 100% better than us. Rival flow aggression x1 (as in R4) and x2 (everyone buys flow harder). Points (PS rule, 23 teams):

| Our strategy | aggression x1: rival arb 1.0 / 1.5 / 2.4 / 3.2 | aggression x2: 1.0 / 1.5 / 2.4 / 3.2 | PnL / orders / notional (x1) |
| --- | --- | --- | --- |
| PnL only (no flow subsidy) | 1000 / 1000 / 444 / 111 | 1000 / 1000 / 510 / 145 | 1.09M / 0 / 0 |
| **v2** (budget 15%) | 2000 / 2000 / 1184 / 1036 | 1658 / 1583 / 966 / **728** | 930k / 3,021 / 68M |
| flow x2 (budget 30%) | 2000 / 1580 / 1057 / 1020 | 2000 / 1580 / 1145 / 1036 | 756k / 3,982 / 89M |
| flow x4 (50%) | 1580 / 1145 / 1020 / 1020 | 1580 / 1145 / 1036 / 1020 | 535k / 4,451 / 98M |
| **flow MAX** (90%: PnL sacrificed, still > 0) | 1009 / 1002 / 1002 / 1002 | 1020 / 1002 / 1002 / 1002 | 96k / 4,610 / 102M |
| orders only (lam_v 0) | 1828 / 1828 / 1011 / 884 | 1692 / 1663 / 990 / 745 | 936k / 5,147 / 12M |
| orders only MAX | 1534 / 1137 / 974 / 974 | 1909 / 1312 / 904 / 888 | 559k / 7,410 / 34M |
| volume only (lam_o 0) | 2000 / 1580 / 1057 / 1020 | 1821 / 1401 / 932 / 841 | 754k / 1,811 / 82M |

Findings:
1. **Sacrificing PnL entirely gives a hard floor of ~1,000 points** (first in volume and orders whatever the rivals do, PnL kept positive by
   construction since the budget is a share of realised PnL). It can never exceed ~1,020: it is insurance, not a winning strategy.
2. **Specialising in one flow ranking never beats buying both.** Orders-only gives up ~150-300 volume points for little PnL.
3. When our PnL can be near the top (rival arb <= 1.5x), PnL points are worth up to 1,000 and the balanced bot is best (1,580-2,000).
4. When rivals clearly out-earn us (2.4-3.2x), our PnL rank falls to 8-21 and PnL points vanish anyway; then **more flow** is better.
5. The robust optimum (refined grid, 27 settings): **budget 30%, lam_o 30, lam_v 3,750 ("v3")**: mean 1,263 over the pessimistic cells (v2 1,250),
   **worst case 1,010 (v2 728)**, mean over the optimistic cells 1,838 (v2 1,810).

Confirmation on the history holdout and synth (24 cells: 3 sources x 2 aggressions x 4 rival-arb levels):

| Bot | mean | worst | pessimistic mean | aggression x1 / x2 |
| --- | ---: | ---: | ---: | --- |
| v2 (15%) | 1,260 | 603 | 1,122 | **1,426** / 1,095 |
| **v3 (30%, lam 30 / 3,750)** | **1,330** | **963** | **1,191** | 1,285 / **1,374** |
| live rank controller (3 variants) | 1,265-1,279 | 956 | 1,120-1,139 | ~1,277 / ~1,277 |

v3 gives up ~140 points if rivals bid exactly like R4 and gains ~280 if they bid twice as hard. **Submission switched to v3.** A live controller
(raise spend when a rival's tallies are close) did not beat the static setting: it overspends in the R4-like field.

## 3. Unconventional levers checked

| Lever | Verdict |
| --- | --- |
| Give up PnL, win both flow rankings | ~1,000-point floor; only optimal if we expect PnL rank > ~12 (then flow x2-x4 is as good and keeps upside) |
| Give up volume, farm orders (5624 style) | worse than buying both in every R5 cell; volume is cheap on giant products for a formula-priced dealer |
| Give up orders, snipe volume (2259 style) | equal to flow x2 at aggression x1, worse at x2 |
| Eligibility gate (positive average PnL) | every flow budget is a share of realised PnL, so PnL stays > 0 by construction; no gain from exploiting it |
| Dense-rank ties | not exploitable (ties share the higher rank only when values are equal) |
| Customer-flow drift (price impact of smart/dumb RFQs) | the big lever: +400-500 points while rivals do not use it; online-learnt so it switches itself off if absent |

## 4. Still open (for R6-R9)

- The R4 top cluster's extra ~50k/session is largely explained: they traded the **slowly decaying smart minus dumb flow** (R4 live: t 9.5 for
  predicting base moves; 7669's base exposure correlates +0.54 with it). In R5 the same information sits in the last two intervals, which our bot
  uses. Expect the leaders to exploit R5's flow too: the rival arb 2.4-3.2x cells are the realistic ones, which is why v3's robust budget was chosen.
- Rivals' R5 flow aggression is the key unknown: watch the live tallies in R5's results to choose R6's spend.
