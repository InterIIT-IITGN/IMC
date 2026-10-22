# kalp_r2_v4

| | |
| --- | --- |
| File | `round2/strategies/kalp_r2_v4.py` |
| Based on | `kalp_r2_v3.py` (see its explanation for fair value, toxicity layers, the win model and the budget) |
| Status | current Round 2 main line |
| Exchange trading | none by default; penalty guard on; optional `factor_hedge_band` (off) |

## What changed from v3, and why

Per session, v3's edge was steady (sd ~16), but its inventory PnL had sd ~300 and it lost in 30-40% of
sessions. The risk sits in **factor exposure**, not in single products: X_A = A + 2C + 2E and X_B = B + 2D + 2E.

1. **Product skew with a dead zone** (`dead_zone=0.5`). No product skew until a position passes 50% of
   its effective limit, so the product limits get used (utilisation 0.71 -> 0.82). Long 25 C against
   short 50 A is full use of two limits with zero A-risk.
2. **Factor skew, mean-variance** (`gamma=5e-5`, `factor_mode="two"`). The reservation price of product k
   moves by gamma x T_remaining x (w_kA sigma_A^2 X_A + w_kB sigma_B^2 X_B) (Avellaneda-Stoikov). The
   term shrinks as settlement approaches. `factor_mode="one"` applies it only where it makes a quote
   more conservative; that tested worse.
3. **Batch awareness** (`batch_iter=3`, `batch_mix=0.5`). All 50 RFQs match at once. Each quote is priced
   against the exposure expected after this match (current + 0.5 x sum of win probability x fill),
   re-solved three times. This stops every reducing-side quote from firing together and overshooting.
4. `quad` (variance added by the fill itself) is implemented but off: it cost mean without cutting sd.
5. `factor_hedge_band` (off): trade A / B on the exchange to keep each factor within +-band. It exists
   to measure what hedging would buy. Band 0 cuts sd from ~290 to ~110 and losing sessions from ~19% to
   ~9% for ~14/session in fees. That is the team's call (see CLAUDE.md "Open decision").

## Results (round2/experiments_log.md, 2026-10-23)

- Synthetic, medium field, 100 sessions: mean 212, sd 292, 19% losing (v3: ~188, sd ~310, 25-38% losing).
- Toxic situations: v4 >= v3 in every one (+22 to +69), with better worst sessions.
- Replay: same edge as v3; sd lower in every field; losing share unchanged (30-40%) because unhedged
  inventory luck dominates single sessions.

## The limit of skew-only

All 50 RFQs match at once, so whatever we quote, each match lands about +-50 units of factor exposure away from target. The
session sd floor is ~250 at our volume. Over 100 sessions that is +-25-30 on the mean (the total is still
very likely positive). Lowering it needs exchange trades (the hedge band) or less volume.
