# Round 6 experiments log

All numbers are PnL per session from `round6/sim` (synthetic sessions, `informed` rival field unless stated), paired on
the same seeds. "200 int" = 200-interval sessions (live sessions are 400 intervals; PnL roughly doubles).
Results CSVs are in `round6/results/`.

## 2026-11-07

### E1. Baselines (400 int, 22 sessions, before the learner)
| Bot | PnL | se | Fills | Notional |
| --- | ---: | ---: | ---: | ---: |
| organisers' starter | 6,978 | 116 | 4,240 | 5.8M |
| v1: alpha-priced quotes, fixed 1 bps margin | 13,862 | 5,258 | 28,712 | 57.8M |
| v1 + exchange book (base products) | 41,920 | 5,157 | 28,760 | 57.9M |

### E2. Alpha weight and margin (v1 + book, 200 int, 44 sessions; `g1_walpha_edge.csv`)
w_α 0.5 / margin 4 bps scored best: 43.1k vs 21.2k for w_α 1 / margin 1 (diff +21.9k, se 0.7k).
- Under-weighting the alpha in the quote helps because the field does not price alpha: we only need to beat the rival's
  quote and the customer's limit, not hand the customer our whole expected value.
- So the margin has to come from the competition, which led to E3.

### E3. Competitive margin learner (core bot, Kaplan-Meier on rival quotes per customer)
- Learner 44.7k vs fixed 1 bps 8.3k (diff +36.4k, se 0.9k), book off.
- Prior strength, forgetting and tie share hardly matter (±0.6k).

### E4. Exchange alpha book on top of the learner (200 int, 44 sessions; `g2_book.csv`)
- Base-product book +13.4k (se 1.0k). γ = 2 is best (γ 1: +10.6k, γ 4: +8.8k), matching the quadratic-impact optimum
  n* = k·m/2. Extra book rows add nothing.
- Book on formula products too: at first −5.6k with 11 breaches (halted 57%), because the target ignored group limits.
  After adding a pre-trade guard (no trade may leave a product or group beyond max_risk; book trades stay inside
  cap_frac × the interval limits of the product and every group): **144k vs 58k** (+86k, se 3.3k).
- The cost: fills 11.2k → 8.3k and notional 22.7M → 13.6M, because book inventory uses the capacity customers would fill.

### E5. Crowding: several of our bots in the same sessions (shared impact book, shared flow)
- Fixed call order (sim artefact): three identical formula-book bots made 160k / 26k / −52k. Exchange alpha is a shared pie;
  whoever trades first takes it and the rest pay the impact. Non-book bots went negative: rivals' impact polluted their
  fair (screen less only our own impact), and customers judge against fair.
- Live-like engine (every dealer sees the pure tick, trades arrive in random order, each batch is broadcast at the same
  price_version; as in the organisers' runner, no hedge() call while the dealer's own trades are in flight):
  - The book bot trading at **row 0** (the moment the RFQs arrive) made +164k; three row-1 bots made −60k to −77k (impact
    259k each).
  - Impact-adjusted book targets (m − I) churned and lost money. Book targets stay on fair; tracking is used for the fair.
- **Simulator bug found and fixed:** the first row of every interval moved the fair without a new price_version or impact
  decay, so the tracker read every boundary move as impact.
  - Fair error in a crowd, tracked: 6.6 bps on base products and 4.1 on formula products, unbiased.
  - Untracked: 30 / 20 bps.
  - The flow-only bot flips from −16.5k to +3.9k.
  - A true-fair cheat is worth ~+24k for a flow-only bot in a crowd, so a better fair estimate is still worth chasing.

### E6. Fixed engine, solo (200 int, 33 sessions; `g3_fixed_solo.csv`)
| Config | PnL | Diff vs flow-only (se) | Fills | Notional |
| --- | ---: | ---: | ---: | ---: |
| flow only (learner) | 45.6k | — | 11.5k | 22.9M |
| + base-product book (λ 0.5 limits, row 0) | 59.8k | +14.1k (1.1k) | 11.4k | 22.7M |
| + formula book, book targets vs screen | 156.7k | +111.1k (4.0k) | 9.5k | 16.7M |
| + formula book, targets vs fair (λ 0.5) | **161.9k** | +116.3k (4.2k) | 9.4k | 16.5M |
| same, λ 0.7 | 161.8k | +116.2k | 9.1k | 15.3M |
| same, no limit price | 144.0k | +98.3k | 8.3k | 13.5M |

### E7. Fixed engine, crowd of 6 (4 formula-book variants + flow-only + starter, 200 int, 22 sessions)
- Formula book λ 0.5: 48.2k, 4.3k fills; λ 0.7: 61.7k, 3.3k fills; no limit: 69.4k, 1.9k fills; vs-screen targets: 54.2k.
- Flow-only: +6.6k. Starter: +0.4k.
- Every book bot is positive in the crowd. Aggression buys PnL share at the cost of customer volume.

### E8. Capacity, skew, γ with the formula book (200 int, 33 sessions; `g4_capacity.csv`)
- Use the capacity fully: cap_frac 0.97, book_frac 1.0, hedge_frac 0.99 gives **+13.3k (se 0.9k)**, zero penalties.
- γ 1.5 +2.4k, γ 3 −9.9k. Inventory skew 0 / 6 / 15 bps: no difference.

### E9. Rival fields and hidden-setting robustness (candidate = formula book + E8 settings, 200 int, 22 sessions)
- Fields none / naive / tight / fierce / brutal: 202k / 192k / 187k / 179k / 176k. The book is field-independent (~250k
  inventory, ~55k impact). Flow-only ranges 67k → 30k.
- Hidden settings (candidate / roster unknown / flow-only):

  | Setting | Candidate | Roster unknown | Flow-only |
  | --- | ---: | ---: | ---: |
  | accuracy ×0.5 | 70k | 44k | 26k |
  | accuracy ×1.5 | 312k | 291k | 65k |
  | horizon 3 | 118k | 85k | 27k |
  | horizon 7 | 181k | 142k | 54k |
  | vol ×1.3 | 264k | 230k | 62k |
  | impact cap ×0.5 | 190k | 164k | 47k |
  | customer limits 1-10 bps | 180k | 155k | 40k |
  | 30 events of 2-5% | 179k | 153k | 45k |

  Every one is positive with p(loss) = 0 for the book strategies.

### E10. Points frontier: order bonus (currency per fill) and volume bonus (bps of notional) (`g5_frontier.csv`, `g6_bonus.csv`)
- Order bonus 3: fills 8.1k → 16.8k and notional 15.4M → 24.5M for −4.0k PnL (−2%).
- Further steps: ob5 176k / 18.8k / 28.5M; ob8 171k / 20.4k / 32.6M; ob5+vb10 171k / 20.3k / 35.3M; ob8+vb8 166k / 21.3k / 37.3M;
  ob20+vb10 148k / 22.9k / 43.9M.
- Shrinking the book (book_frac 0.6 / 0.3) costs far more PnL per extra fill than the bonuses do.

### E11. Horizon-profile learning (per-lag regression, prior = flat over 5 intervals)
- True H = 5: +1.3k (se 0.8k). H = 7: **+18.3k** (se 1.5k). H = 3: −0.1k (a shorter informed move carries less alpha;
  nothing to recover). Kept on.

### E12. Timing and edge cases
- 300 RFQs every interval: max call 17 ms. Zero-RFQ sessions: no errors, PnL 0.

### E13. Named strategies, 400 int, 33 sessions, solo, informed field (`r400_solo_informed.json`)
| Bot | PnL | se | Fills | Notional |
| --- | ---: | ---: | ---: | ---: |
| starter | 7.1k | 0.1k | 4.3k | 5.9M |
| flow | 61.4k | 4.7k | 42.0k | 71.5M |
| alpha | 348.3k | 10.0k | 32.8k | 47.3M |
| balanced | 328.7k | 10.0k | 39.8k | 65.7M |
| volume | 299.1k | 9.9k | 44.3k | 82.1M |

### E14. Shared arena: alpha, balanced, volume, flow + 2 starters (200 int, 22 sessions; `arena_mixed.json`)
- alpha 78.7k (2.3k fills), balanced 68.5k (5.9k), volume 26.7k (13.1k, **p(loss) 0.23**), flow **−2.8k** (p(loss) 0.50),
  starters ~0.5k.
- Against alpha-aware rivals the volume bonuses buy exactly the flow they overpay for (smart markout −9.1k). The exchange
  book is what keeps PnL robustly positive.

### E15. Fair-estimate refinements in the crowd
- Age-based expected decay (lognormal half-life, Gauss-Hermite) instead of one exponential: mean error 6.43 vs 6.76 bps,
  **max 46 vs 129 bps**.
- Impact-uncertainty margin unc_z (break-even widened by z × sd of the impact estimate), balanced in the crowd:
  z 0 / 1 / 2 → 45.1k / 49.8k / 57.1k, fills 7.2k / 5.8k / 4.7k. Flow-only: −2.5k (z 0) → +0.9k (z 1.5). A PnL-vs-volume
  dial; default z = 1.

### E16. Fields against the named strategies (solo, 200 int, 22 sessions)
| Field | alpha | balanced | volume | flow |
| --- | ---: | ---: | ---: | ---: |
| naive | 187k | 182k | 166k | 43k |
| fierce | 173k | 163k | 144k | 19k |
| brutal | 168k | 157k | 135k | 9.6k (p(loss) 0.27) |

### E17. History replay (real prices + real RFQs, 289 int, 11 sessions differing in limits and field draws)
- starter 5.1k, flow 56.0k, **alpha 250.9k, balanced 241.7k, volume 221.9k**.
- Balanced with the roster unknown (learned from scratch, no in-sample advantage): 216.1k; against the fierce field
  226.8k / 201.1k.
- Per interval this equals the synthetic results (alpha 0.87k per interval in both), so the synthetic market is faithful.

### E18. Re-entry rows and crowd adaptation (5 book bots in one arena, 200 int, 22 sessions)
- A heavier crowd lowers everyone: balanced 33k with p(loss) 0.23. Re-entering at rows [0,3,6] made it worse (6.6k, or −11.8k
  with λ 0.35). Kept row 0 only.
- **Second sim fidelity fix:** when a dealer's trades are in flight, the runner sets hedge_wanted and calls hedge() once
  they are acknowledged (same price_version). Without that call, rivals' trades in that window merged into the next tick
  as fair moves.
- Online crowd estimate (others' impact along our signal / our filled book impact) shrinking the book by 1 + w·crowd:
  - non-adapting bots 60-62k vs adapting 47k (w 0.5) / 17.5k (w 1);
  - unilateral restraint hands the pie to the aggressive traders, so `crowd_w = 0`. The estimator is kept for diagnostics.

### E19. Mixed arena on the corrected engine (`arena_mixed_v2.json`)
alpha 77.9k, balanced 64.4k, volume 37.4k (p(loss) 0.14), flow 0.5k (p(loss) 0.50), starters 0.6k.

### E20. Bonus budget: bonuses fade when realised flow PnL (fill vs our fair 5 intervals later) falls below −budget × intervals
- Solo, volume: budget 50 / 100 / 200 → +8.1k / +2.9k / +0.5k, fills −15% / −4% / 0%.
- Crowd (alpha, balanced, 3× volume, starter): volume without budget **−1.7k (p(loss) 0.59)**, budget 100 **+35.8k**,
  budget 50 +40.6k.
- Set: alpha 30, balanced 50, volume 100.

| 400 int, solo, informed | PnL | Fills | Notional |
| --- | ---: | ---: | ---: |
| alpha | 352.4k | 29.9k | 40.1M |
| balanced | 336.4k | 38.0k | 59.5M |
| volume | 307.9k | 43.0k | 76.8M |

### E21. Fast row 0
At an interval's first call, quote() only ingests the RFQs and returns no quotes, so book orders go out sooner; the
matching uses the latest quote anyway.
- Solo parity −1.6k (se 0.6k) of 176k. With quotes on every row (live-like) and 300 RFQs: max call 29 ms.
- The latency gain cannot be measured in the sim (no latency model).

### E22. Final checks (current strategies)
- Replay (289 int): alpha 251.6k, balanced 240.7k, volume 224.0k; balanced with no roster prior 216.0k.
- Fierce field, 400 int: alpha 342.0k, balanced 322.3k, volume 299.7k.
- Worst case for impact tracking, where price_version also moves on every trade (engine option `version_on_trade`; the bot
  rescales its clock when it sees > 10 versions per interval):
  - arena: alpha 78.4k, balanced 71.7k, volume 61.4k, all p(loss) 0;
  - flow-only −18.6k (p(loss) 0.91): **do not submit flow-only.**

## 2026-11-08: open rules, structural edges (`EDGES.md`)

### E23. Deeper EDA (`analysis/eda_edges.py`, `analysis/eda_formula_fair.py`)
- The history has no events.
- Correctness draws are independent across RFQs. The aggregated signal is linear (slope 1.07, no saturation). Customers
  don't react to past moves.
- Accuracy is flat by position in the interval, RFQ count, session time, product depth and size. The BUY/SELL difference
  comes from the history's downward drift.
- **Formula-implied legs:** a weighted LS of the 250 formula screens gives every leg within 1.8 bps of its price (Huber fit:
  3.3 bps even with 20 formula products impacted by 50 bps).

### E24. Fair-estimate error in a 3-racer crowd (`analysis/diag_fair.py`, true fair from the sim)

| \|err\| on legs, bps | crowd trades legs; versions normal | legs; version moves on trades | every product; normal | every product; version moves |
| --- | ---: | ---: | ---: | ---: |
| tracked fair (current) | 6.4 | 31.4 | 6.0 | 30.0 |
| untracked (screen less own impact) | 31.5 | 31.4 | 31.5 | 30.0 |
| hybrid, leg weight 1 | 3.7 | 6.3 | 4.2 | 25.6 |
| **hybrid, leg weight 0.1** (default) | **2.9** | **4.2** | **3.8** | 25.8 |

The last column cannot be solved: the crowd's impact sits on every product and the version gives no clue.

### E25. Arena A1: 6 racers (legs only, no limit price, book_gamma 0.75), random order, 12 x 60 int (`results/edges/a1.txt`)

| candidate | PnL | diff vs bal | impact cost | exchange units |
| --- | ---: | ---: | ---: | ---: |
| balanced | 28.1k | | 19.5k | 69k |
| + fade | 30.6k | +2.5k (se 1.4k) | 16.5k | 158k |
| + hybrid fair | 28.6k | +0.5k (0.8k) | 17.4k | 67k |
| **+ hybrid + fade** | **40.2k** | **+12.1k (1.4k)** | **2.8k** | 135k |
| book retries on every row | 24.0k | −4.0k (1.4k) | 23.0k | 76k |

- The racers lose about 15k each.
- The fade only pays with an accurate fair. Retrying the book after the crowd has moved the price pays the crowd's impact,
  so it is dropped.
- First fade version (selling any impact, including our own) lost 3.3k in a 20-interval solo run because of self round
  trips. It now fades only the part of the deviation other dealers caused (own trades tracked on the same decay ring).

### E26. Event versions, solo, 30 events of 1-3 %, 12 x 100 int (bot before the jump-timing fix)

| bot \ customers | see the jumps | don't see them |
| --- | ---: | ---: |
| event_mode off | 74.4k | 72.8k |
| informed | +0.4k (0.9k) | −0.1k (1.0k) |
| informed, E[J²] = μ² | −0.3k (0.6k) | +0.9k (0.6k) |
| event_scale 0.5 | −0.8k (0.5k) | −0.2k (0.4k) |

Events are too rare and too small for either answer to matter much. Keep `off` until the organisers answer.

### E27. Arenas A2-A6: hybrid + fade variants vs balanced (12 x 60 int, paired seeds; `results/edges/a2..a6.txt`)

| Arena | balanced | hf | margin 2 | margin 10 | fade_k 0.5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| A2 racers6, we are always last | 28.3k | +5.5k (1.2k) | +5.3k (1.2k) | +6.4k (1.1k) | +6.5k (1.2k) |
| A3 mixed6 (3 racers + 3 balanced-like) | 12.1k | +4.3k (2.0k) | +4.1k (2.9k) | +5.9k (2.2k) | +4.4k (2.7k) |
| A4 hedgers6 (flow-only rivals) | 32.4k | +0.1k (0.6k) | −1.9k (0.8k) | −0.0k (0.6k) | +0.0k (0.6k) |
| A5 racers6, version moves on trades | 24.2k | +12.2k (1.3k) | +15.1k (1.7k) | +10.9k (1.9k) | +11.2k (1.5k) |
| A6 racers6f (racers on every product) | 12.8k | +102.4k (3.6k) | +100.0k (4.1k) | +102.9k (3.5k) | +110.0k (3.4k) |

- Never negative except margin 2 in A4 (over-trading with nothing to fade).
- In A6 the racers' impact becomes our income (impact cost −138k).
- Chosen: margin 5, fade_k 0.5.

### E28. New builds, solo, 12 x 100 int, 30 events of 1-3 % (customers see the jumps)

| bot | PnL | diff vs balanced (se) | fills | notional |
| --- | ---: | ---: | ---: | ---: |
| kalp_r6_balanced | ≈72.6k (hf PnL + 0.4k) | | | |
| kalp_r6_balanced_hf | 72.2k | −0.4k (0.6k) | 9.21k | 14.4M |
| kalp_r6_balanced_hf_ev | 74.3k | +1.7k (1.2k) | 9.11k | 14.2M |
| kalp_r6_alpha_hf | 75.6k | +3.1k (0.9k) | 7.46k | 10.0M |
| kalp_r6_volume_hf | 64.5k | −8.0k (0.7k) | 10.2k | 17.9M |

Note: balanced's own row was cut from the saved output; the diffs are paired against it.

Timing on an idle machine, 40 int with 3 rivals: max call 47 ms (balanced 23 ms), no errors. The run that was loaded with 10
workers showed calls up to 2.5 s, which is CPU contention, not the bot. Bad inputs (empty or None market) return
{} / [] without raising.

## 2026-11-13: the organisers' full kit, live facts, and the final bot

The kit, the facts and what they changed are in `LIVE_FACTS.md`.

### E29. First real-runner demo (40 int, history replay, vs our alpha bot): the race is lost from hedge()

- Result: balanced_hf **+3.6k** against kalp_r6_alpha **+21.3k**.
- The alpha bot traded first in **36 of 40** intervals.
- In the real runner the row-0 book in `hedge()` waits for `quote()`, the fills, and one `on_customer_result()` call per
  RFQ.
- Fix: `early_book=True`. `on_market()`, the first callback after a match, returns the limit-priced book as one trades
  action.

### E30. Early book in the sim (sim now calls on_market first, with the pre-match portfolio, as the runner does)

Arenas, 10 x 60 intervals:

| crowd | early book | late (hedge) book | alpha_hf |
| --- | ---: | ---: | ---: |
| racers6 (rivals early too) | 35.9k | −0.8k (2.2k) | +2.8k (1.1k) |
| mixed6 | 14.6k | **−27.4k (4.7k)**, PnL negative | +2.0k (3.2k) |

### E31. Max-risk breaches from the early book, fixed

- The book was sized on positions before the last match's fills. It assumed the pending fills in the wrong direction (a
  sell-side worst case for a buy).
- Result: 1.1-1.8 breaches per 60 intervals, i.e. 7-12 per 400-interval session. Above 10 the bot is halted.
- Fix:
  - each trade is capped as if all our open quotes in its own direction filled, on a running position that includes the
    batch;
  - caps shrink by 5 % per breach from the 3rd.
- After the fix: 22 → 1 breach in 8 x 60 intervals.

### E32. Early book traded ~70 % more units solo (impact 32.8k vs 17.8k)

- Cause: the next call after `on_market` sees the same price version. The impact tracker read our rejected chunks as
  negative rival impact, and the hedge reconcile corrected them a second time.
- Fix: `on_ack()` reconciles exactly from the executions, and impact tracking pauses until the ack. The sim now calls
  `on_ack`.
- Solo after the fix (2 x 60 int): early 67.1k against late 68.7k, with the same impact (31.6k vs 31.4k) and the same
  units.

### E33. Speed

- **numpy BLAS threads:** live, numpy is single-threaded. Locally, multithreaded BLAS made calls ~10x slower under load
  (300 ms vs 23 ms). The sim package now sets the thread variables to 1, and the sim grids run in ~30 s instead of minutes.
- **Setup in `Dealer()`:** the one-off setup took 0.22-0.36 s in the first callback. It now runs in `Dealer()` from the
  embedded `SPECS_R6`, checked against the live products on the first market. `Dealer()` takes 0.29 s; the first
  `on_market` 30 ms.
- **Vectorised `quote()`** over RFQs: same quotes (one-tick differences come from repeated calls, not the vectorisation);
  5-7 ms against 9 ms.
- **Pre-flight on numpy 2.3.5 / websockets 16.0** (the live versions): passes; `on_market()` is recognised.
- **Contention demo**, 7 bots pinned to 2 CPUs (~0.25 CPU per process), 40 intervals:
  - no timeouts or SLOW warnings; 3 STALE_PRICE rejects;
  - all bots skip ~350 stale updates;
  - **ours +4.8k (2nd of 7), 1,540 fills**; alpha_hf +21.2k (314 fills); volume −10.6k (2,127 fills); flow −3.2k.

### E34. Flow-share controller (`share_target`), solo grids 8-10 x 60 int

| field | none | target 0.15, loss 5 % | target 0.25, loss 5 % | target 0.25, loss 10 % |
| --- | ---: | ---: | ---: | ---: |
| informed: PnL / fills | 42.5k / 4,099 | −0.3k / 4,425 | −0.7k / 4,427 | −0.4k / 4,504 |
| fierce | 42.3k / 3,513 | −1.1k / 3,918 | −1.1k / 3,950 | −1.3k / 4,140 |
| war (rivals through fair on every RFQ) | 40.0k / 2,894 | −0.7k / 3,361 | −1.8k / 3,363 | −2.9k / 3,627 |

- The bot already keeps ~30 % of RFQs even against the war field (through_max 40 bps, cheap orders on low-priced products).
- The controller adds +8-16 % fills for 1-4 % of PnL.

### E35. Real-runner batch (12 sessions, 40 int, 7 bots on 2 CPUs each) and the final bot

Our candidate is dealer_1. The opponents are alpha_hf, alpha, volume, flow, core and the organisers' starter. History
starts: rows 0, 1000, 2000 (`analysis/live_batch.py`, `results/edges/lb1.txt`).

| candidate | mean PnL | fills / 40 int | ranks (of 7) |
| --- | ---: | ---: | --- |
| balanced_hf | +13.4k | 978 | 5, 2, 1 |
| alpha_hf + share 0.15 | +6.1k | 1,037 | 4, 1, 2 |
| balanced_hf, half bonuses | +13.2k | 466 | 6, 1, 1 |
| alpha_hf | +6.5k | 488 | 3, 1, 1 |

- The sessions are very noisy: the same opponent scores 7-31k on one window, depending on timing.
- Balanced is not worse on PnL than alpha on the real engine, with twice the fills.
- **Final = balanced_hf + share_target 0.15 (loss_frac 0.05) = `kalp_r6_final.py`**.

Full-session sim (4 x 400 int, fierce field):

| bot | PnL | fills | notional | breaches | halts | losing sessions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| final | 297k (se 33k) | 37.5k | 56.6M | 0.5 | 0 | 0 |
| balanced_hf | 305k (+7.6k, se 1.3k) | 35.5k | 53.5M | 0.5 | 0 | 0 |

Pre-flight on numpy 2.3.5 / websockets 16 passes; it recognises `on_market`, `on_ack` and `on_customer_result`.

`--rfq-mode zero` and `max` ran clean. Max lost 7.7k in 12 intervals: random sides carry no signal, so the alpha book
trades noise. The online profile learner (prior worth ~60 intervals) shrinks the signal weight toward the realised one
over a session.

### E36. Speed work on the race path (2026-11-13, numpy single-threaded as live)

Only exchange trades race (arrival order at the exchange). RFQs do not: the best quote wins and ties are random.

| callback | before | after |
| --- | ---: | ---: |
| `on_market` (alpha book) | 4.15 ms | **1.13 ms** |
| `hedge` (fade, limits) | 1.82 ms | 0.88 ms |
| `quote` | 2.17 ms | 1.96 ms; skipped on mid-interval updates |

What changed:
- **Book:** vectorised, with an exact scalar loop only for products in a group that could leave its cap.
- **Housekeeping:** accuracy stats, flow controller and profile learner are deferred to the next callback.
- **Impact decay:** slices of doubled, reversed tables instead of a 300 x 240 gather.
- **dict -> array:** by key order.
- **Pending-quote totals:** kept by `quote()`.
- **RFQ intake:** batched.
- **Fair solve:** one Huber pass on the fast path.
- **Limit prices:** rounded to 4 decimals.
- **GC:** off the race path (a collection per interval in the housekeeping).
- **Re-quote:** skipped on mid-interval updates (`quote_from_row=7`, wall-clock fallback at 60 % of the interval), so
  the fade's `hedge()` follows a price update directly.

Checks:
- **Group caps** now use the worst case of every pending quote in the group, in both directions. Max-risk breaches: 0
  in 8 x 60 intervals and 0.0 in three 16-session arenas.
- **Same PnL in the sim** (16 x 60 int, paired, optimised minus before): racers6 −0.4k (se 0.8k), mixed6 −1.4k (1.6k),
  hedgers6 −0.1k (0.8k).
- **Chunks** (12 x 60 int): 1 chunk −5.5k (2.3k) in racers6 and −5.0k (2.0k) in mixed6; 2 chunks −1.6k (1.4k) and
  +1.5k (1.9k). Kept 3, although 405 trade items cost the runner ~1.4 ms against ~0.5 ms for 135.
- **Runner overhead we cannot change:** the market message into the bot is 71 KB (0.5 ms of pickling).

Real runner, 7 bots on 2 CPUs, 40 intervals:
- vs six rivals rebuilt from the same fast code (3 sessions): +16.3k mean, 1,297 fills, ranks 1 / 4 / 1; first to the
  exchange in 50 % of intervals.
- head to head, optimised = dealer_1, pre-optimisation = dealer_2, alpha_hf (fast) = dealer_3 (6 sessions, 240
  intervals): first in **33.8 %** / 28.8 % / 27.5 %; mean rank 2.66 / 2.87 / 2.79. PnL +5.7k against +4.1k (noise).
- So 3 ms of compute moves the arrival order only a little: the exchange's random send order and the OS scheduler
  dominate. The large step was moving the book to `on_market` (E29-E30).


## 2026-11-13 (evening): kit re-check, robustness grid, the no-information cliff, signal gate

The Drive folder of 2026-11-13 was re-downloaded: `r6/` and `kit/` are byte-identical to the repo. New: `kit/impact_explorer.py`,
`examples/impact_dealer.py`, the R5 official results (`r5/scoring.csv`, `cumulative_scores.csv`, `timeouts.csv`). Round constants
confirmed: 400 intervals, 1,000 sessions, 0-300 RFQs per interval (history: 159 per interval on average), 10 breaches, settlement 1
interval after the close.

### E37. Robustness grid of the final bot (solo, 12 x 400 intervals, fierce field unless stated; PnL per session)

| scenario | PnL | se | p(loss) | fills | notional | note |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| baseline | 307k | 15k | 0 | 37.4k | 58.2M | edge −22k, inventory +470k, fees 25k, impact 116k |
| **accuracy x0 (customers carry no information)** | **−34.7k** | 5.6k | **1.00** | 40.3k | 74.8M | edge −16.6k, inventory −6.7k, fees+impact 11.4k |
| accuracy x0.5 | 62.5k | 10k | 0.08 | 42.3k | 72.9M | |
| accuracy x1.5 | 586k | 20k | 0 | 31.2k | 44.9M | |
| horizon 3 / 8 | 179k / 367k | 15k / 17k | 0 / 0 | | | |
| field war / brutal / none | 282k / 294k / 358k | | 0 | 29.3k / 35.4k / 40.7k | | |
| customer limits 1-10 bps | 307k | 16k | 0 | 34.7k | 51.5M | |
| impact cap x0.5 / x2 | 320k / 304k | | 0 | | | |
| vol x1.5 / x0.7 | 607k / 157k | | 0 | | | |
| unknown customer ids (learned from 0.5) | 275k | 15k | 0 | 37.9k | 59.9M | |
| 300 RFQs every interval | 554k | 17k | 0 | 64.4k | 90.9M | |
| 30 events of 1-3 % | 311k | 14k | 0 | | | |
| history replay (289 int, 6 sessions) | 228k | 0.6k | 0 | 28.8k | 41.3M | |
| price_version moves on trades | 284k | 14k | 0 | | | interval penalties 82 |
| shared crowd of 6 (alpha_hf, balanced_hf, volume_hf, flow, starter), 8 x 400 | 126k | 12k | 0 | 6.3k | 13.8M | alpha_hf 152k (+26k, se 9k) with 4.3k fills / 5.4M; balanced_hf 135k; volume_hf 110k; flow −24k |

- No halts anywhere; at most 0.2 breaches per session.
- **The one cliff is customers without information.** The flow-loss budget never triggered because its fixed allowance
  (50 per interval = 20k per session) covered the loss from the through-fair bonuses, and the exchange book trades noise
  until the profile learner has shrunk the signal.
- In the crowd the book's impact cost doubles (253k vs 116k solo) while the alpha stays ~437k: with 22 rivals on the same
  public signal the book is the part of the PnL at risk.

### E38. Flow-loss allowance and profile prior (paired, solo, 12 x 400; diff vs the final of E35, se in brackets)

| variant | normal | accuracy x0 | accuracy x0.5 |
| --- | ---: | ---: | ---: |
| final (budget 50, prior 60, loss_frac 0.05) | 307k | −34.7k | 62.5k |
| budget 10 | +2.4k (1.5k), fills −5 % | +12.4k (1.9k) | +7.2k (2.3k) |
| budget 10, prior 30 | +2.7k (2.0k) | +18.4k (2.6k) | +5.0k (3.5k) |
| budget 10, prior 30, loss_frac 0.08 | +0.0k (1.9k) | +17.6k (2.5k) | +4.2k (2.1k) |
| budget ~0, prior 30, loss_frac 0.08 | +2.9k (1.7k) | +20.6k (3.2k), p(loss) 0.75 | +8.1k (2.9k) |

- The fixed allowance buys nothing in the normal world (realised flow PnL is positive there: fills carry alpha) and costs 12-20k
  when there is no alpha. Residual at x0: −14k = the book trading noise (fees 2.3k, impact 6.8k) plus −5k of flow.

### E39. Crowd variants in the shared arena of E37 (6 x 400, same seeds, rivals fixed)

| candidate | PnL | fills | notional |
| --- | ---: | ---: | ---: |
| final | 115.7k | 6.4k | 13.9M |
| crowd_w 1 | 105.4k | 7.4k | 15.7M |
| book_gamma 2.5 | 115.4k | 7.9k | 16.3M |
| crowd_w 1 + gamma 2.5 | 99.9k | 7.1k | 16.3M |

- Crowd adaptation loses, as in E18. A smaller book ties on PnL with 24 % more fills; tested in a heavier crowd in E40.

### E40. Signal gate (paired, solo, 12 x 400 unless stated): old final (v1) / new final (gate) / new without gate

New final = v1 with bonus_budget 5 (band 100), loss_frac 0.08, profile_prior 30 and the **signal gate**: from interval 15 the
expected move is scaled by clip((t − 1) / 1.5, 0, 1), t = cumulative t-statistic of realised one-interval returns on the RFQ
signal (the profile learner's sums over the horizon lags). Under pure noise t ~ N(0, 1); with the history's accuracies t ≈ 2.6
after 10 intervals and ≈ 5 after 40.

| scenario | v1 | new (gate) | new, no gate |
| --- | ---: | ---: | ---: |
| normal | 306.9k | 307.8k | 308.6k |
| accuracy x0 | −34.7k (p(loss) 1.00) | **−1.2k** (0.42) | −15.0k (0.75) |
| accuracy x0.25 | −11.3k (0.75) | **+7.0k** (0.33) | +2.2k (0.42) |
| accuracy x0.5 | 62.5k | 64.1k | 70.1k |
| horizon 3 | 178.7k | 182.2k | 182.3k |
| unknown ids, accuracy x0.5 | 39.5k | 43.5k | 47.6k |
| history replay (6 x 289) | 227.5k | 227.5k | 228.2k |
| war field | 281.7k | 285.1k | 284.3k |

- The gate costs nothing with informed customers and closes the cliff. It gives back ~6k of 70k at half accuracy (partial
  closures early in a session). Adopted.
- A 10-bot crowd (candidate + 4 alpha_hf + 2 balanced_hf + volume_hf + flow + starter, 8 x 200): **everyone ≈ 0**: final −0.3k
  (p(loss) 0.5), alpha_hf clones −3.6k to +7.7k, balanced_hf −10k, volume_hf −20k, flow −12k. Each book bot pays ~142k impact +
  19k fees for ~165k of alpha. book_gamma 2.5 / 2.0: +0.1k / −1.4k (no help).

### E41. Book controller (row-0 executions marked at fair `horizon` intervals later, net of price and fee; book scaled by
clip(t / 2, 0.25, 1) from interval 20)

| scenario | without | with |
| --- | ---: | ---: |
| solo normal | 307.8k | 304.5k |
| solo accuracy x0 | −1.2k | −0.5k |
| solo accuracy x0.5 | 64.1k | 59.8k |
| replay | 227.5k | 227.4k |
| crowd of 6 (6 x 400) | 124.0k | 128.7k |
| crowd of 10 (8 x 200) | −4.0k | −6.7k (impact 136k vs 137k: the controller did not fire) |

- Diagnostic (`scratchpad diag_bk.py`, one crowd-10 session of 120 intervals, executions logged): the bot's own mark of its
  row-0 book is **+29.4k**, the true-fair mark 5 intervals later **+30.3k** (20 intervals later +18.3k). So the measure is
  unbiased in a crowd, and **the row-0 book is still profitable (~+100k per 400 intervals) in the 10-bot crowd**; the
  controller was right to leave it open. The candidate's total was only +4.9k: the loss is in the other exchange trading of
  `hedge()` (fades, post-fill re-targets, limit trades) under crowd impact. Attribution in E42.

### E42. Where the crowd loss comes from (clone crowd of 10, 6 x 150, seeds 7300; alpha_hf clones for reference)

| candidate | PnL | p(loss) | fees | impact | inventory |
| --- | ---: | ---: | ---: | ---: | ---: |
| final (fade on, k 0.5) | 12.6k | 0.33 | 14.1k | 102k | 132k |
| **fade off** | **21.4k** | 0.17 | 4.9k | 69k | 102k |
| fade k 1.0 | −13.5k | 0.83 | 18.9k | 114k | 123k |
| book off (flow + fade) | −13.3k | 0.83 | 12.0k | 59k | 64k |

- Against nine clones that fade each other there is no overshoot left: the fade earns ~30k of inventory but pays 33k of
  impact and 9k of fees. Against naive racers (E27) it earned +5k to +110k per 60 intervals, with margin 10 bps as good as
  margin 5. E43 tests a wider margin as the compromise.
- The book is needed in every crowd (book off: −13k).
- Controller early-closure sensitivity, solo normal, paired with no controller (307.8k): default (from 20, w 2, floor 0.25)
  304.5k; from 30, w 1: 306.5k; **from 40, w 1, floor 0.4: 307.6k** (adopted: free solo, a backstop for crowds in which the
  row-0 book itself loses).

### E43. Fade margin in the clone crowds (same seeds as E42 for the 10-crowd)

| candidate | clone crowd of 10 (6 x 150) | clone crowd of 6 (6 x 200) |
| --- | ---: | ---: |
| final (margin 5) | 12.6k (se 8.3k) | 56.5k (4.9k) |
| margin 10 | 6.1k (6.5k) | 52.2k (9.3k) |
| margin 15 | 14.6k (6.1k) | |
| fade off | 21.4k (7.4k) | 55.3k (4.0k) |

- A wider margin does not rescue the clone crowd and the 6-crowd is a tie. **Decision: fade stays on at margin 5, k 0.5.** Its
  only losing case is a crowd of bots that fade each other (−9k per 150 intervals, 1.3 se); against racers without limit prices
  or fades it is the largest edge (E27: +5k to +110k per 60 intervals), and that is the likelier live rival.

### Final (2026-11-13 evening): `kalp_r6_final.py` -> `final_submission/3089_round6.py`

= the morning's final + signal gate (E40) + bonus_budget 5 / band 100 / loss_frac 0.08 / profile_prior 30 (E38) + book
controller from 40, w 1, floor 0.4 (E41-E42) + impact-decay tables from the live `interval_seconds` + rejected-batch ack
handling. Solo 12 x 400 fierce: 307.6k (v1 306.9k); accuracy x0: ≈ −0.5k (v1 −34.7k). Pre-flight and the zero / max demos
re-run on the submission file.

### E44. Penalties on the official engine: in-flight trades (2026-11-13, ~1 h before the deadline)
- 28 official demo sessions (7-bot arenas): the old final paid 1,430 penalties per session, mostly one halted session
  (32.3k). Cause: on_market() traded from a portfolio that did not include our own unacknowledged hedge batch (live
  latency; the fast sim executes trades synchronously). Both batches filled: A041 +99 -> -168 (max_risk 150), 7 breaches
  in one batch, halted. Same race in quote(): sized against a position missing in-flight trades (customer-fill breaches).
- Fix: FIFO of sent-but-unacked trade batches (`infl`). on_market() targets assume they fill, caps assume the worst case
  either way. quote() limit checks include them. on_ack() pops them in order. on_market()'s pending fills = every quote
  of the interval (a cancel can arrive after the match). The sim now acks every trade batch, as live.
- Official arena, all 6 real windows (starts 300/1100/1900, seeds 11/12), old -> new: penalties per session 6,417 -> 318,
  max-risk breaches 25 -> 6, halted sessions 1 -> 0, PnL per session +951 -> -3,492, average rank of 7 3.7 -> 4.2. The halted
  session (1100, seed 12) went from last (-11,013) to first (+3,888). First 3 windows alone: penalties 4,262 -> 1,008, breaches 9 -> 3. PnL is not comparable
  (every unchanged bot also moved by -1k to -17k in the rerun). Fast sim: identical / +2.7k (se 1.0k). Pre-flight passed.
- Not fixed: 19 % of our trade batches are rejected whole as STALE_PRICE (lag > 2 versions), so corrective hedges can
  miss checkpoints (carried interval penalties). Lag is wall-clock (3 sessions x 7 bots on 12 cores), not bot compute.
- More official-engine sessions (synthetic seed104; uninformed customers L0 seed201; 3 each, paired with the old runs):
  over all 12, penalties per session 3,276 -> 160, breaches 28 -> 6, halts 1 -> 0, PnL -6,049 -> -7,238 (noise).
- Fast sim with a latency model (new `latency` / `stale` options in engine6: the on_market() batch lands after quote();
  a hedge batch is late by one row with probability `latency`; a late batch is rejected whole with probability `stale`),
  paired, 110 x 400 intervals each: A (0.3 / 0.2, fierce) new - old -5,313 (se 864); B (0.6 / 0.3, informed) -11,052
  (se 1,043). The model does not reproduce the live failure (old bot 0.03 breaches per session, no halts, vs 4.2 per
  session on the official engine), so it measures the fix's cost (1.7-3.4 % of PnL), not its benefit.
- Decision (2026-11-13 23:45): keep the new file. A halt (1 in 28 official sessions) forfeits most of a 400-interval
  session; expected cost ~10-15k per session (estimate) > the 5-11k cost of the fix.
