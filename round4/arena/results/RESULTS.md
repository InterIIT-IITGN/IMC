# Round 4 arena results (23-bot arena, 100-interval synthetic and 59-interval holdout sessions)

Raw outputs are the .txt files in this folder. Files marked `old_fit` predate the train-only fix (`round4/DATA_POLICY.md`) and are kept for history only.
All other files: fits on rows 0-1800 only, `--mode synthetic` (100 intervals) and `--mode holdout` (rows 2401-3000, 59 intervals).

## Bots
- `kalp_r4_v2` (`round4/strategies/kalp_r4_v2.py`, `final_submission/3089_round4.py`): quote through fair + volume/orders controller + gap-aware hedging + gap arb (arb_frac 0.8).
- Raj's bots (`round4/rivals_team/`): `raj_r4_v3`, `raj_r4_balanced`, `raj_r4_v4` (portfolio optimiser over the 30 legs, profit-funded subsidy).

## Head-to-head, 2 candidates + 21 rivals, 20 sessions per cell, 4 populations x 2 modes (abs limits)
| Bot | Mean pts | Worst cell | Mean PnL/session | PnL rank | Volume rank | Orders rank |
| --- | ---: | ---: | ---: | --- | --- | --- |
| raj_r4_v4 | 1,995 | 1,957 | 46,881 | 1st 8/8 | 1st 7/8 | 1st 8/8 |
| kalp_r4_v2 | 1,835 | 1,830 | 34,201 | 2nd 8/8 | 2nd 7/8 | 2nd 8/8 |

`vol` limits (competitive, hogwar; 16 sessions): v4 2,000 in 4/4 cells, v2 1,830 in 4/4.

## Solo (1 candidate + 22 rivals, 12 sessions per cell, competitive/hogwar/volwar x abs/vol x synthetic/holdout)
Both bots 2,000 in 12/12 cells (first on PnL, volume, orders). v4 has higher PnL (62-68k vs 48-56k synthetic; 29-33k vs 18-20k holdout) and more orders/notional.

## 3 candidates (kalp_r4_v2 + raj_r4_v3 + raj_r4_balanced), 24 sessions, competitive/volwar/hogwar x both modes
kalp_r4_v2 2,000 (6/6 cells); raj_r4_v3 863 (worst 533); raj_r4_balanced 814 (worst 509). Both Raj bots have positive PnL (~3.7-3.9k synthetic) but win far fewer orders in volume-war fields.

## arb_frac sweep (3 copies of v2 in one arena, 100 sessions, old fit): 0.8 -> 1,949; 1.0 -> 1,856; 0.5 -> 1,692.

## Caveats
Rival populations and hidden-limit scales are assumptions. Holdout sessions are capped at 59 intervals and overlap. v4 median call 3 ms, max 7 ms (limit 1 s). v4's fit data was not audited.
