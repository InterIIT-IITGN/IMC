# Ideas from public IMC Prosperity write-ups (read 2026-11-24)

Read: Frankfurt Hedgehogs (P3 2nd), Linear Utility (P2 2nd), jmerle (P2 9th, P3 25th), Alpha Animals (P3 9th), spacepirate (P3),
Wolves of Muurstraat (P3), Stanford Cardinal (P1 2nd), Une Baguette Fromage (P4 4th), UT team (P4), Ape108 (P4 42nd).
Links at the end.

## What transfers to our game

1. **Pick parameters on plateaus and confirm on a holdout** (Frankfurt, P4 4th, Linear Utility). Our tune8 stage-2 picks mostly
   had t +0.7 to +1.4 (16 seeds, ~20 changes per bot: the best of 20 noise draws shows t ~ +2). On the real second half, tuned
   bhavay -3.1k (t -1.3), harsh -0.5k, sayeed -1.2k; only kalp (+16.0k, t +5.1) and maybe akshit (+3.9k, t +1.4) held.
   Robust across every bot: flow budget x0.7 (+17-21k PnL, t ~ +3, ~13 % fewer fills).
2. **Fair price without other bots' impact** (the "wall mid" / market-maker mid of P2-P4). The R7 family already fits the 50
   legs robustly to all 300 screens, down-weighting screens that carry somebody's impact (`_fair`); kalp has `fade_k`. R8's impact
   half-life is longer (16.8 s vs R7 11.2 s), so the correction is worth more than in R7.
3. **Only the horizon before settlement pays** (ours, prompted by "tidy the book before the end"). Settlement is on the fair price
   ~1.4 intervals after the last match, unimpacted, so holding into settlement is free and flattening only costs fee + impact.
   The existing close (`end_intervals`, `book_stop`) was tuned (close 6/3 or 8/4: +0.5-1.5k). New: `settle_trunc` (E10).
4. **Variance only matters through the eligibility cliff.** Linear Utility fell from 2nd to 26th by not hedging while ahead. We
   are behind (5th, -2,600 with 5,000 left): favour mean PnL.

## What does not transfer

- Basket / ETF arbitrage (P1-P3's main source): our formula gap (~1.8 bps) is below the fee.
- Informed-trader following ("Olivia"): already done per customer id. P4 UT found such signals decay over 15-20 ticks.
- Zero-edge clearing to free limits (Linear Utility +3 %): our customer and book inventory skews do this.
- Exiting when a signal fades (Frankfurt): holding a zero-alpha position is free for us; exiting costs fee + impact.
- Options, conversions, hard-coded fair values: no equivalent.
- Process: the big losses in the write-ups came from limit bugs and backtesters that got the rules wrong (our pre-flight and
  the live-copy backtester cover this).

## Sources

https://github.com/TimoDiehm/imc-prosperity-3 · https://github.com/ericcccsliu/imc-prosperity-2 ·
https://github.com/jmerle/imc-prosperity-2 · https://github.com/jmerle/imc-prosperity-3 · https://github.com/CarterT27/imc-prosperity-3 ·
https://kinshu.co/prosperity-3/ · https://github.com/ashokolarov/prosperity3 ·
https://github.com/ShubhamAnandJain/IMC-Prosperity-2023-Stanford-Cardinal · https://github.com/Durpie-Git/imc-prosperity-4 ·
https://bhavyakansal1.github.io/IMC-UT-Prosperity-Team-Report/ · https://github.com/Ape108/IMC-Prosperity-4
