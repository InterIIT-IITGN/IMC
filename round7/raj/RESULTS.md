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

## Kalp's new final vs Sayeed's bot (2026-11-19)

Kalp's new final `final_submission/3089_round7.py` = `kalp_sayeed_r7` = Sayeed's `round7/sayeed/sayeed_r7.py` plus Kalp's
parts behind switches, all OFF by default ("with every switch off the bot is Sayeed's"); always on: numpy BLAS pinned to one
thread, GC pauses at the interval start, caps 5 % tighter per max-risk breach from the 3rd (no effect without breaches).

**Trading: identical.** Paired arena (mixed6, war x4, version_on_trade, 11 x 400, seeds 9100): kalp_new_final, Kalp's faster
`strategies/kalp_sayeed_r7.py` and sayeed_r7 all 129,208 PnL (se 12.6k), 5,780 fills, 14.3M notional, 0 penalties, 0 breaches.
Control (2 x 40, seeds 9300): Kalp's previous final F1 -8.0k (se 2.2k) vs both, so the arena does separate bots.
Replay of one recorded worst-case session (280 RFQs every interval, 60 intervals, 18,423 callbacks): **0 output mismatches**.

**Speed (same replay, ms, BLAS single-threaded in the replay):**

| bot | on_market mean / max | quote mean / max | hedge mean / max |
| --- | ---: | ---: | ---: |
| sayeed_r7 | 1.18 / 3.1 | 1.55 / 2.1 | 0.01 / 0.2 |
| 3089_round7.py (Kalp final) | 1.33 / 3.7 | 1.62 / 2.3 | 0.09 / 0.2 |
| kalp_sayeed_r7 (fast) | 1.02 / 4.0 | 0.94 / 1.3 | 0.04 / 0.6 |

All far inside the 1 s limit. Live difference: Sayeed's file does not pin numpy's BLAS (E48: threaded BLAS made callbacks
3-4x slower) and has no breach-tightened caps; Kalp's final has both. Use Kalp's final (or the fast build after its real-time check).

## 23-bot shared arena (Harsh's `round7/harsh/arena23.py`, field r6like, gen r7, 12 x 400, seeds 93000; `results/arena23_main.*`)

Team seats: harsh_r7_v1 (Harsh's new bot), kalp = Kalp's new final (`3089_round7.py`, features off), **kalp_feat = the same file
with Kalp's fade (fee + 2 bps) and book controller (bk_from 40) on**, raj = raj_r7_kA_end, sayeed = sayeed_r7; 18 R6-modelled
rivals (x_starter dropped to keep 23).

| # | bot | PnL / session (se) | p(loss) | fills | notional | points (bootstrap) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | **harsh_r7_v1** | **33.3k (6.3k)** | 0.08 | 3,570 | 10.4M | **5,000 (4,995)**, 1st in all three, P(1st) 1.00 |
| 2 | kalp final (features off) | 27.3k (7.9k) | 0.17 | 2,553 | 9.2M | 4,473 (4,501) |
| 3 | sayeed_r7 | 22.2k (6.4k) | 0.17 | 2,309 | 8.6M | 3,974 (4,056) |
| 4 | kalp_feat (fade + book controller) | 8.2k (10.6k) | 0.42 | 2,617 | 8.9M | 3,892 (2,948, sd 1,654) |
| 5 | x_exbig (8511-like) | 16.0k | 0.33 | 0 | 0 | 1,890 |
| 6 | raj_r7_kA_end (Kalp's old engine) | -23.8k | 0.83 | 641 | 3.0M | 0 (ineligible) |

- kalp and sayeed are the same trading logic: their 5k gap is seat / crowd noise (se ~7k).
- Kalp's features cost ~19k/session here and raise the risk (p(loss) 0.42, bootstrap points 2,948): keep them OFF.
- Every bot on Kalp's old engine (raj kA_end, x_port, x_flowA) loses money in this field; the screen-priced book family wins.
