# F3: where to spend edge to win volume and orders points

Bot: `round2/candidates/pts_f3_00_lambda.py` = kalp_r2_v4 (defaults reproduce v4 exactly: max PnL difference 0.0 over 6 sessions)
plus a shadow value per fill. The price now maximises `P(win) x (q x edge + bonus)` with
`bonus = prod_w x size_w x (lam_o + lam_v x q x mid / 1000)`:
- `lam_o`: PnL units we would pay per RFQ filled (the ORDERS ranking). A fixed per-order bonus is relatively larger for small
  orders, so it tightens small orders most automatically.
- `lam_v`: PnL units per 1000 of notional (the VOLUME ranking); favours E and C (high price), big sizes.
- `neg_allow`: how far below the reservation price (per unit, x product vol) we may quote. None = never below the floor.
- `prod_w`, `size_w`: multipliers on the bonus per product / size. `bias_prod`, `bias_size`: plain post-hoc offsets.

Harness: `round2/notes/f3_pts_bonus.py` (adds the +28/session arb cushion to our PnL before scoring, from the same sessions as
the raw score; paired differences vs the first bot). `round2/notes/f3_breakdown.py`: per (product, size) fills and edge.
Populations: points.py `r1like, competitive, hogwar, sleepy` plus ours in f3_pts_bonus.py `arbheavy, tightmm`.

## Which populations discriminate

- `sleepy`: every setting ranks 1st/1st/1st (183 points). Useless.
- `r1like`, `hogwar`: the through-the-mid hogs lose 130+/session in R2 volume, become ineligible and drop out of the volume and
  orders rankings. With a cushion everyone is within ~2 points (167-180). Useless for ranking settings, but a warning:
  if real hogs also arb, they stay eligible and the field is much harder than this.
- `competitive` (6 learners, 5 formula-tight, 4 mid-fixed, 3 skew-MM, 3 gap-arb, 1 mild hog): all teams earn ~0-10 PnL,
  our volume and orders rank is 4-5 with v4. This is the only discriminating one at first; arbheavy and tightmm added for confirmation.

## Screen 1 and 2 (3 rounds x 20 sessions, competitive population, points with +28 cushion; noise about +-15)

| Setting | points | orders (20 sessions) | avg PnL raw | rank V / O |
| --- | ---: | ---: | ---: | --- |
| v4 | 104 | 401 | 6.2 | 5 / 5 |
| lam_o 0.05 | 105 | 457 | 0.2 | 5 / 5 |
| lam_o 0.1 | 149 | 463 | 5.6 | 5 / 5 |
| **lam_o 0.2** | **158** | 488 | 7.0 | 4 / 4 |
| lam_o 0.4 | 146 | 557 | -13.2 | 4 / 4 |
| lam_v 0.03 / 0.05 / 0.08 / 0.2 | 148 / 104 / 153 / 143 | 426-489 | 0 to 3 | 5 |
| lam_o 0.15 + lam_v 0.03 | 156 | 487 | 2.9 | 5 / 5 |
| lam_o 0.4, size_w {2: 1.5, 10: 0.5} | 157 | 537 | 3.8 | 5 / 4 |
| lam_o 0.3, prod_w E 1.5, A/B 0.5 | 155 | 529 | -4.6 | 5 / 4 |
| lam_o 0.2, neg_allow 0.02 | 99 | 2562 | -14.1 | 1 / 1 (but not eligible in 2/3 of rounds) |
| bias_prod -0.03 on every product (blanket tightening) | 99 | 888 | -20.7 | 3 / 3 |

## Findings so far

1. **v4's expected-profit optimum is flat in price.** lam_o 0.2 moves orders 401 -> 488 (+22%) and raw avg PnL 6.2 -> 7.0
   (no loss). The first few ticks of tightening are nearly free; the cost appears only below about lam_o 0.4.
2. **Blanket tightening is the wrong tool**: bias -0.03 wins 2.2x the orders but loses PnL rank and eligibility (99 points).
3. **Going through the reservation price (neg_allow) wins the most flow but costs more than the cushion pays for**
   (-14 raw average over 20 sessions). The cliff is real: avg PnL <= 0 means zero points. Screening rounds of 20 sessions make
   the cliff look sharper than in the real 100-session round (se of the average is 2.2x larger here).
4. **lam_v alone does nothing visible.** Notional is already dominated by the 10-lots of E/C/D that v4 wins.
5. Where v4 wins (r1like, 4 sessions): C, D, E at sizes 4 and 10 (win 3-7.5% of RFQs, edge 0.01-0.08 per unit); A and B almost never
   (hogs quote through the mid on the cheap products). Edge per unit is highest on E.
