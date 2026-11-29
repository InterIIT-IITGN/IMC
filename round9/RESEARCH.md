# Round 9 research (2026-11-29, branch `raj_r9`, from `main` after the R8 merge)

Kit: `r9/` (zip of 2026-11-27). Rules of Rounds 6-9 unchanged; the kit's code (`r9_exchange.py`, demo, starter, hidden-config
stand-ins) is the R8 code apart from names, constants and the RFQ cap. P = 2,500. Assume 100 live sessions (R7 / R8).

Scripts: `round9/analysis/compare_rounds.py r8 r9` (every section; output `analysis/outputs/compare_r8_r9.txt`),
`round9/analysis/horizon.py` (horizon at 0.5 s resolution, `outputs/horizon_r9.txt`).

## What changed from R8

| | R8 | R9 | Consequence for the bot |
| --- | --- | --- | --- |
| Products | M001-M300 | **T001-T300** | new RULES / VOL / ROSTER blocks (`round9/port_r9.py`) |
| RFQ cap | 320 (mean 168 / interval) | **300 (mean 147)** | -13 % RFQs; notional per interval **912k (R8 739k)**: formula prices up to 28,170 |
| **Customer horizon** | 6 intervals | **5 intervals** (peak at exactly 50 rows, both halves) | `horizon` 6 -> 5 |
| **Fee** | 2.5 bps | **2.0 bps** | read from `fee_rate`; the book trades more per unit of signal |
| **Impact half-life** | indep median 16.8 s, formula 15.9 s | **indep 11.1 s, formula 12.7 s** (min 5 s) | impact decays ~27 % within a 5 s interval (R8 ~19 %): pushed screens come back faster; read from `impact_half_life` |
| Liquidity | indep median 7,085 | indep 7,410; formula median 6,670 (R8 10,000) | formula products are thinner |
| Formula depth | max 7 | **max 10** (d1 115 ... d8 2, d9 2, d10 3) | up to 34 independent legs per formula |
| Expanded weight sum | max 97.9 | **max 252** | huge leg exposure per unit of the deepest formulas |
| Formula limits | median 5 / 15 | median 10 / 30 (session / max_risk) | |
| Penalties | breach max 123, max-risk max 615 / unit | **breach max 282, max-risk max 1,408 / unit** | one max-risk breach on a deep formula can cost a session's profit: safety caps matter |
| Groups | 50, weight sum max 101 | 48, weight sum **max 131** | some groups bind after a handful of units |
| Events | 7 in 300, mean_abs 0.53-1.48 % | 6 in 300, mean_abs 0.56-1.49 % | same structure (10-interval windows, independent products) |
| Prices | random walk, interval sd 110 bps | random walk, interval sd **91 bps** (median), no drift (t -0.39) | |
| Formula gap | 1.8 bps | 1.8 bps, same AR | below the fee: no arb |

## Customers (agreement of side with the 5-interval fair move, 50 rows)

| type | id | train half (intervals 1-145) | held-out half | all |
| --- | --- | ---: | ---: | ---: |
| smart | ZM0R | 0.538 | 0.579 | 0.557 |
| smart | CC8V | 0.543 | 0.544 | 0.544 |
| smart | VR9J | 0.543 | 0.541 | 0.542 |
| dumb | GB1O | 0.438 | 0.432 | 0.436 |
| dumb | RF9R | 0.453 | 0.441 | 0.444 |
| dumb | MP8M | 0.441 | 0.455 | 0.448 |
| neutral | PB8O, OA1C, LZ1V, DO1T, FF1G, KW2X | 0.49-0.52 | ~0.5 | 0.497-0.508 |

- Same structure as R6-R8 (3 smart, 3 dumb, 6 neutral, pure sign model; edge does not depend on the size of the move). R9's
  dumb customers are the strongest yet (0.436-0.448), the smart ones a little weaker than R8's (0.542-0.557 vs 0.556-0.568).
- The bot embeds the TRAIN-half roster (`round9/constants_r9.json`). The backtester's truth is the whole-history roster.
- Signal: accuracy-weighted flow vs the fair move, corr 0.069 at 5 intervals (R8 0.070).

## Where we stand (official tables R1-R7; R8 results not out yet, 2026-11-29)

Cumulative after R7 (`r7/cumulative_scores.csv`): 1. 7882 11,035.6, 2. 7669 10,914.6, 3. 5709 10,214.2, 4. 2792 9,779.1,
**5. us 8,440.4**. R8 and R9 are worth up to 5,000 each: closing a 2,600-point gap to 1st needs ~1,300 more than 7882 in each
of the last two rounds, i.e. winning the rounds outright, not a safe 3rd.

How the Rounds 6-7 winners scored (per session = official totals / 100):

| round | team | PnL | notional | orders | points (PnL / vol / orders) |
| --- | --- | ---: | ---: | ---: | --- |
| R7 1st | 7882 | 73.2k | 12.2M | 3.8k | 2,287 / 1,042 / 766 = 4,095 |
| R7 1st PnL | 5709 | 95.6k | 5.8M | 1.8k | 2,500 / 399 / 532 = 3,431 |
| R7 flow leaders | 2477 / 2792 | 40.6k / 29.2k | 14.0M / 17.6M | 7.2k / 6.9k | orders 1,250 / volume 1,250 |
| R7 us (5th) | 3089 | 52.8k | 11.6M | 3.9k | 1,210 / 945 / 853 = 3,008 |
| R6 1st | 7882 | 115.2k | 17.6M | 5.9k | 4,473 |
| R6 us (3rd) | 3089 | 106.2k | 5.0M | 1.8k | 3,381 |

- The round winner is near the top of all three rankings at once; the PnL ranks at the top are tight (R7: 95.6k, 73.2k, 72.7k,
  71.1k) while flow ranks spread wide (orders 0.8k to 7.2k a session). Each step at the top is worth ~8 % of a weight.
- Every team's flow loses money (R7: −23 bps of notional on average), so the question is only its price; flow bought at ~1 %
  PnL per 3 % flow is a points gain around raj_v3 (Harsh's `live_points.py`, R7 table).
- Eligibility was never close for us (R7 P(session > 0) 0.98).

## What we know going in (R6-R8)

1. **raj_v3 (our R8 submission) is the best base in real time.** Kalp's real-time backtester (the kit's exchange and runner,
   real latency): E14 (100 sessions) 1st on points, +15.8k over harsh_v1 (t +5.0), +4.6k over best_r8; E17 (57) and E18 (50)
   1st on points; our 12-session run (`round8/results/rt_raj` on `raj_r8`) +49-53k over best_r8_qa3 / harsh_v1 (t −6.7 / −7.8).
   Intra-interval trading (harsh_v1, best_r8) needs speed; with real latency it loses.
2. **Points = PnL rank + flow ranks.** Cutting flow for PnL (L2c) loses points on the R7 live table; buying flow cheaply
   (q_pos: +18.5 % orders for −4 % PnL in our R8 run) is the possible gain.
3. Live R7 (organisers' logs, `round8/LIVE_SESSIONS_ANALYSIS.md`): all customer flow loses money for everyone; the leader
   (7882) paid 16.7 bps of notional for flow against our 27.5, by choosing fills that agree with its own view of the move.
   Fading rivals' impact pays (R6 8511 +160k). Hidden impact cap fits [0.002, 0.010].
4. Only the real-time backtester ranks bots (`round8/TESTING.md`, `AGENTS.md`).

## Literature (2026-11-29)

- Barzykin, Bergault, Guéant, *Algorithmic market making in dealer markets with hedging and market impact* (Math. Finance
  2023, [arXiv 2106.06974](https://arxiv.org/abs/2106.06974v4)): a dealer with access to a market internalises flow by skewing
  quotes inside an inventory band and hedges outside it. raj_v3 does this (quote skew up to 20 bps at the limit; hedge() only
  beyond interval limits).
- Barzykin, Bergault, Guéant, Lemmel, *Optimal quoting under adverse selection and price reading*
  ([arXiv 2508.20225](https://arxiv.org/pdf/2508.20225)): a reference price per client tier by how informative the tier is.
  Ours: each customer's accuracy moves the quote's value (expected move = (2x − 1) × side × typical move).
- Quality-adjusted hit ratios ([arXiv 2605.30643](https://arxiv.org/html/2605.30643)): charge toxicity only on the part of a
  client's information that public signals do not already explain. Ours: the bridge conditions each RFQ's remaining move on
  the move already seen.
- Obizhaeva-Wang transient impact with signals (Neuman, Voß, [arXiv 2002.09549](https://arxiv.org/pdf/2002.09549); static vs
  adaptive, [arXiv 1811.11265](https://arxiv.org/pdf/1811.11265)): with exponential decay the optimal schedule is blocks plus a
  constant rate, and the outstanding displacement is itself a predictor (fade). The rival tracker + gap_split does the fade.
  R9's shorter half-lives make impact cheaper to carry: the book's size (`book_gamma`, 2.0 chosen for R8's long impact) is the
  first lever to re-test.

## Plan

1. Real-time field A (`round9/fields/bt9_a.json`, 30 sessions, seeds 970000.., 4-CPU container): raj_v3 port vs book gamma
   1.5, q_pos 3 (with and without the x1.3 budget), harsh_v2, L2c20, and best_r9 / harsh_v1 as fast rivals.
2. Field B (`round9/fields/bt9_b.json`, after 10 sessions of A): `book_gamma` divides the book's size, and gamma 1.5 (a
   BIGGER book) lost 27k / session after 3 sessions of A (t -14.5), so B tries a smaller book (gamma 2.5, 3.0) and cheaper
   ways to buy flow inside raj_v3 (flow budget 0.5 / cap 0.8, order and volume bonus 10, inventory skew 30), against
   raj_v3 and harsh_v2.

Interim A (3 sessions): raj_v3 1st on points (4,128) and on PnL (126k); on the R7 live table every variant trails it
(harsh_v2 -73, qpos -185, v2_qpos -195, L2c20 -240, g15 -595, best_r9 -819, harsh_v1 -928). Reaction ~340 ms on this
4-CPU container (as in the R8 run here; slower than live).
3. Pre-flight, freeze `round9/final_submission/3089_round9.py`.

## Status 2026-11-29 20:45 UTC

- Field A stopped at 6 sessions (the container restarted at ~16:37 and killed session 7; set aside in
  `out/bt9_a_excluded/`). Paired vs raj_v3 on the R7 live table: v2_qpos +40, qpos -56, L2c20 -113, harsh_v2 -123,
  g15 -309, best_r9 -672, harsh_v1 -728. raj_v3 highest PnL (133.8k).
- Field B (seeds 971000.., run in tracked 3-session blocks), 3 sessions: raj_v3 1st on points (4,584, P(1st) 0.74) and
  on PnL (122.8k). Live table vs raj_v3: harsh_v2 -170, g25 -189, skew30 -234, g30 -240, lf50 -353, v2_qpos -409,
  ob10 -639. Smaller book, more skew, a bigger flow budget and bigger bonuses all trail so far.
- **Provisional final: `round9/final_submission/3089_round9.py` = `round9/strategies/raj_r9_v3.py`** (raj_v3 with R9
  rules, roster from the train half, horizon 5). Pre-flight passed (226 warnings about quotes through the market: the
  flow-buying quotes, as in R8).

## Verdict 2026-11-30 00:00 UTC: submit raj_v3 (`round9/final_submission/3089_round9.py`)

Real-time backtester only, 4-CPU container, R9 hidden settings (kit impact half-lives, IMPACT_CAP [0.002, 0.010]),
23-bot fields. Saved: `round9/results/` (reports, live-table points, fields, per-session summaries).

- Field A (6 sessions) + field B (9 sessions), every session healthy (no breaches, halts or reconnects; reaction ~330 ms).
- Field B, 9 sessions: raj_v3 1st on points (4,086, P(1st) 0.41; harsh_v2 3,878, 0.38). Paired vs raj_v3:

| variant | dPnL (t) | dorders (t) | R7 live table vs raj_v3 |
| --- | ---: | ---: | ---: |
| harsh_v2 | -3.7k (-0.3) | +3 % (+0.3) | +17 |
| raj_ob10 (order / volume bonus 10) | -5.3k (-0.5) | -3 % | -89 |
| v2_qpos | -21.8k (-2.6) | +19 % (+2.5) | -70 |
| raj_lf50 (flow budget 0.5, cap 0.8) | -17.3k (-1.8) | +5 % | -113 |
| raj_g25 (smaller book) | -2.6k (-0.3) | -8 % | -128 |
| raj_skew30 | +0.8k (+0.1) | -9 % | -128 |
| raj_g30 (smaller book) | -13.9k (-2.1) | -5 % | -241 |

- Pooled A + B (15 paired sessions): harsh_v2 -10.5k PnL (t -1.2), +6 % orders, -53 live-table points; v2_qpos -19.3k
  (t -2.5), +21 % orders (t +3.9), +29 % notional (t +6.7), +29 live-table points on the grid average but -297 at g 2.0
  and +314 at g 1.5: a coin flip that depends on how strong the live field is, and 7th instead of 4th on PnL.
- Book size: gamma 1.5 (bigger) -17.7k (t -4.1), 2.5 -2.6k, 3.0 -13.9k (t -2.1): R8's 2.0 still fits R9.
- No variant beats raj_v3 with any confidence; raj_v3 has the highest PnL in both fields and the best P(1st) in its own
  field. Final = raj_v3 port (pre-flight passed).
