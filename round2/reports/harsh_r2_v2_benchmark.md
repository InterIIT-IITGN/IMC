# harsh_r2_v2: frozen validation benchmark

2026-10-24. Fourteen shared 24-team pits, 100 sessions per field, seeds 95001–95100. Each session has 20 intervals and 50 RFQs per interval. All three candidates face the same RFQs and prices; 21 additional rivals complete the field. Rival population seed 73 was unused in tuning.

V2 is the sole empirical Pareto frontier member among these three bots when averaging the 14 fields equally over PnL, customer RFQs, and customer notional. This is dominance of observed aggregate means, not a global optimality proof or a dominance claim in every field. The extreme volatility/gap stress fails eligibility and must remain visible.

| Bot | Mean PnL/session | RFQs/session | Customer notional/session | Average points |
| --- | ---: | ---: | ---: | ---: |
| harsh_v1 | 41.46 | 80.84 | 53,826.26 | 143.09 |
| hem_v1 | 42.00 | 96.38 | 67,042.91 | 156.31 |
| harsh_v2 | 49.44 | 137.21 | 80,940.34 | 161.06 |

The averages weight fields equally; this is a research objective, not a known probability distribution for the live round. Points are calculated separately for each 100-session round, including eligibility and all 24 teams.

| Field | Harsh v1 points | Hem v1 points | Harsh v2 points | V2 PnL/session ± SE |
| --- | ---: | ---: | ---: | ---: | ---: |
| arbheavy | 140.3 | 146.2 | 179.8 | 70.26 ± 5.01 |
| competitive | 139.2 | 153.5 | 172.1 | 50.44 ± 4.04 |
| hogwar | 168.1 | 168.4 | 168.4 | 55.37 ± 1.80 |
| r1like | 168.1 | 168.4 | 168.4 | 51.53 ± 2.05 |
| replay_competitive | 160.6 | 160.6 | 183.7 | 57.24 ± 4.84 |
| replay_tightmm | 164.3 | 156.9 | 183.7 | 52.58 ± 3.74 |
| sleepy | 149.6 | 168.1 | 183.7 | 87.15 ± 5.99 |
| subsidized_war | 130.9 | 110.0 | 123.9 | 57.58 ± 1.96 |
| tightmm | 146.0 | 160.6 | 175.9 | 48.98 ± 2.78 |
| toxic_anon | 160.6 | 160.6 | 183.7 | 45.32 ± 3.67 |
| toxic_fast | 168.4 | 160.6 | 175.9 | 35.78 ± 3.90 |
| toxic_heavy | 160.6 | 160.6 | 183.7 | 38.19 ± 4.16 |
| toxic_light | 146.7 | 146.0 | 172.1 | 52.49 ± 3.64 |
| vol2_gap05 | 0.0 | 168.1 | 0.0 | -10.76 ± 11.02 |

V2 beats Hem on points in 11 fields, ties two, and loses the extreme stress. Against Harsh v1 it wins 12, ties the stress (both ineligible), and loses the subsidized war. Mean PnL exceeds Hem in 13 of 14 fields. In the R1-like and hogwar fields, v2 intentionally captures less flow; its economic pricing protects PnL, and the observed points tie Hem.

Competitive field: v2 earns 50.44 ± 4.04 PnL/session versus Harsh 34.61 ± 4.39 and Hem 41.26 ± 4.64. Customer RFQs are 161.28 versus 95.84 and 111.53. Paired 95% bootstrap PnL improvement is [+5.93,+25.61] against Harsh and [-0.98,+19.34] against Hem. The extra RFQs versus Hem have interval [+46.04,+53.42], and extra notional [+12,109.93,+18,557.40]. Thus the flow improvement is clearer than the PnL advantage over Hem in this individual field.

Tight field: v2 earns 48.98 ± 2.78 PnL/session versus Harsh 38.48 ± 3.94 and Hem 43.62 ± 3.35. Paired PnL intervals are [+3.68,+17.37] versus Harsh and [-0.69,+11.11] versus Hem. Full per-field paired PnL, RFQs, notional, fees, points and eligibility estimates are in the JSON report.

Extreme stress doubles root volatility and halves residual gaps. V2 averages -10.76 ± 11.02 PnL/session, versus Hem +18.61 ± 10.19. The paired v2-minus-Hem PnL interval is [-54.57,-4.17]. Its mean eligibility failure is material, not an operational error.
Conditional bootstrap 100-session eligibility estimates: v2 16.9%, Hem 96.1%. These describe the modeled stress and are not probabilities inferred for the real round.

Across all 1,400 v2 validation sessions: zero penalties, rejections or stops. Maximum observed callback is 168.25 ms under parallel research load, below the 1 s contract. Average PnL is positive in 13/14 fields. The bot preserves exact post-hedge factor neutrality, but the matching-to-first-hedge move remains unhedged.

Organizer preflight, Python 3.11 syntax checking, strategy invariant tests, simulator tests, arena tests, and eight exact full/accelerated schedule comparisons pass. Runtime testing used Python 3.13.4.

Actual organizer WebSocket runner, R2 engine, three competing bots, 20 five-second intervals, 50 RFQs, seed 99023, replay row 800: v2 PnL +59.0954, 330 customer RFQs, 224,963.74 customer notional, 34.92 exchange fees, zero penalties, rejections or stops. Hem earns +127.8095 and Harsh v1 -21.6487 in this single operational session. This check verifies execution; it is not evidence of mean performance.

Frozen strategy SHA256: `b62b593c6f84b7f4332041b8d654fe5c73132244dc822d36ac408ada40349fd8`.

Reproduction: `harsh_r2_v2_results.json` contains the final plan, summaries, paired bootstrap intervals (2,000 draws, seed 97001), and source hashes. `harsh_r2_v2_tuning.json` contains all four earlier plans and summaries, with pre-freeze defaults materialized for reproducibility. Extract a plan and run `round2/analysis/harsh_r2_v2_research.py --plan PLAN.json --output RESULT.json`, then `round2/analysis/harsh_r2_v2_report.py RESULT.json REPORT.json`. Raw local artifacts are under `out/harsh_r2_v2/`. Replay windows overlap within the held-out tail; their uncertainty is conditional on those market windows.
