# sayeed_r1_v5 (Round 1 pick)

| | |
| --- | --- |
| File | `strategies/round1/sayeed_r1_v5.py` |
| Based on | `sayeed_r1_v4.py` on the `sayeed` branch (v3 + selective, calibrated pre-hedging) |
| Changes | markout filter off (`use_adverse=False`); price discovery (`probe=True`) |
| Evidence | `eval/ROBUST_RANKING.md`, `eval/ROUND_EVAL.md` |

## Why

The robust demo-dealer test (`eval/robust.py demo`) showed v4 collapsing against the kit's example dealers at 36 RFQs per interval: +43 per session, against about +75 for raj/kalp bots. Two causes:

1. **The markout filter reacted to noise.** It widens quotes on a (product, side, size) whose post-fill price moves look reliably negative.
   - With hundreds of fills a session its tests produced false alarms. v4 declined about 35% of RFQs, nearly all on the side customers buy from us.
   - The one real signal it could be catching is weak: the B − 2A gap's correlation with A's next move is 0.03–0.045 in the demo data (not significant) and zero in the fitted model.
2. **Under-charging when we win almost everything.** A win only says the rivals were above our price, so the auction learner never learns how much more we could charge. v4's average markup was 0.023, against raj's 0.043.

## What changed

- `use_adverse=False`: the markout filter is off.
- **Price discovery.** For each (product, side), after every customer result on an order we quoted:
  - if the win rate since the last update is above `probe_hi` (0.85), the side's extra markup rises by `probe_step` (0.006 × the product's scale);
  - below `probe_lo` (0.6) it falls by twice that; it's capped at `probe_max` (0.15).
  - In a crowded field our win rate is far below 0.6, so it stays at about 0.
- `probe_min_obs=1` (react after every result) was chosen on a separate tuning set (`data/synth_tune1.csv`): +2.0 PnL at 3 RFQs vs the example dealers, no change at 36.

## Evidence (new price files `data/synth_check1-3.csv`, not used for any choice)

| Test | v4 | v5 |
|---|---|---|
| Crowded field (one of ours + 14 stand-ins), 3 RFQs | 165 exp. pts (1st), +8.51 | 164 (1st), +8.53 |
| Crowded field, 36 RFQs | 139 (2nd), +7.01 | 124 (5th), +5.77 (−1.2 ± 1.9) |
| vs example dealers, 3 RFQs (8 bots) | +9.80, P(1st) 0% | **+12.63**, P(1st) 34% |
| vs example dealers, 36 RFQs | +42.6, 262 orders | **+74.2**, 339 orders |

Also unchanged: 0 crashes, max call 55 ms at 36 RFQs.

**Weakness left:** at 36 RFQs against weak dealers, kalp_v4 wins more orders (376 vs 339) for the same PnL, and we pay about 3 more in fees per session.
