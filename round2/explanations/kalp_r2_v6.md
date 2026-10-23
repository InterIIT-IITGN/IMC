# kalp_r2_v6 (submitted as 3089_round2.py)

v5 (v4 quoting + exchange gap arb on C-2A and D-2B, held to settlement, no inventory hedging) with two changes:
1. `lam_o` 0.4: each fill carries a shadow value in the pricing objective, P(win) x (q x edge + lam_o). Small orders tighten most; wins
   about 20-30% more orders at no measured PnL cost (orders are half of the customer-flow points).
2. `oversub` 0.4: the worst-case fill budget per product side is scaled to 40%. This cuts the session PnL sd (inventory risk) so the
   100-session average PnL stays above zero (the eligibility cliff). It was the biggest win in the points sim: 70-90 -> 150-180.

Arb legs are factor neutral; the quoting layer sees only non-arb inventory. The penalty guard is the only other exchange use.
Knobs: oversub, lam_o, arb_frac (1.0), arb_gaps ("CD"), arb_thr (0.10). Numbers: round2/experiments_log.md.
Risks: real rivals' arb share, real hidden limits, toxicity assumptions, live limits/fees (re-check market["products"]).
