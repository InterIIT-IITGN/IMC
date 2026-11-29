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
2. Field B: the winners of A combined, plus whatever A suggests.
3. Pre-flight, freeze `round9/final_submission/3089_round9.py`.
