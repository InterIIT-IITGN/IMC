# bhavay_r4_bot (Round 4)

**Status: a small, regime-dependent variation of Harsh's bot, not a clear across-the-board improvement; see the paired table below.**

File: `round4/strategies/bhavay_r4_bot.py`. It is **Harsh's `harsh_r4_v1` plus one addition: an online estimate of how fast the price/formula gaps revert.** Everything else
(settlement rules compiled exactly, mean-variance book over executable lots, funded and rank-aware RFQ pricing, clearing-price learners, flatten fallback) is Harsh's code, unchanged.

## Why this and not a bigger rewrite
- Cross-team evaluations (Raj's shared arena, Harsh's 23-team evaluator, Kalp's arena) all rank Harsh's bot first; it earns about 2x the PnL of Kalp's and Raj's bots and wins volume and orders.
  No bot in any simulator can score above 2000, and Harsh's already does in the standard fields, so points cannot separate better from best. Margins and stress cells can.
- Its book already sits at about 95% of the formula products' interval limits (measured, `out/r4/util.py` logic: mean |position| / interval limit = 0.95 on P031-P200). Profit is bounded by
  limits and gap reversion speed, so there is little to gain from a bigger book. The remaining risk is that live gaps differ from the training history (R3 lesson: the simulator
  predicted PnL rank 1, live was about 11th).

## The addition
The reversion forecast is `(fair - exchange) * (1 - phi**h)` with phi fixed at the training value 0.933. The new code keeps the pooled lag-1 autocorrelation of the normalised gaps of the 170 formula
products, tick by tick (about 1,000 ticks x 170 products per session), shrinks it toward the training phi (prior weight 40 ticks) and shifts every product's phi by the difference (capped at +-0.15).
- Training dynamics: estimate stays at the prior, behaviour equals Harsh's (checked below).
- Slower reversion (down to a random walk): the book stops chasing gaps mid-session; the closing window (full reversion to the formula at settlement, end limits) still captures the gap.
- Faster reversion: trades the gaps harder.
Parameters: `adapt_phi=True`, `phi_prior_ticks=40`, `phi_shift_cap=0.15`; set `adapt_phi=False` to get Harsh's bot exactly.

## Results (all synthetic; rival populations are assumptions)
Harsh's evaluator (`round4/analysis/evaluate_harsh_r4.py`, field `adversarial` = Raj v4, Kalp v2 and 20 barrier-basis rivals), 24 paired sessions per cell, seed 72000, same seeds for both bots
(`R4_BOT=...` selects the candidate; stresses `phi_walk` / `phi_slow` / `phi_fast` override the gap persistence to 1.0 / 0.985 / 0.8):

| gap dynamics | bot | linear pts | mean PnL | worst session | PnL / vol / orders rank | orders per session |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| training (0.93) | harsh | 2000 | 128,615 | 120,355 | 1/1/1 | 2020 |
| | bhavay | 2000 | 128,565 | 120,507 | 1/1/1 | 2024 |
| random walk (1.0) | harsh | 1824 | 7,221 | -374 | 1/7/1 | 420 |
| | bhavay | 1971 | 6,028 | -1,053 | 1/2/1 | 719 |
| slow (0.985) | harsh | 1435 | 52,708 | 42,378 | 14/1/1 | 1385 |
| | bhavay | 1435 | 53,669 | 44,657 | 14/1/1 | 1598 |
| fast (0.8) | harsh | 2000 | 228,697 | 215,782 | 1/1/1 | 2298 |
| | bhavay | 2000 | 231,507 | 219,208 | 1/1/1 | 2276 |

Raj's independent generator (`round4/sim/arena.py` in `raj_r4`; Harsh, bhavay and Kalp's final bot together, 4 sessions per scenario, 100 intervals; tiny samples):

| scenario | harsh PnL | bhavay PnL | harsh worst / losing | bhavay worst / losing | Kalp PnL |
| --- | ---: | ---: | --- | --- | ---: |
| non-reverting basis | 7,328 | 7,418 | -1,437 / 1 of 4 | +3,486 / 0 of 4 | -107,356 |
| fit | 95,804 | 96,734 | 87,315 / 0 | 87,841 / 0 | 57,625 |
| volatile | 241,533 | 241,987 | 216,503 / 0 | 216,229 / 0 | 140,070 |

Kalp's arena (`round4/arena/arena.py`, competitive / volwar / hogwar x synthetic / holdout x abs / vol limits, 30 intervals, 6 sessions): 2000 in all 12 cells for both bots, mean PnL 35,340 (bhavay) vs
35,304 (harsh). The reserved holdout was used here only to run frozen bots, not to tune. Contract tests (11) and the organisers' pre-flight pass.

## Paired comparison (bhavay minus harsh, same 24 seeds per cell; added after a challenge to the first summary)

| gap dynamics | PnL diff (se) | orders diff | exchange fees diff | verdict |
| --- | ---: | ---: | ---: | --- |
| training (0.93) | -51 (255), t -0.2 | +4 | +58 | no difference |
| random walk (1.0) | -1,193 (829), t -1.4 | +299, t 8.3 | -1,997 | more customer flow, PnL not better; worst session -1,053 vs -374 |
| slow (0.985) | +961 (720), t 1.3 | +214, t 4.5 | -3,512 | orders clearly up, PnL not significant |
| fast (0.8) | +2,810 (536), t 5.2 | -22 | +5,224 | small clear PnL gain (1.2%) |

## Read this before relying on it
- **It is not an improvement in everything.** On the training dynamics it is identical to Harsh's bot. Its points gain in the random-walk case comes from a better volume/orders rank (it trades the
  exchange much less and wins about 70% more customer flow), not from PnL: PnL there is lower (not significantly) and the worst session is worse. Only the fast-reversion PnL gain is statistically clear.
  The earlier statement "never hurt" was wrong; the 4-session numbers from Raj's generator are too few to support any claim about losing sessions.
- Net: a small, regime-dependent change. Whether to prefer it over `harsh_r4_v1` depends on how much weight the team puts on live gaps reverting more slowly than in the history.
- Both bots show intermittent "stops" (a call over the 1 s limit) when this machine is loaded: Harsh 8 stops in one of three 12-cell runs, bhavay 5 in one of three. Typical calls take 30-85 ms.
- At phi = 0.985 both bots finish 14th on PnL (rivals with fixed entry thresholds earn more because gaps are twice as large); both spend on volume/orders and win those two rankings (1435 linear points).
  A spending rule that responds to the PnL rank would need the rivals' PnL, which a bot cannot see.
- Not tried: using the smart/dumb customer labels as alpha (Harsh measured t = 1.2 and left it out), Kalp's trend ideas (no drift in P001-P030), a different optimiser.
- Everything is simulated; rival fields, hidden customer limits and live gap behaviour are assumptions. The data policy (`round4/DATA_POLICY.md`) was respected: no parameter comes from dev or holdout rows.
