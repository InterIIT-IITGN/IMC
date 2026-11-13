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

