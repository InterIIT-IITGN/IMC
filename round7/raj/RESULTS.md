# Raj R7 experiments (branch raj_r7)

All runs: Kalp's live-calibrated arena (`round6.sim.arena_pair --round r7 --crowd mixed6 --field war --opts field_scale 4`),
11 paired sessions x 400 intervals, RFQs 0-280, each candidate alone in the same crowd on the same seeds.

## Arena 1 (seeds 8600): two directions vs Kalp's final (`results/arena1.txt`)

| Bot | PnL | vs final (se) | fills | notional |
| --- | ---: | ---: | ---: | ---: |
| Kalp final (F1) | 82.8k | | 3,231 | 8.88M |
| A: book_gamma 1.2 | 78.8k | -4.0k (3.4k) | 2,800 | 8.55M |
| A: order_bonus 12 / vol 3 | 79.6k | -3.2k (4.4k) | 2,910 | 8.61M |
| A: cap_frac 0.99 | 80.2k | -2.6k (4.0k) | 3,290 | 9.14M |
| B: raj_r7_v1 (no bonus smart, 1.5x dumb) | 77.0k | -5.8k (3.5k) | 2,374 | 8.07M |
| B: raj_r7_v1_nosmart | 78.4k | -4.4k (4.5k) | 2,356 | 7.97M |

Nothing beats the final. Customer-aware bonuses cut fills ~27 % and PnL: the quotes already price each customer's alpha.

## Events (seeds 8700; realistic R7 events: 8 per session, 10-interval windows, 1.1-1.5 %, customers do not foresee them)

| Bot | PnL | sd | vs final (se) | fills |
| --- | ---: | ---: | ---: | ---: |
| Kalp final | 85.5k | 25.7k | | 2,849 |
| capacity x0.5 in windows (pad 1) | 86.6k | 27.1k | +1.1k (4.1k) | 2,811 |
| capacity x0.25 | 87.9k | 31.6k | +2.4k (3.8k) | 2,873 |
| capacity x0 | 82.9k | 22.4k | -2.6k (2.7k) | 2,839 |

All within noise, and the PnL sd does not fall either: with ~8 coin-flip events per session the event risk is small next to
the rest of the book. Agrees with Kalp's IDEAS D1/X4. **Keep the final's event settings (off).**

## End of session (seeds 8800, same realistic events)

Kalp's bot ramps positions over the last `end_intervals` (6) to `end_frac` (0.9) x the session limit. Kalp's C2 (100 int,
synthetic) had end_frac 1.0 at +326 (t 4.2), not adopted.

| Bot | PnL | vs final (se) | fills | penalties |
| --- | ---: | ---: | ---: | ---: |
| Kalp final | 79.9k | | 3,725 | 27 |
| end_frac 1.0 | 80.2k | +0.26k (0.17k) | 3,726 | 27 |
| end_intervals 3 | 80.4k | +0.43k (0.39k) | 3,726 | 27 |
| both | 80.5k | +0.62k (0.44k) | 3,726 | 27 |

Small (+0.8 %), same sign as Kalp's C2, no change in flow or penalties. **Candidate: `raj_r7_kA_end.py`** = Kalp final +
end_frac 1.0 + end_intervals 3; organisers' pre-flight passes (same 334 warnings). Worth taking only as a free extra: it
changes no rank on its own.
