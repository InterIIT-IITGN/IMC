# Round 5, phase 2: protect the flow edge, sharpen pricing, explain the R4 top cluster (2026-11-06, ~17:45 IST)

Baseline: `round5/final_submission/3089_round5.py` (v1). Arena (R4 team-model field, rival arb x1.506): 1,874 points on history replay and on
synthflow, 989 on synth (no flow edge). Deadline 23:59 IST. Every change is measured paired (same seeds) against v1 and kept only if it wins.

## Evaluation protocol (applies to every work item)

| Gate | Command | Pass |
| --- | --- | --- |
| A. Arena, flow worlds | `arena.py v1 vX --source replay,synthflow --rows 1800,3001 --opts '{"field":"bots"}'` | vX >= v1 on both (mean over arb 1.0 / 1.506 / 2.4) |
| B. Arena, no-flow world | same with `--source synth` | vX >= v1 − 2% |
| C. Robustness | `run.py vX --source synthflow` with `cust_strength` 0 / 0.5 / 1.5, `field_scale` 0.6 / 1.5 | no cell worse than v1 by > 5% |
| D. Timing / safety | max call < 200 ms in sim; organisers' pre-flight; full-length real-time demo | 0 errors, 0 penalties, no SLOW |

Arena runs use 2 rounds x 12 sessions per source (~2-3 min each); final confirmation 3 x 16.

## Work items, in order

### W1. Online customer-type learning (robustness of the flow edge) — 1 h
- Problem: the flow drift uses fixed types from the EDA. If live ids behave differently, the signal is mis-weighted (or right signal, wrong sign).
- Change: per customer id, an online markout = side x (product price move over the next 10 + 10 ticks) / product tick sd, accumulated
  for every RFQ seen (won or not). The weight w_c = shrunk mean markout, (n x m + k x prior_c) / (n + k), with the EDA type as the prior
  (smart +0.35, dumb −0.35, normal 0, in tick-sd units). D uses w_c / 0.35 instead of ±1, so normal customers with a real signal count too.
- Params: `type_learn` (on/off), `type_k` (prior strength, in RFQs: 50 / 200 / 1000).
- Tests: gates A-B, plus synthflow with **shuffled types** (new `FlowSynth` option `type_perm`: smart/dumb roles given to other ids) and with
  UD5M made smart. Expected: v1 collapses with shuffled types; W1 recovers most of the edge within ~20 intervals.

### W2. Full-length real-time run — 45 min (runs in the background while W1/W3 are coded)
- `r5_demo.py --bot v1 --intervals 100` (≈ 8 min wall time): check the SLOW warnings, the largest callback time as windows fill up, rejects,
  penalties. Repeat for the final candidate.

### W3. Smooth clearing-cost model (replaces the bucketed empirical CDF where data is thin) — 1 h
- Online regression of log(winning giveaway per unit) on [1, log price, log price², log size, phase] (recursive least squares, forgetting
  0.999), with residual sd; P(win | z) = Phi((log z − mu(x)) / s). Blend with the bucket CDF by bucket sample size (n / (n + 20)).
- Params: `clear_model` (bucket / smooth / blend).

### W4. Per-interval budget allocator (Harsh R4) — 45 min
- In `quote()`, compute every RFQ's best bid and EV as now, then fund them in order of EV per subsidy unit until the interval's budget
  share (budget remaining / expected remaining intervals, floor) is used; unfunded RFQs get the break-even quote.
- Params: `alloc` (on/off), `alloc_share`.

### W5. Rival-specific clearing prediction (BotField learned live) — 1.5 h, only if W3 helps
- From `on_customer_result` winner names: per rival, an online version of the BotField model (P(quote through), giveaway curve);
  best-rival distribution = max over rivals. Heavier; do only if W3 shows the clearing model is the bottleneck.

### W6. Rank-aware bid values — 30 min
- Live tallies give our rank in orders and notional. Value per order / notional scaled by the points gain of the next rank (quadratic rule)
  divided by the order or notional gap to it; floor/ceiling 0.5x-2x of lam. Params: `rank_value` (on/off), `rank_gain`.

### W7. Dumb-flow pricing — 30 min
- A dumb customer's fill is expected to move in our favour (−0.2 to −0.45 tick sd). Add the expected favourable move to the RFQ's value
  (`dumb_ticks` < 0 already exists; grid it with the flow on) and test holding dumb fills for one interval instead of netting them at once.

### W8. Ablation + robustness — 45 min
- Switch off each module (flow drift, flow base positions, value bids → books, rand guard, smart charge) on replay + synthflow + synth.
- Session length 50 / 200 intervals; customer strength 0 / 0.5 / 1.5; rival subsidies 0.6 / 1.5.

### W9. The R4 top cluster's extra ~50k/session (research; mostly for R6-R9) — whatever time is left
1. Re-run Bhavay's construction (decayed smart − dumb flow, half-life ~8 intervals, mapped through the formulas) against the leaders'
   base positions and forward returns on R4 live; reconcile with our corr-0.01 test.
2. Event study of 7669's flips: share at row 0 (new RFQs), after the match, after fills; what public variable changed just before.
3. Add RFQ features (open orders per product: count, signed size by customer, normal customers) to the 7669-sign classifier
   (72% with price features only).
4. Normal-customer weight (Bhavay: ~0.3 of smart in R4).

## Decision and release
- Candidate v2 = v1 + every item that passes gates A-D. Rebuild `3089_round5.py`, re-run gates A-D on 3 x 16 sessions, real-time demo,
  commit, push, update PR #22. Hard stop for new features at 22:30 IST; after that only re-runs and the release.
