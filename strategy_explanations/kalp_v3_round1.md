# kalp_v3_round1.py

| | |
| --- | --- |
| File | `strategies/kalp_v3_round1.py` |
| Based on | [`kalp_v2_round1.py`](kalp_v2_round1.md) |
| Status | **current best**, the candidate for submission |
| Created | 2026-10-18 |
| Round | Round 1 (demo data: A settles at its last price, B at `2*A`) |

## In one paragraph

The v2 engine with two changes: the hedge can use the formula product (B) instead of the base (A)
when B's fee less its gap to `2*A` is cheaper, and `win_bonus` goes from 0.02 to 0.04. Against v2 on
identical holdout sessions it wins 2.7 more orders per session at the demo's opponents and 8.5 more against
tight opponents at 10 RFQs, with PnL unchanged within noise (-1.1 +/- 1.1 and +3.1 +/- 1.9). The file also
carries three tested-and-rejected options, all off by default: a hedge deadband, hedging only to the
band's edge, and quote skew on net exposure. With every new option off it reproduces v2 exactly (52 of 52
sessions identical).

## Changes from the previous version

| # | Change | Why | Evidence (holdout unless stated, 13 price windows) |
| --- | --- | --- | --- |
| 1 | **Cheapest-leg hedging** (`cheap_leg=True`): net A exposure is hedged with B when `(fee_B -/+ gap) / 2 < fee_A` | Selling B to hedge long A when B trades above `2*A` earns the gap on top of the hedge. With demo fees (A 0.01, B 0.02 = 0.01 per unit of A) B is cheaper whenever the gap points the right way. | PnL **+0.85 +/- 0.24** (`demo_data`, better in 11/13 windows), **+1.58 +/- 0.61** (holdout, 10/13); fees -0.4 to -0.7. `cheap_margin` 0.005 gave the same. |
| 2 | `win_bonus` 0.02 -> **0.04** | Orders filled and customer volume are two of the three rankings. | PnL unchanged at every opponent markup range tried; orders +1.3 to +3.4 per session (table below). |

### `win_bonus` across opponent markups (holdout, cheap-leg on, vs 0.02)

| Opponents' markup | 0.0: PnL / orders | 0.04: PnL / orders | 0.06 | 0.08 |
| --- | --- | --- | --- | --- |
| 0.01-0.03 | -0.3 +/- 1.4 / -3.5 | +0.4 +/- 0.6 / +1.3 | | |
| 0.01-0.06 | -0.8 +/- 1.0 / -3.0 | -0.1 +/- 0.9 / +2.8 | -0.3 +/- 1.3 / +3.9 | +0.0 +/- 1.6 / +4.8 |
| 0.03-0.15 | -0.2 +/- 1.1 / -4.4 | -0.5 +/- 0.7 / +3.4 | | |
| 0.03-0.20 (demo) | | | | +0.35 +/- 1.2 / +3.8 (vs final config) |

No PnL difference is distinguishable from noise, so the markup learner is robust to opponent tightness and
the bonus mostly buys orders. 0.08 looked free too but was only tried in two settings; 0.04 is the
conservative choice.

## Tested and rejected (left in the file, off)

| Option | Result | Why it fails |
| --- | --- | --- |
| `hedge_band` 2 / 4 / 8 / 16 (leave net exposure up to the band unhedged) | `demo_data`: -2.0 +/- 0.7, -3.0 +/- 0.8, -4.7 +/- 2.2, -5.4 +/- 5.0; holdout band 2 / 4: +0.5 +/- 0.4, -0.1 +/- 1.0 | It saves only 0.04 to 1.2 in fees: most fees are the arbitrage's A legs, which must be traded anyway. The residual exposure is not random: the B - 2A gap weakly predicts A's next few moves (corr 0.03 to 0.07, same sign in both files), and residual exposure is short A exactly when the gap says A will rise. |
| `hedge_to_edge=1` (hedge only back to the band's edge) | band 4: -8.9 +/- 2.4; band 8: -13.7 +/- 5.8 (`demo_data`) | Same, with the exposure carried permanently. |
| `exposure_skew` 0.05 (skew quotes by net base exposure) | +0.13 +/- 0.16 | Net exposure is ~0 whenever `quote()` runs, because everything is hedged at once: nothing to skew on. Only useful together with a band. |
| `inventory_skew` 0 or 0.10 (existing own-position skew, default 0.04) | 0: +0.5 +/- 1.0 (`demo_data`), +2.1 +/- 2.2 (holdout); 0.10: -1.1 +/- 1.2, 3.3 fewer orders | Not distinguishable from noise; left at 0.04. |

The session-length factor in the original deadband idea (`|position| x vol x time left > fee`) cannot be
used: the bot does not know how many intervals remain (only `closes_at` for the current one and `closing`
for the final window). `closing_band` exists for the final window but was not tested separately.

## Speed

`quote()` worst case 12 ms at 100 RFQs and 8 ms at 500 (in-process benchmark, 40 intervals, models filled
to their caps); 54 ms with `risk_aversion` on. Two live sessions at `--rfqs 100 --interval 5` (holdout,
seeds 1 and 2): no `SLOW`, 0 late messages, 0 rejects, about 1,000 orders won each, PnL +101 and +159.

## Results against v2

Paired, holdout data, seeds 1-4 x start rows 0-960:80 (52 sessions, 13 windows), `--jobs 5`.

| Scenario | PnL v2 -> v3 | Difference (by window) | Orders v2 -> v3 | Fees |
| --- | --- | --- | --- | --- |
| Default opponents (0.03-0.20), 3 RFQs | +9.4 -> +8.3 | -1.1 +/- 1.1 | 27.7 -> 30.3 | 6.11 -> 5.57 |
| Tight (0.01-0.06), 10 RFQs | +17.5 -> +20.6 | +3.1 +/- 1.9 | 56.4 -> 65.0 | 7.23 -> 6.60 |

Not yet run: v3 vs v2 at 5 s intervals, against a mirror opponent, and in a no-formula round.

## Known weaknesses and risks

All of v2's open items still apply (see [kalp_v2_round1.md](kalp_v2_round1.md#known-weaknesses-and-risks)). Also:

- **Cheap-leg hedging depends on the fee structure.** It compares fees live, so it switches itself off if
  B's fee per unit of A exposure exceeds A's by more than the gap.
- **The lead-lag (gap predicts A) is weak** and was found on the two demo files only. Check it on the
  round's data; if it is strong, it is worth exploiting directly (hedge a little more than the exposure in
  the direction the gap points), which was not tried.

## Before submitting

- [ ] Paste the round's `settlement_rules.csv` into `SETTLEMENT_RULES`.
- [ ] Check the round's limits and fees against what we tested (demo: A 50/50, B 25/25, fees 0.01 and 0.02).
- [ ] `python demo/run_demo.py --bot strategies/kalp_v3_round1.py --check-only` passes.
- [ ] Rename the submitted copy `<team>_round1.py`.

## Revision notes

- 2026-10-18: created from v2; cheap-leg hedging and `win_bonus` 0.04 adopted, deadband and exposure skew rejected.
