# Round 7 ideas: test results (for analysis)

All tests of `round7/IDEAS.md` (A-F) plus a replay confirmation of every synthetic winner (Rr). Run 2026-11-15 on the
`kalp_r7_port.py` settings (= the current final `3089_round7.py`). Nothing in the final or the submission was changed.
Scoring context: quadratic PS rule (PnL rank weight P, volume and orders P/2 each, eligibility needs average PnL > 0).

## Files

| What | Where |
| --- | --- |
| raw output of each test (command on line 2) | `round7/results/ideas/<ID>.txt` |
| every row of every test, one CSV (106 rows) | `round7/results/ideas/all_results.csv` |
| the driver that ran A-E | `round7/run_ideas.sh` (`bash round7/run_ideas.sh A1 B1` reruns single tests) |
| F data questions | `round7/analysis/ideas_f.py` -> `results/ideas/F.txt` |
| experimental bot for B3 and C1 (port + `q10_mult`, `book_max_depth`; identical to the port at defaults, checked: paired diff 0) | `round7/strategies/kalp_r7_exp.py` |

## Setup and how to read the numbers

- **Grids** (A, B1, B3, C1, C2, D1): `round6.sim.grid`, synthetic R7 sessions, **16 sessions x 200 intervals, seeds 7100**,
  informed rival field, bot alone against the field. All grids use the same seeds, so the base row `{}` is identical in every
  grid (PnL **123,475**, fills 18,873, notional 36.0M) and rows of different grids are paired with each other.
  `diff`/`dse` = paired difference vs base and its se; **z = diff / dse**; |z| > 2 counts as a result.
  C2 uses 100 intervals (base 57,754).
- **Replay** (A2r, Rr): the real R7 history (prices and RFQs), 6 sessions x 289 intervals, seeds 7200 (sessions differ only
  in rival quotes and customer limits, so se understates live spread). Base **161,083**. The replay has no announced events,
  so event settings cannot act there.
- **Arenas** (B2, C3, E1): `round6.sim.arena_pair`, 8 sessions x 100 intervals, seeds 7300; the candidate trades inside a
  crowd of 6 rivals built from `kalp_r7_core.py`; `order last` = candidate always the slowest. `crowd` = the rivals' mean PnL.
- **Robustness runs** (D_*): `round6.sim.run`, 8 sessions x 200 intervals, seeds 7400 (all D runs share seeds, so their means
  are comparable with each other; no paired se is printed). D base **132,112**.
- **Clone crowd** (E2): 6 copies of the bot in the same sessions (`--shared`), 6 x 150 intervals, seeds 7600.
- Columns: `fills` = customer orders filled (drives the orders ranking), `notional` = customer notional (drives the volume
  ranking), `edge` = customer-flow edge vs fair at the match, `inv` = inventory/alpha PnL, `pen` = all penalties.

## Summary table (verdict by the |z| > 2 rule; replay column where tested)

| ID | change | synthetic diff (z) | fills / notional vs base | replay diff (z) | verdict |
| --- | --- | ---: | --- | ---: | --- |
| A1 | prior_strength 200 | −5,447 (−4.8) | ≈ | | worse |
| A1 | prior_strength 1,500 | +3,779 (+3.6) | ≈ | −1,053 (−0.5) | synth win, **replay tie** |
| A1 | prior_strength 5,000 | +4,863 (+2.1) | ≈ | +837 (+1.4) | synth win, replay tie |
| A1 | learn off (roster fixed) | +5,146 (+1.6) | ≈ | +240 (+0.3) | tie |
| A1h | same, customers half as informed | 1,500: +3,404 (+2.3); 5,000: +6,043 (+2.3); learn off: +6,964 (+2.1); 200: −5,466 (−4.2) | ≈ | | stronger prior better here too |
| A2 | UA9J as neutral 0.50 / as 0.53 | −798 (−1.0) / +1,358 (+1.0) | ≈ | −249 (−0.3) / −3,739 (−1.8) | tie |
| A3 | profile_lags 6 / 8 | +1,735 (+1.2) / +1,636 (+1.7) | +4 % / +2 % | | tie |
| A3 | profile_prior 10 / 100 | −1,584 (−1.6) / +781 (+0.6) | | | tie |
| A4 | gate fast (8, w 1) / slow (25, w 2.5) / off | +2,606 (+1.8) / +1,317 (+1.6) / +1,977 (+2.1) | ≈ | off: 0 (0) | tie |
| A4u | same, customers uninformed (base −1,490, p(loss) 0.50) | fast −2,626 (−0.9) / slow −911 (−0.4) / **off −5,477 (−1.7), p(loss) 0.69** | | | the gate is what keeps the no-alpha case ≈ 0 |
| A5 | alpha_scale 0.7 / 1.3 | −3,657 (−4.0) / +2,409 (+2.4) | 1.3: −2 % / −3 % | 1.3: +1,461 (+1.4) | 0.7 worse; 1.3 replay tie |
| A5 | w_alpha 0.8 / 1.2 | −376 (−0.7) / +1,427 (+1.2) | | | tie |
| B1 | order 8 / vol 4 bps | −2,110 (−2.5) | +2.0 % / +2.2 % | | worse |
| B1 | order 4 / vol 8 | +2,394 (+2.6) | −3.5 % / −3.1 % | +1,257 (+1.0) | synth win, replay tie |
| B1 | order 10 / vol 3 | −3,401 (−4.8) | +2.9 % / +4.4 % | | worse PnL, more flow |
| B1 | **order 3 / vol 10** | **+3,200 (+5.0)** | **−5.7 % / −3.0 %** | **+6,316 (+6.2)** (fills −6.7 %, notional −4.7 %) | **only confirmed PnL win; costs flow** |
| B2 | share_target 0.10 / 0.25 / 0.25 + boost 8 (crowd) | −202 (−0.1) / −1,490 (−0.4) / −2,852 (−0.8) | fills −8 % / −13 % / −28 % | | tie; higher targets got FEWER fills (see notes) |
| B3 | q10_mult 1.5 / 2.0 | −2,080 (−2.2) / −2,656 (−2.7) | +1.7 % / +4.6 % notional | | worse |
| B3 | q10_mult 0.5 | +2,020 (+2.9) | −3.8 % / −6.5 % | +2,380 (+1.6) | synth win, replay tie; costs flow |
| C1 | book_max_depth 3 / 4 / 5 | −7,029 (−7.4) / −2,912 (−3.2) / −486 (−0.4) | ≈ | | worse (the deep formula book pays) |
| C2 | end_intervals 3 / 10 (100 int) | +190 (+1.0) / −112 (−0.7) | | | tie |
| C2 | end_frac 0.7 / 1.0 (100 int) | −712 (−4.8) / +326 (+4.2) | | 1.0: −52 (−1.5) | 0.7 worse; 1.0 tiny synth win (+0.6 %), replay tie |
| C3 | cap_frac 0.9 (crowd) | +374 (+0.2) | −16 % / −19 % | | tie; penalties 37 -> 5 |
| C3 | hedge_frac 0.95 (crowd) | −1,848 (−0.8) | −17 % / −13 % | | tie; penalties 37 -> 18 |
| D1 | event_scale 0.5 / 0 (30 events of 1-3 %) | +711 (+0.8) / −1,693 (−1.9) | | | tie |
| D1 | event_pad 1 | 0 (0) | identical | | **no effect at all** (check the parameter is wired) |
| D1 | event_mode "informed" | +2,978 (+2.3) | | n/a (no events) | **sim artefact** (see notes) |
| E1 | fade margin 10 / fade_k 1.0 / 0.25 (racers, last) | −773 (−0.4) / +614 (+0.4) / −302 (−0.2) | | | tie |
| E1 | **fade off** (racers, last / racers, random / hedgers) | **−6,515 (−2.9)** / −4,761 (−1.8) / +458 (+0.6) | | | fade earns vs racers, harmless vs hedgers |

## A. Signal and learning

**A1 / A1h, roster prior strength** (synthetic; base prior_strength 600, new_prior_strength 40)

| config | informed: PnL | diff (z) | half-informed: PnL | diff (z) | half p(loss) |
| --- | ---: | ---: | ---: | ---: | ---: |
| base 600 | 123,475 | | 26,288 | | 0.19 |
| 200 | 118,028 | −5,447 (−4.8) | 20,822 | −5,466 (−4.2) | 0.25 |
| 1,500 | 127,254 | +3,779 (+3.6) | 29,692 | +3,404 (+2.3) | 0.06 |
| 5,000 | 128,339 | +4,863 (+2.1) | 32,331 | +6,043 (+2.3) | 0.12 |
| learn off | 128,621 | +5,146 (+1.6) | 33,252 | +6,964 (+2.1) | 0.06 |

Replay (Rr): 1,500 −1,053 (−0.5); 5,000 +837 (+1.4); learn off +240 (+0.3).
Note: in the half-informed sim the true accuracies are halfway to 0.5, i.e. the roster prior is WRONG there, yet a stronger
prior / no learning still wins. The learner's noise costs more than its correction in 200 intervals. The sim draws customers
with exactly the roster accuracies in the informed case, which favours a strong prior by construction.

**A2, UA9J** (0.519 in the history, z 2.3; F1: its agreement also peaks at exactly 40 rows). Synthetic: UA9J's accuracy in the
sim IS 0.519, so changing the bot's prior only adds error; replay is the meaningful test: 0.50 −249 (−0.3), 0.53 −3,739 (−1.8).

**A3, horizon profile**: all |z| < 2 (lags 6: +1,735, lags 8: +1,636, prior 10: −1,584, prior 100: +781). Lags 6 also gave
+4 % fills, +7 % notional.

**A4 / A4u, signal gate**

| config | informed PnL | diff (z) | uninformed PnL | diff (z) | uninformed p(loss) |
| --- | ---: | ---: | ---: | ---: | ---: |
| base (from 15, w 1.5) | 123,475 | | −1,490 | | 0.50 |
| fast (8, w 1.0) | 126,081 | +2,606 (+1.8) | −4,116 | −2,626 (−0.9) | 0.38 |
| slow (25, w 2.5) | 124,793 | +1,317 (+1.6) | −2,401 | −911 (−0.4) | 0.50 |
| off | 125,452 | +1,977 (+2.1) | −6,966 | −5,477 (−1.7) | 0.69 |

The replay gate-off row is identical to the base (the gate is fully open on informed data).

**A5, alpha size**: alpha_scale 0.7 −3,657 (−4.0); 1.3 +2,409 (+2.4) synthetic, +1,461 (+1.4) replay, with impact +11 %
(58.5k vs 52.6k) and fills −2 %. w_alpha 0.8 / 1.2 ties.

## B. Points: orders and volume

**B1, bonus split** (base order 6 / vol 6 bps)

| config | synth PnL | diff (z) | fills | notional | replay PnL | diff (z) | replay fills | replay notional |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| base 6 / 6 | 123,475 | | 18,873 | 36.01M | 161,083 | | 27,415 | 52.12M |
| 8 / 4 | 121,365 | −2,110 (−2.5) | 19,256 | 36.79M | | | | |
| 4 / 8 | 125,870 | +2,394 (+2.6) | 18,213 | 34.90M | 162,340 | +1,257 (+1.0) | 26,264 | 50.34M |
| 10 / 3 | 120,074 | −3,401 (−4.8) | 19,420 | 37.61M | | | | |
| 3 / 10 | 126,675 | +3,200 (+5.0) | 17,804 | 34.92M | 167,399 | +6,316 (+6.2) | 25,572 | 49.66M |
| (E8) 3 / 3 | 130,403 | +6,928 (+6.9) | 16,345 | 28.52M | | | | |
| (E8) 10 / 10 | 117,170 | −6,305 (−5.0) | 19,256 | 40.10M | | | | |

Observation: the order bonus is what buys flow; a higher volume bonus did NOT raise notional when the order bonus fell
(3/10 has less notional than 6/6). PnL is monotone in the order bonus: every unit of order bonus costs PnL and buys fills.

**B2, flow-share target in the mixed crowd** (base share_target 0.15)

| candidate | PnL | diff (z) | fills | notional | pen | crowd |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| base 0.15 | 12,171 | | 1,388 | 3.65M | 37 | 2,128 |
| 0.10 | 11,970 | −202 (−0.1) | 1,281 | 3.24M | 12 | 2,442 |
| 0.25 | 10,681 | −1,490 (−0.4) | 1,206 | 3.37M | 13 | 2,478 |
| 0.25, boost_max 8 | 9,319 | −2,852 (−0.8) | 1,006 | 2.91M | 10 | 2,376 |

Unexpected: higher targets / bigger boost gave fewer fills, not more. Either the flow-loss budget closes the bonuses sooner
when they are boosted (budget is on realised flow PnL), or the arena noise (8 sessions) dominates. Worth a look at the
controller logic before trusting either direction.

**B3, size-10 order bonus multiplier**: 1.5 −2,080 (−2.2), 2.0 −2,656 (−2.7), 0.5 +2,020 (+2.9) synthetic / +2,380 (+1.6)
replay with notional −6.5 % synthetic, −6.8 % replay. Same mechanism as B1: less order bonus = more PnL, less flow.

## C. Limits, depth, end of session

**C1, no alpha book on deep formula products**: max depth 3 −7,029 (−7.4); 4 −2,912 (−3.2); 5 −486 (−0.4). Penalties 0-1
in all. The deep products' book pays despite limits of 5 and penalties up to 346 per unit.

**C2, end of session** (100 intervals, base 57,754): end_intervals 3 +190 (+1.0), 10 −112 (−0.7); end_frac 0.7 −712 (−4.8),
1.0 +326 (+4.2) synthetic, −52 (−1.5) replay. pen_e 0 in all rows.

**C3, capacity in the crowd** (mixed6): cap_frac 0.9: +374 (+0.2), penalties 37 -> 5, fills −16 %, notional −19 %, crowd
mean 2,128 -> 1,677. hedge_frac 0.95: −1,848 (−0.8), penalties 18, exchange units +26 %.

## D. Hidden-setting robustness (bot unchanged; 8 x 200, seeds 7400; D base 132,112)

| scenario | PnL | se | p(loss) | fills | notional | impact | pen | breaches | halts | note |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| base | 132,112 | 6,484 | 0 | 19,569 | 38.58M | 49,164 | 1 | 0 | 0 | |
| impact cap x0.5 | 139,675 | 7,242 | 0 | 18,867 | 37.54M | 56,666 | 0 | 0 | 0 | |
| impact cap x2 | 133,434 | 7,028 | 0 | 19,674 | 38.77M | 48,283 | 0 | 0 | 0 | |
| half-life sigma 0.8 | 131,670 | 7,217 | 0 | 19,115 | 37.09M | 50,180 | 4 | 0 | 0 | |
| damping 0.05 | 133,803 | 7,170 | 0 | 19,539 | 38.58M | 50,883 | 0 | 0 | 0 | |
| customer limits 1-10 bps | 132,363 | 7,010 | 0 | 17,424 | 31.13M | 48,267 | 2 | 0 | 0 | flow edge −4,309 |
| customer limits 5-40 bps | 135,396 | 6,356 | 0 | 20,054 | 40.66M | 49,516 | 0 | 0 | 0 | |
| 30 events of 1-3 % | 134,042 | 14,672 | 0 | 18,762 | 36.06M | 58,143 | 1 | 0 | 0 | sd doubles (41k) |
| events not in customers' sides | 131,685 | 7,053 | 0 | 19,551 | 38.55M | 48,823 | 1 | 0 | 0 | |
| vol x1.5 | 271,440 | 11,188 | 0 | 17,437 | 32.71M | 77,845 | 1 | 0 | 0 | PnL ~ vol^2 |
| vol x0.7 | 68,810 | 3,821 | 0 | 20,952 | 42.81M | 32,108 | 0 | 0 | 0 | |
| 280 RFQs every interval | 227,438 | 14,947 | 0 | 34,938 | 64.13M | 78,717 | 2 | 0 | 0 | **max call 33 ms** |
| latency 0.3 / stale 0.2 | 131,836 | 6,641 | 0 | 19,262 | 38.04M | 52,413 | 0 | 0 | 0 | |
| latency 0.6 / stale 0.3 | 125,272 | 5,998 | 0 | 18,141 | 35.84M | 56,638 | 1 | 0 | 0 | −5 % |

**D1, event settings under 30 events of 1-3 %** (16 x 200, base 117,306): event_scale 0.5 +711 (+0.8), 0 −1,693 (−1.9),
event_pad 1: **exactly 0** (bit-identical rows, the parameter may be inert), event_mode "informed" +2,978 (+2.3).
**Caveat**: the synthetic generator's default is `event_informed=True` (customers' sides include the event jump), which is
the assumption `event_mode="informed"` is built for; R6 live facts and F2 below say customers do NOT foresee events. Re-run
with `--opts '{"n_events":30,"event_mean":[1.0,3.0],"event_informed":false}'` before reading anything into it.

## E. Fade and crowds

**E1, fade settings** (8 x 100, seeds 7300)

| candidate | racers, last: PnL | diff (z) | racers, random: PnL | diff (z) | hedgers, last: PnL | diff (z) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| base (margin 5, k 0.5) | 56,728 | | 57,726 | | 57,837 | |
| margin 10 | 55,955 | −773 (−0.4) | 56,281 | −1,445 (−0.5) | 58,278 | +441 (+0.6) |
| fade_k 1.0 | 57,342 | +614 (+0.4) | 57,528 | −198 (−0.1) | 58,002 | +166 (+0.1) |
| fade_k 0.25 | 56,426 | −302 (−0.2) | 58,171 | +445 (+0.2) | 58,662 | +825 (+0.7) |
| fade off | 50,214 | −6,515 (−2.9) | 52,965 | −4,761 (−1.8) | 58,295 | +458 (+0.6) |

Crowd mean PnL: racers −9.3k to −7.8k (they lose), hedgers −4.5k to −4.0k. No penalties above 2 in any E1 row.

**E2, six clones in one arena** (6 x 150, seeds 7600)

| clone | PnL | se | p(loss) | fills | notional | impact | interval pen |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1-6 | 5,827 / 7,499 / 10,421 / 11,871 / 12,580 / 5,492 | 9-15k | 0.33-0.50 | 1,767-2,546 | 4.75-6.43M | 83-86k | 5-31 |

All six positive on average but each loses in a third to half of the sessions (vs 0 alone); exchange impact 83-86k each
(vs ~37k solo for 150 intervals). No breaches, no halts.

## F. Data questions (R7 history, `results/ideas/F.txt`)

- **F1 horizon per customer**: peak of |agreement − 0.5| at 40 rows for VE4H (0.561), XC0Y (0.541), GW3U (0.435), VS9Y
  (0.446), GN9K (0.457), and for **UA9J (0.519)**; YW1W is flat from 25 to 40 rows (0.532-0.537, peak at 30). Pooled informed
  peak at 40-41 rows (0.300 / 0.302). The six neutral ids peak at random rows with |edge| ≤ 0.015.
- **F2 events**: 6 events; RFQs on the event product inside the window 2-7 (expected 4-6 from the base rate), no build-up.
  The net side before the jump agreed with the jump in 1 of 5 events (one had no RFQs). **No evidence customers foresee events.**
- **F3 size mix**: identical across types (each size 0.33 ± 0.01); chi2 1.47 on 4 df (5 % critical 9.49). Size carries no
  information about customer type.
- **F4 RFQ count vs next move**: corr 0.09 (n 296, 2 se 0.12), with the previous move 0.01; count autocorrelation −0.05.
  Next |4-interval move| by count quartile 166 / 163 / 167 / 170 bps. No relation.

## Open questions for the analysis

1. **The PnL vs flow trade-off** is the only thing that moved on the real history: B1 3/10 (+6.3k PnL per 289 int, −6.7 %
   fills, −4.7 % notional), B3 q10 0.5 and E8 3/3 point the same way. Whether it is worth it depends on our ranks in the
   three points tables, which the sim cannot tell (it has no rival teams' PnL/volume/orders).
2. **Prior strength / learner off**: wins in both synthetic regimes, ties on the replay. The sim's customers have exactly the
   roster accuracies, which flatters a strong prior.
3. **B2 controller**: higher share targets reduced fills in the crowd; check `share_target`/`boost_max` against the
   flow-loss budget logic before relying on the controller.
4. **D1**: `event_pad` appears inert; `event_mode="informed"` was tested under a sim assumption the data contradicts.
5. **Untested**: combinations of the winners (e.g. prior 5,000 + alpha_scale 1.3 + bonus 3/10) and any winner inside a
   crowd arena or under the latency model.

---

# Analysis and decisions (2026-11-15, after follow-up runs X1-X5 and the points check)

Follow-up outputs: `results/ideas/X1_arena_bonus.txt` (bonus split and prior/alpha combo in the mixed crowd, 16 x 100),
`X2_combo_synth.txt` (fresh seeds 8100, 24 x 200), `X3_combo_replay.txt`, `X4_events_uninformed.txt`, `X5_uninformed.txt`,
`points_tradeoff.txt` (`analysis/points_tradeoff.py`).

**Decision: the final stays exactly as it is.** No tested change is better in all three of: real history, crowd, no-alpha case.

## 1. Order bonus 3 (the only replay-confirmed PnL gain): not adopted

| setting | synthetic, fresh seeds (z) | replay (z) | replay fills / notional | mixed crowd, 16 x 100 (z) | uninformed |
| --- | ---: | ---: | --- | ---: | ---: |
| order 3 / vol 10 | +2,594 (+3.2) | +6,316 (+6.2) | −6.7 % / −4.7 % | **−2,173 (−1.4)** of a 5,908 base | −267 (−0.3) |
| order 4 / vol 8 | | +1,257 (+1.0) | −4.2 % / −3.4 % | −2,423 (−1.5) | |
| order 4 / vol 6 | +3,493 (+4.0) | +6,734 (+3.7) | −6.2 % / −8.4 % | | |
| order 3 / vol 6 | +6,127 (+8.0) | +6,077 (+5.0) | −10.9 % / −13.7 % | | |
| order 3 / vol 3 | (E8) +6,928 | | | −725 (−0.4) | |
| order 10 / vol 10 | (E8) −6,305 | | | +1,005 (+0.5) | |

- It is the order bonus that matters; the volume bonus is nearly irrelevant (3/10, 4/6 and 3/6 gain the same on the replay).
- Solo, a lower order bonus is +4 % PnL for −6 % flow. **In the crowd the sign flips**: inventory PnL falls 45.0k -> 41.6k.
  Mechanism: a customer fill aligned with the signal is alpha inventory bought without walking the book; alone that
  is worth less than the bonus paid, but when six rivals are pushing the same exchange prices it is the cheapest position
  available. Live is a crowd of 23.
- Points check (R4 and R5 official tables at P = 2,500): the PnL ranking is tightly packed (top-10 gaps 2-3 %), the flow
  rankings are sparse (20-30 %), so "+3.9 % PnL, −6.7 % orders, −4.7 % notional" would have been worth +31 (R4) and +132 (R5)
  points for the average flow-competing team, and buying flow with PnL (10/10) −78 / −107. So IF the solo gain carried over
  to the live crowd it would be worth taking. The crowd run says it does not (−2.2k, 1.4 se, on a base of 5.9k): unproven
  upside against a PnL loss in the more live-like setting. **Keep 6 / 6.** Revisit when the R6 results show whether we were
  PnL-constrained or flow-constrained.

## 2. Stronger roster prior (5,000) and alpha scale 1.3: not adopted

| setting | synthetic 7100 (z) | synthetic 8100 (z) | half-informed (z) | replay (z) | crowd (z) | uninformed (z) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| prior 5,000 | +4,863 (+2.1) | +6,214 (+4.1) | +6,043 (+2.3) | +837 (+1.4) | | −1,464 (−0.7) |
| alpha_scale 1.3 | +2,409 (+2.4) | +2,489 (+2.4) | | +1,461 (+1.4) | | |
| both | | +7,289 (+4.7) | | +2,365 (+1.4) | −303 (−0.2), impact +36 % | −3,090 (−1.4), p(loss) 0.62 |

- The synthetic gain is partly built in (the sim draws customers with exactly the roster accuracies). On the real history
  it is +0.5 % to +1.5 %, inside noise; in the crowd it is zero with a third more impact paid; with no alpha it loses more.
- Risk asymmetry: a prior of 5,000 is about one session of RFQs per customer (~4,700), so the bot could no longer correct a
  roster that differs live (the gate would only switch the signal off). With 600 it relearns in ~50 intervals. A gain of
  ~1 % does not pay for that. **Keep prior 600, alpha 1.0.**

## 3. Open questions from the results, resolved

- **B2 (higher share target -> fewer fills)**: not a bug. Below target the controller raises the bonuses; in a crowd the
  flow then loses more than the budget (5 per interval + 8 % of positive running PnL, and crowd PnL is small), so the budget
  fades the bonuses out and fills drop. The budget, not the target, sets the flow in a crowd. Target 0.15 stays.
- **event_pad inert**: correct behaviour; it only widens the window in which `event_scale` shrinks limits, and
  `event_scale` is 1.0. With event_scale 0.5 it acts (X4).
- **event_mode "informed"**: with customers that do not foresee events (the data's case) it is −336 (−0.3); event_scale 0.5
  −1,044 (−1.2). All event settings are ties. **Keep "off", scale 1.0.**
- **A4 gate**: all gate variants tie when customers are informed; without the gate the no-alpha case is −7.0k with
  p(loss) 0.69. **Keep the gate as is.**
- **C1 / C3**: the deep formula book pays (cutting it costs 3-7k); cap_frac 0.9 removes 32 of penalties per 100 crowd
  intervals but costs 16-19 % of crowd flow for no PnL. **Keep.**

## 4. What the 40 tests say overall

- The final sits on a flat optimum: of ~70 alternative settings, none wins on the real history AND in the crowd.
- Robustness is good: positive in every hidden-setting scenario, no breaches or halts anywhere, 33 ms worst call at 280 RFQs.
- The real exposure is not a parameter: it is crowding (6 clones: each ~9k per 150 intervals with p(loss) 0.33-0.50, vs
  ~100k alone) and the no-alpha case (≈ 0, p(loss) 0.5). Whether average PnL lands safely above zero live depends on how
  many teams trade the same public signal, which only the R6 results will show.
