# F1: arb + market making (kalp_r2_v5), experiment notes

Objective: competition points (avg PnL rank x100, customer volume rank x50, customer orders rank x50; zero if avg PnL <= 0).
All runs: synthetic prices, 20 intervals x 50 RFQs. `run.py` = single bot vs the scenario field; `points.py` = 23-team pit.

## 2026-10-23: v5 first build (v4 + arb mixin from hyb_05, quoting layer sees non-arb inventory, limits shifted by arb_pos)

`kalp_r2_v5.py` is assembled from kalp_r2_v4.py + the hyb_05 arb mixin; `arb=false` reproduces v4 exactly
(60 sessions, medium/clean: 211.23 both, identical edge/inv).

60 sessions, paired, seeds 1-60 (arb_frac 0.8, arb_thr 0.10):

| scenario | v5 mean | v4 mean | v5 edge | v4 edge | v5 exch | pure arb |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| medium / clean | 175 | 211 | 144 | 164 | 15.2 | 28.0 |
| medium / heavy | 657 | 732 | 93 | 107 | 8.6 | 28.0 |
| tight / clean | 85 | 92 | 63 | 76 | 24.0 | 28.0 |
| mixed / clean | 66 | 84 | 33 | 44 | 21.2 | 28.0 |
| mixed / heavy | 501 | 511 | -6 | 1 | 14.3 | 28.0 |

(Two "quote() took 1868 s" stops in tight/clean hit v4 and v5 identically: the host machine paused mid-run. Not a bot issue.)

Finding: the arb adds +9 to +24 but costs 6-20 of quoting edge: net about zero. Capacity is shared.

## Arb capacity share (medium/clean, 60 sessions, v5 reserve by arb_pos)

| arb_frac | mean | edge | exch | fees |
| --- | ---: | ---: | ---: | ---: |
| off | 211 | 164 | -0.3 | 0.0 |
| 0.3 | 206 | 157 | 7.5 | 5.7 |
| 0.6 | 183 | 149 | 15.9 | 12.0 |
| 1.0 | 167 | 137 | 14.4 | 19.8 |

The arb inside v5 saturates at ~15 (standalone 28) while edge keeps falling.

## Diagnosis (one session, seed 5, arb_frac 1.0, field none)

v5's mean |target - arb_pos| over legs was 4.8 units; at the end the arb held 6 of its 25 target units of C because quoting
inventory already sat in C (actual C +25 = arb 6 + quoting 19). Quoting inventory squats on the legs the arb still has to build.
Note on accounting: `exch` in run.py output includes the penalty guard's trades, which mirror an inventory gain
(selling a long that later gained shows as negative exch), so a negative exch is not necessarily an arb loss.

Fix tried: shift the quoting layer's limits by the arb TARGET (direction x size) instead of arb_pos (`reserve_target`, default on).

## Result of the reserve-target fix (medium/clean, 60 sessions)

`reserve=target` barely helped: arb_frac 1.0 exch 14.4 -> 15.9, edge 137 -> 134, mean 167 -> 169.

## Arb-leg PnL measured separately from the penalty guard (24 sessions, `arb_probe.py` in the scratchpad)

The `exch` column mixes arb legs with penalty-guard trades (guard trades mirror an inventory gain), so I logged the arb legs only:

| bot | arb-leg PnL | units | fees | end shortfall vs target |
| --- | ---: | ---: | ---: | ---: |
| pure arb | 28.8 ± 2.2 | 1268 | 19.0 | 0 |
| v5 reserve=target, frac 1.0 | 19.4 ± 5.1 | 1252 | 18.7 | 7.5 |
| v5 reserve=pos, frac 1.0 | 21.5 ± 5.6 | 1249 | 18.6 | 9.2 |

Which legs were blocked (12 sessions, v5 frac 1.0): E 98 leg-updates, D 76, A 41, C 27, B 7; in every sampled case the actual
position sat at the INTERVAL limit (E -40 of 40, D +50 of 50) with quoting inventory pointing the same way as the arb leg. Reserving for
the arb's current direction fails because it flips direction and quoting builds inventory before the arb needs the room.

## Symmetric reservation (reserve="sym", default)

Interval limits seen by the quoting layer shrink by the arb's POTENTIAL size on BOTH sides (so no flip can be blocked); end limits
shift by the directional arb target. Arb-leg PnL: frac 0.5: 14.5 ± 1.5, 0.8: 24.2 ± 2.5, **1.0: 28.6 ± 3.0** (pure arb 28.8). Linear in the share.

Cost to quoting (60 sessions, clean customers, reserving all products): edge medium 164 -> 146 / 132 / 117 (frac 0.5 / 0.8 / 1.0),
tight 78 -> 65 / 57 / 46.

## Which gaps to arb (frac 1.0, reserving only touched products)

| arb gaps | medium: edge / arb PnL / fees | tight: edge / arb PnL / fees |
| --- | --- | --- |
| none (= v4) | 164 / 0 / 0 | 78 / 0 / 0 |
| C, D, E | 117 / 28.8 / 19.9 | 46 / 28.2 / 19.9 |
| **C, D** | 118 / 29.1 / 14.2 | 47 / 28.7 / 14.2 |
| E only | 122 / 8.2 / 8.8 | 50 / 7.2 / 8.8 |

The E gap adds nothing once C and D are arbed (same PnL, fewer fees) and it ties up E, C and D. Default `arb_gaps="CD"`; the
reservation is computed from the legs the arb can touch (`_arb_potential`), so E is not reserved.

After that change (60 sessions, clean customers): v4 edge 164 (medium) / 78 (tight); v5 frac 1.0 edge 131 / 57 plus arb +29 / +28
= 160 / 86 total vs v4 (164 / 78): the arb now costs about what it earns in medium and wins in tight; frac 0.7 edge 148 / 67, arb +19.8 / +19.5.

## Arb entry threshold (pure arb, 80 sessions)

thr 0.05: 19.8, 0.07: 25.0, 0.09: 27.9, 0.10: 28.0, 0.11: 26.9, 0.13: 27.8, 0.16: 24.7 (se ~1). Flat optimum 0.09-0.13; keep 0.10.

## Points, first look (3 rounds x 20 sessions, populations r1like / competitive; before the symmetric reservation, reserve=pos)

| bot | r1like points (elig%) | competitive points (elig%) |
| --- | --- | --- |
| v5 frac 0.3 | 177.6 (100) | 48.2 (33) |
| v4 | 174.9 (100) | 50.5 (33) |
| v5 frac 0.6 | 158.9 (100) | 93.7 (67) |
| v5 frac 1.0 | 119.3 (67) | 79.5 (67) |
| pure arb | 83.4 (100) | 86.1 (100) |

In the competitive field everything is about eligibility (average PnL > 0): v4's average PnL is ~1-6, so it scores nothing in 2 of 3 rounds.
Note a "round" here is 20 sessions, the real one is 100, so eligibility noise is overstated.
