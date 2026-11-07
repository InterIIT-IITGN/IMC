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
