# kalp_v3_round1.py

| | |
| --- | --- |
| File | `strategies/round1/kalp_v3_round1.py` |
| Based on | [`kalp_v2_round1.py`](kalp_v2_round1.md) |
| Status | **current best**, the candidate for submission |
| Created | 2026-10-18 |
| Round | Round 1 (demo data: A settles at its last price, B at `2*A`) |

## In one paragraph

The v2 engine with two changes: the hedge can use the formula product (B) instead of the base (A)
when B's fee less its gap to `2*A` is cheaper, and `win_bonus` goes from 0.02 to 0.06. Against v2 on
identical holdout sessions it wins 3.5 more orders per session at the demo's opponents and 12.3 more against
tight opponents at 10 RFQs, with PnL slightly higher but within noise (+0.9 +/- 1.3 and +3.3 +/- 2.1). The file also
carries three tested-and-rejected options, all off by default: a hedge deadband, hedging only to the
band's edge, and quote skew on net exposure. With every new option off it reproduces v2 exactly (52 of 52
sessions identical).

## Changes from the previous version

| # | Change | Why | Evidence (holdout unless stated, 13 price windows) |
| --- | --- | --- | --- |
| 1 | **Cheapest-leg hedging** (`cheap_leg=True`): net A exposure is hedged with B when `(fee_B -/+ gap) / 2 < fee_A` | Selling B to hedge long A when B trades above `2*A` earns the gap on top of the hedge. With demo fees (A 0.01, B 0.02 = 0.01 per unit of A) B is cheaper whenever the gap points the right way. | PnL **+0.85 +/- 0.24** (`demo_data`, better in 11/13 windows), **+1.58 +/- 0.61** (holdout, 10/13); fees -0.4 to -0.7. `cheap_margin` 0.005 gave the same. |
| 2 | `win_bonus` 0.02 -> **0.06** | Orders filled and customer volume are two of the three rankings. | Orders +3.9 to +4.1 per session; PnL -0.3 to -1.4 vs 0.02 (within noise; table below). |

### `win_bonus` sweep (cheap-leg on, paired against 0.02)

PnL difference by price window (13 windows, mean +/- one standard error) / change in orders won per session.

| `win_bonus` | Holdout, default opponents | Holdout, tight (0.01-0.06) | `demo_data`, default |
| --- | --- | --- | --- |
| 0.02 (absolute) | PnL +10.9, 27.2 orders | PnL +8.0, 14.5 orders | PnL +16.3, 27.3 orders |
| 0.03 | -1.8 +/- 0.8 / +1.9 | -0.4 +/- 0.5 / +1.6 | -0.6 +/- 0.9 / +2.3 |
| 0.035 | -2.8 +/- 1.3 / +2.2 | -0.0 +/- 0.9 / +2.3 | -1.3 +/- 0.7 / +2.7 |
| 0.04 | -2.7 +/- 1.1 / +3.1 | -0.1 +/- 0.9 / +2.8 | -1.4 +/- 0.9 / +3.3 |
| 0.05 | -1.6 +/- 1.3 / +3.8 | +0.4 +/- 1.3 / +3.5 | -1.4 +/- 1.0 / +3.9 |
| **0.06** | **-0.7 +/- 1.4 / +4.0** | **-0.3 +/- 1.3 / +3.9** | **-1.4 +/- 1.1 / +4.1** |
| 0.08 | -1.2 +/- 1.3 / +4.2 | +0.0 +/- 1.6 / +4.8 | -1.5 +/- 1.1 / +4.2 |
| 0.10 | -1.7 +/- 1.4 / +4.2 | -0.1 +/- 2.0 / +5.1 | -1.4 +/- 1.1 / +4.3 |

Earlier single checks at other markup ranges (vs 0.02): 0.0 gave -3.0 to -4.4 orders, and 0.04 gave
+0.4 +/- 0.6 / +1.3 (0.01-0.03) and -0.5 +/- 0.7 / +3.4 (0.03-0.15).

Reading it: against default opponents any bonus from 0.03 up costs about 1 to 3 PnL per session versus
0.02, and the values from 0.03 to 0.10 are indistinguishable from one another on PnL. Against tight
opponents PnL does not move. Orders rise steadily up to about 0.06 and then flatten (0.08 and 0.10 add
0.1 to 0.2 at default opponents, with more PnL variance). Compared directly, 0.06 against 0.035 gave
+2.1 +/- 0.9, -0.2 +/- 0.9 and -0.1 +/- 0.6 PnL with +1.4 to +1.7 orders, so 0.035 is never better.
0.06 was chosen to rank on orders and volume; go back to 0.02 if PnL rank turns out to matter most.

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
| Default opponents (0.03-0.20), 3 RFQs | +9.4 -> +10.3 | +0.9 +/- 1.3 | 27.7 -> 31.2 | 6.11 -> 5.62 |
| Tight (0.01-0.06), 10 RFQs | +17.5 -> +20.9 | +3.3 +/- 2.1 | 56.4 -> 68.8 | 7.23 -> 6.74 |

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
- [ ] `python demo/run_demo.py --bot strategies/round1/kalp_v3_round1.py --check-only` passes.
- [ ] Rename the submitted copy `<team>_round1.py`.

## Revision notes

- 2026-10-18: created from v2; cheap-leg hedging and `win_bonus` 0.04 adopted, deadband and exposure skew rejected.
- 2026-10-18: `win_bonus` swept 0.02 to 0.10 in three scenarios; set to 0.06. Corrected the earlier claim that the bonus
  costs no PnL: it costs about 1 to 3 against default opponents (the first check had compared against v2, not 0.02).
