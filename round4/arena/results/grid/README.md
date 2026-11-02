# Parameter search on the Harsh-style bot (round4/rivals_team/harsh_r4_v1.py)

Files: `oat.jsonl` (one-at-a-time sweep, objective = PnL with a lead-over-rivals factor), `combo.jsonl` (combinations of the best PnL changes),
`vol.jsonl` / `vol2.jsonl` / `vol3.jsonl` (random search of the volume levers, objective = mean of orders and notional relative to the defaults,
PnL floor 90%; the runs were cut short by process loss: 18 + 6 + 5 variants), `final_h2h.json` (shared-arena check).
Setup: 23-bot arena (candidate + `kalp_r4_v2` + 21 rivals), synthetic, 100 intervals, 5 sessions per cell, tuning seeds 100+.

## Findings
- The defaults sit on a plateau: best single change +2.5% PnL (risk 3e-5). Lower risk aversion and a smaller shock weight raise PnL by up to ~6% in combination, but mean larger positions; not adopted.
- Capacity below 1 (-20 to -31% PnL) and a non-zero flow forecast weight (-34 to -46%) hurt a lot.
- Volume levers: `subsidy_cash` (flat cash per order) buys orders, `exchange_weight` toward 1 and lower `subsidy_cash` buy notional.
- Validation on fresh seeds (9000+, solo, 3 populations x synthetic/holdout, 4 sessions per cell): the top tuning-set variant A
  (subsidy_cash 31, subsidy_order 2.85, subsidy_volume 1.22, exchange_weight 0.3, rank_target 1.6, ...) gave +17% orders, +35% notional, -9% PnL
  vs the defaults; the next two tuning-set winners did not hold (+3% PnL with -4% orders; -29% orders).
- Shared arena (defaults, A, Raj-style v5, kalp_r4_v2 in the same sessions): the defaults beat A on orders and PnL and tie on notional, so A's
  solo gain disappears against a strong volume competitor. **Decision: keep the defaults** (`round4/final_submission_harsh/`).
