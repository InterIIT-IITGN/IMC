# Round 3 team bot comparison (2026-10-28)

Every teammate's final bot, ported to Round 3 (`make_ports.py`: own quoting + the R3 trend-book chassis), compared in a
shared-session arena and individually against 39 rivals. Raw results: `results/team_*.txt|json`; rerun with
`bash round3/arena/team_eval.sh`. Points use the competition formula (max 2000); PnL is per session.

## Verdict

- **Submit `sayeed_r3_mm` or `3089_round3`.** They are clearly ahead of the rest. In this arena 3089 leads (1684 vs 1646);
  in the earlier 5-bot arena on other seeds sayeed_r3_mm led (1722 vs 1673), so the gap is within noise.
- **Tiebreak: `sayeed_r3_mm`.** With no drift it stays positive (+17 / +18 vs −43 / −39), and it earns more on the real
  history (+403 vs +388).
- Positive-edge ports (Kalp R1/R2, Harsh R2, Hem R2) are the safest on PnL (+65 to +81 with no drift) but win almost no
  orders next to an aggressive bot.

## Lineup

| bot | teammate | origin |
| --- | --- | --- |
| sayeed_r3_mm | Sayeed | new R3 bot |
| 3089_round3 | Kalp | current R3 submission |
| kalp_r3_v1 | Kalp | R3 research bot, defaults |
| kalp_v6_round1 (+ tuned: win_bonus 0.4, min_profit −0.06) | Kalp | R1 final = team R1 submission |
| kalp_r2_v7 | Kalp | R2 final (C = 2A arb off) |
| harsh_r2_v2 (`sub_r2_3089_r3`) | Harsh | R2 final = team R2 submission |
| kalp_harsh_r2_v1 | Kalp + Harsh | joint R2 bot |
| hem_round1_v3, hem_r2_v2 | Hem | R1 and R2 finals |
| raj_v4_round1 | Raj | R1 final |
| sayeed_r1_v5 tuned (lam_notional 2, min_unit_profit −0.06, probe off) | Sayeed | R1 final |

## Arena (12 bots + 28 rivals, competitive / trend / hogwar × synth / replay, 2 × 40 sessions, seeds 11000+)

| bot | mean pts | worst | PnL | orders/sess | rank P / V / O |
| --- | ---: | ---: | ---: | ---: | --- |
| 3089_round3 | 1684 | 1616 | 436 | 30 | 3.8 / 2.3 / 3.6 |
| sayeed_r3_mm | 1646 | 1606 | 435 | 39 | 4.8 / 3.6 / 1.8 |
| kalp_v6 tuned | 1532 | 1504 | 424 | 24 | 6.4 / 2.5 / 4.8 |
| raj_v4_round1 | 1487 | 1397 | 392 | 44 | 8.1 / 3.8 / 2.6 |
| sayeed_r1_v5 tuned | 1482 | 1446 | 437 | 11 | 4.6 / 6.2 / 7.0 |
| hem_round1_v3 | 1455 | 1343 | 394 | 42 | 8.2 / 4.2 / 3.4 |
| kalp_r2_v7 | 1385 | 1165 | 449 | 1 | 3.1 / 11.7 / 10.8 |
| harsh_r2_v2 | 991 | 789 | 450 | 0 | 1.7 / – / – |
| kalp_v6_round1 | 951 | 789 | 450 | 0 | 2.2 / – / – |
| kalp_harsh_r2_v1 | 869 | 789 | 450 | 0 | 2.1 / – / – |
| kalp_r3_v1 | 859 | 789 | 450 | 0 | 1.8 / – / – |
| hem_r2_v2 | 830 | 789 | 450 | 0 | 1.9 / – / – |

## Individual (alone vs 39 rivals, all 6 populations, 2 × 40 sessions, seeds 12000+)

1901 (rank 1 everywhere) in every population: sayeed_r3_mm, 3089_round3, kalp_v6 tuned, raj_v4_round1, hem_round1_v3.
Then sayeed_r1_v5 tuned 1886, kalp_r2_v7 1817, kalp_v6_round1 1800, kalp_harsh_r2_v1 1798, harsh_r2_v2 1796, hem_r2_v2 1787,
kalp_r3_v1 1755; the losses are all in the `trend` population (1342-1807) and partly hogwar.

## PnL per session (solo, field mixed; seeds 13000+, 200 sessions; replay 150 windows)

| bot | fit | impact | no drift fit | no drift impact | replay mixed | replay tight | no trend book |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| sayeed_r3_mm | 408 | 339 | +17 | +18 | 403 | 398 | |
| 3089_round3 | 369 | 299 | −43 | −39 | 388 | 381 | |
| kalp_r3_v1 | 493 | 412 | +65 | +66 | 443 | 431 | |
| kalp_v6_round1 | 518 | 437 | +72 | +81 | 447 | 438 | +8 |
| kalp_v6 tuned | 414 | 342 | −11 | −3 | 407 | 425 | |
| kalp_r2_v7 | 498 | 418 | +72 | +75 | 440 | 430 | +8 |
| harsh_r2_v2 | 491 | 414 | +66 | +74 | 432 | 428 | +15 |
| kalp_harsh_r2_v1 | 494 | 415 | +70 | +75 | 433 | 425 | +20 |
| hem_round1_v3 | 432 | 351 | +4 | +10 | 408 | 425 | −66 |
| hem_r2_v2 | 493 | 414 | +72 | +74 | 432 | 423 | +22 |
| raj_v4_round1 | 431 | 351 | +2 | +8 | 409 | 428 | −73 |
| sayeed_r1_v5 tuned | 438 | 371 | +40 | +42 | 414 | 426 | +10 (untuned) |

## Findings

1. The trend book is the PnL: without it every teammate bot makes −73 to +22; with it +430 to +520.
2. Points come from buying volume: positive-edge bots have the best PnL but drop to 830-990 arena points.
3. sayeed_r3_mm and 3089_round3 are the top two; 3089 wins more notional, sayeed_r3_mm more orders and PnL.
4. The real difference is eligibility if prices don't trend: 3089 −43 / −39 (zero points), sayeed_r3_mm +17 / +18.

Caveats: all numbers come from the team simulator (rivals, informed customers and drift are fitted assumptions). In the
arena all bots share one trend book and compete for the same flow; live only one of ours plays. The ports test each bot's
quoting; Round 3 hedging comes from the shared chassis.
