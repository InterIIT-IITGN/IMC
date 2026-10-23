# Round 2 strategy ideas: how we beat the field

Grounded in `round1/POSTMORTEM.md` and the R2 simulator (`round2/sim/`). Status: tried / in progress / idea.

## The battlefield

- 1,000 RFQs per session (50 x 20), sizes 2/4/10, five products. About 5,300 units of flow per session.
- A, B random walks (per update sd 0.32 and 0.20, independent). C, D, E trade at formula + a gap
  (sd ~0.11, half-life ~6 s) and settle exactly at the formula.
- Limits: interval 2x end-of-session; penalty per unit per checkpoint. Exchange fee 0.01-0.03/unit, at mid.
- Customer hidden limit (unknown; demo uses 0.03-0.30 from mid). Customers may be toxic (unknown mix).
- The field: 22 other teams who saw R1's results. Expect fewer loss-leaders, more learners and more
  formula pricers than in R1, and almost certainly someone running the exchange gap arb.

## Edges we can own

| # | Edge | Why rivals miss it | Status |
| --- | --- | --- | --- |
| 1 | **Price off the settlement formula, not the exchange price.** Fair C = 2A, D = 2B, E = 2A + 2B | an exchange-priced rival quotes the gap as if it were value; we beat it when the gap is on our side and step aside when it is not | in every kalp_r2 version |
| 2 | **Learned undercutting.** Every RFQ's winning price is public (`on_customer_result`). Model the best rival price per product/size (Kaplan-Meier, since our own wins are censored), choose p to maximise (p - r) x P(win) | fixed-markup rivals cannot follow the market; we sit one tick inside the clearing level whenever that still pays | v2+ |
| 3 | **Reference-frame detection.** Measure rival clearing offsets against both the exchange price and the formula; use the frame with less dispersion | tells us whether the field is formula-aware | v2+ |
| 4 | **Toxicity: VPIN + flow alpha + per-customer markouts.** Informed flow in an interval points the same way; regress the move that followed on the interval's normalised imbalance; score each customer_id by markout | rivals who hedge at once still lose one move per toxic fill; rivals who hold lose the whole move. We lean with the informed flow instead | v3 (gated) |
| 5 | **No hedging; risk-neutral inventory.** Customer flow is uninformed (in R1) and scoring is total PnL, so inventory has no expected cost. Skew only to keep capacity and stay inside limits | hedgers pay fees on every unit (R1: ~5/session each, R2 volume: far more) | all versions |
| 6 | **Worst-case fill budget per product side.** 50 simultaneous RFQs can all fill on one side; quote only what keeps us inside the cap if they all do, best expected profit first | naive per-order limit checks breach (our op_skew_mm port paid 235/session in penalties before this) | all versions |
| 7 | **End-of-session ramp.** Skew reference tightens from interval limit to end limit over the last intervals; final-match budget against end limits | avoids settlement penalties without trading | all versions |

## Strategy families to build and race

1. **kalp_r2 (main line):** edges 1-7. v1 -> v3 so far (see `experiments_log.md`).
2. **Volume undercutter:** min_edge ~0, maximum fills, relies on edge 1 (formula) for profit. Test what
   pure volume is worth when the field is tight.
3. **Size-aware pricer:** R1 clearing edges scaled ~1/size (fixed per-order bonus). Separate models per
   size already exist; next, an explicit per-order (not per-unit) edge floor for 2-lots.
4. **Gap harvester through flow:** tilt the skew so inventory lands on the cheap side of each gap near
   the end of the session (e.g. finish long C when C < 2A); the gap converges at settlement. Pure
   quote-side, no exchange trades.
5. **Arb overlay (team decision):** the R1 exchange gap arb, sized with leftover limit capacity. It
   made 90% of everyone's R1 PnL. It trades on the exchange, so it is off by default under the
   no-hedging rule, but it is not hedging. It is a separate profit source worth roughly 10-30/session
   across three gaps.
6. **Counter-strategies to specific rivals:**
   - against R1 loss-leaders (quote through mid): do not fight them for flow; their clearing levels are
     visible and the KM model simply stops quoting where they sit.
   - against formula pricers: frame detection shows it; compete on cost (no hedge fees) and size.
   - against learners that undercut by a tick: they follow us down. Defend with a hard floor at
     reservation + min_edge, and test whether the floor holds in a mirror match.

## Open questions

- Live hidden-limit distribution (learn from expiries: the KM rival model already treats expired RFQs
  as "no binding rival"; the hidden limit itself is still a prior).
- How variable is the inventory PnL we accept? sd ~200-300/session without hedging versus ~15-60 for a
  hedger. Over 100 sessions that is +-25 on the mean: fine if our mean edge is larger, a risk if it is not.
- Are R2 customer ids stable (R1: kit positional ids `customer-1..N`)? The per-customer layer is
  harmless if not.
