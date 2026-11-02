# Fresh analysis (2 November 2026, evening): high points, low spread, no overfitting

Raj's request after the V5 checkpoint (`raj_v4_final`): step back, analyse afresh, aim for high total points with a low
standard deviation, use Harsh's best bot (`harsh_r4_v1`, still the latest on `r4_harsh`), make ours better, and do not
overfit.

## What drives points and what drives their spread

- Points = PnL rank (1,000) + notional rank (500) + orders rank (500); squared rule, so 1st -> 2nd costs 8.5% of a
  ranking and 2nd -> 4th another 16%. Every ranking needs a positive average PnL: one ineligible cell is a 2,000-point
  swing, the largest single source of spread.
- PnL: mostly the gap book (capacity-bound by the per-product limits); V5's extra over Harsh comes from (a) the
  local-residual forecast, (b) near risk-neutral sizing (risk 1e-6 vs Harsh 1e-4), (c) the customer-impact forecast.
  (b) and (c) raise the per-session PnL sd (V5 16-30k vs Harsh 2-6k). Over a 100-session round that sd shrinks ten-fold,
  so it matters for points only against a rival within a few thousand of our mean, or when the mean itself is near 0.
- Flow ranks: a price war; Harsh's cash-per-order subsidy wins orders, V5's priced flow wins notional more cheaply.

## Lesson from the V5.1 detour (noise)

The non-reverting (`walk` / `basis_walk`) cells have a per-session PnL sd of ~20k for every bot. With 4-6 sessions a
cell's mean has an se of ~8-10k, so differences under ~15-20k are noise: frozen V5 scored +24.2k, -19.6k and -0.9k in
three different seed blocks of essentially the same scenario. Several V5.1 decisions were taken on such cells; they are
re-tested here as one package, not trusted individually. Rule adopted: decide only on paired comparisons over many cells,
judge by the mean and spread over all cells, and confirm on a seed block that played no part in the choice.

## Protocol

- Candidate-independent field (`round4/v5/matrix.py`): every candidate plays the same opponents on the same seeds:
  Harsh v1, V4 (= Kalp's final), a perturbed Harsh (order-cash 4, rank target 1.0), an uncapped V4 (4M gross,
  subsidy 0.3) and 18 generated rivals (competitive / hogwar alternating), 23 seats rotated.
- 12 scenarios (`round4/v5/scenarios.py`: local, kalp_total, no_impact, gap_small, gap_large, fast, slow, walk, reveal,
  vol2, strong_cust, vol_limits) x 4 sessions + Raj's generator (fit, volatile, basis_walk; candidate + Harsh + V4) x 6.
- Selection seeds 5,000,000+ (never used before); the pick is then validated on 6,000,000+.
- Candidates fixed in advance, few and principled: Harsh v1; Harsh-x (Harsh's code with two V5 findings:
  exchange-referenced quotes, risk 1e-5); V5 frozen; V5.1 (regime guard package); V5.1 with risk 1e-5; V5.1 with the
  impact prior halved (0.03); V5.1 with both.
- Score: squared points per cell; mean, sd, min over the 15 cells; mean - sd. Also mean PnL and mean per-session sd.

## Results

(filled in below from `out/v5/fresh_A.json`, `out/v5/fresh_B.json`)

### Batch A (seeds 5,000,000+; Raj cells rescored on the 23-team scale, `python -m round4.v5.rescore`)

| Candidate | Mean pts | Sd | Min | Mean - sd | Mean PnL | Session PnL sd |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Harsh v1 | 1,783 | 106 | 1,597 | 1,677 | 109k | 10.7k |
| Harsh-x (exchange-referenced quotes, risk 1e-5) | 1,880 | 91 | 1,632 | 1,788 | 123k | 17.4k |
| V5 frozen | 1,780 | 478 | 0 | 1,302 | 171k | 32.6k |
| V5.1 (regime-guard package) | 1,887 | 58 | 1,719 | 1,829 | 170k | 31.5k |

Rank patterns (PnL / notional / orders) explain the gap to 2,000:
- Harsh-x wins notional and mostly orders (about 1,500 orders a session) but is 2nd on PnL in every simulator cell, behind
  the uncapped V4 copy (a near pure book earning 150-158k).
- V5 / V5.1 win PnL in most cells (their book alone makes ~200k) and notional, but are 3rd-5th on orders (650-1,100
  orders against ~2,000 for the Harsh copies), and V5.1 loses PnL to the pure book where the impact forecast is absent
  (kalp_total, no_impact). V5 frozen is ineligible again in Raj's basis_walk (-16.3k); V5.1 stays positive (+5.1k).
- Harsh's flow engine buys orders about twice as cheaply as V5's priced flow in this field, so the next candidates keep
  Harsh's engine and add V5's book economics through Harsh's own parameters: `risk` (1e-6) and `flow_weight` (0.005,
  the customer-impact drift; 0.005 ~ 0.046 of an interval sd per RFQ, the training estimate at 30 ticks).

### Batch B (same seeds)

| Candidate | Mean pts | Sd | Min | Mean - sd | Mean PnL | Session PnL sd |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| V5.1, risk 1e-5 | 1,864 | 93 | 1,553 | 1,771 | 157k | 22.4k |
| V5.1, impact 0.03 | 1,892 | 51 | 1,758 | 1,841 | 165k | 29.6k |
| V5.1, risk 1e-5 + impact 0.03 | 1,852 | 77 | 1,629 | 1,776 | 152k | 19.6k |

Lower risk aversion cuts the session sd but costs points: in this field the PnL rank is contested by a pure book, and
the extra book is what wins it. Halving the impact prior costs nothing measurable (all within noise of V5.1).

### Decision rule (written before batches C and D were read)

1. Highest mean - sd over the 15 cells of the selection matrix.
2. If another candidate is within 30 points (about one rank step in one ranking in one cell, i.e. noise), prefer
   (a) less reliance on uncertain assumptions (smaller impact prior, no untested code), then (b) lower session PnL sd,
   then (c) less code.
3. Validate the pick against Harsh v1 and V5 frozen on unused seeds (6,000,000+), more sessions per cell; no tuning after.

### Batches C and D (same seeds)

| Candidate | Mean pts | Sd | Min | Mean - sd | Mean PnL | Session PnL sd |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| hx6: Harsh v1, exchange-ref quotes, risk 1e-6 | 1,847 | 109 | 1,632 | 1,738 | 134k | 22.1k |
| hx6f: hx6 + impact drift (flow_weight .005) | 1,960 | 50 | 1,832 | 1,911 | 162k | 38.2k |
| hx5f: Harsh v1, exchange-ref quotes, risk 1e-5, flow_weight .005 | 1,952 | 44 | 1,872 | 1,908 | 149k | 30.3k |
| V6: V5.1 book + Harsh v1 flow engine (new code) | 1,966 | 42 | 1,915 | 1,924 | 157k | 32.8k |

Pick by the pre-written rule: V6 has the highest mean - sd (1,924), but hx6f (1,911) and hx5f (1,908) are within 30
points (noise). Tie-break (a) prefers Harsh's existing, tested code with three default changes over today's new hybrid
code; (b) prefers hx5f's lower session sd (30.3k vs 38.2k). **Pick: hx5f = `round4/strategies/raj_r4_hx.py`**
(`round4/v5/make_hx.py` writes it from `harsh_r4_v1.py`; the diff is exactly the three defaults and a docstring note).
The pick is fixed now; V6 joins the validation for information only and cannot replace the pick on validation data.
Acceptance for the pick: mean - sd above Harsh v1's and V5's, and no ineligible cell.

## Validation on unused seeds (6,000,000+; 6 sessions per simulator cell, 8 per Raj cell; 23-team scale)

| Candidate | Mean pts | Sd | Min | Mean - sd | Mean PnL | Session PnL sd |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pick hx5f (`raj_r4_hx.py`) | 1,930 | 65 | 1,756 | 1,865 | 137k | 35.8k |
| V6 (information only) | 1,955 | 52 | 1,834 | 1,903 | 145k | 38.4k |
| Harsh v1 | 1,762 | 104 | 1,546 | 1,659 | 107k | 9.3k |
| V5 frozen | 1,916 | 51 | 1,832 | 1,866 | 157k | 42.4k |

Acceptance, as written before the run: the pick beats Harsh v1 clearly (+206 mean - sd) and has no ineligible cell,
but it does **not** beat V5 frozen on this block (1,865 vs 1,866: a tie). V5 was eligible everywhere in this block, but
was ineligible in its non-reverting cell in two of the three earlier blocks. V6 has the best mean - sd on both
independent blocks (1,924 selection, 1,903 validation) and was never ineligible.

Next step, rule fixed before running it: a third, unused block (7,000,000+), finalists V6 and hx5f only, same matrix.
The higher mean - sd wins; if the gap is under 15 points, hx5f (tested code) wins; an ineligible cell disqualifies.

## Final decision (19:10 IST, deadline-driven)

Raj asked for the final bot by 19:20, before the third block finished, so the call uses the two completed independent
blocks. **Final bot: V6 (`round4/strategies/raj_r4_v6.py`, copied to `round4/submission/3089_round4.py`, sha256
`7eced250cd3b297c8ebbb3e656ad6bca327762fb2eaa604ce9f9c3d226dbae5a`).** V6 = V5.1's gap book (local-residual forecast,
online reversion guard, customer-impact drift, near risk-neutral sizing) + Harsh v1's flow engine with
exchange-referenced quotes.

- Best mean - sd of points in both independent blocks: 1,924 (selection, seeds 5M) and 1,903 (validation, seeds 6M);
  mean points 1,966 / 1,955; never ineligible (minimum cell 1,915 / 1,834). hx5f: 1,908 / 1,865; V5 frozen:
  1,302 / 1,866; Harsh v1: 1,677 / 1,659.
- Health: 11 contract tests pass; 0 stops, 0 penalties in 162 matrix sessions; slowest call 167 ms; organiser
  pre-flight passes; a real websocket-runner session (seed 7,100,000) was running cleanly at handover
  (no errors, no slow calls; +127k PnL at interval 49 of 100).
- Caveat: V6's code was assembled today (its two halves were each tested before); hx5f (`raj_r4_hx.py`, Harsh's
  code plus three defaults) is the lower-code-risk fallback, about 15-40 points lower in both blocks. The third block
  (seeds 7M) was still running at the decision. Simulated rivals are assumptions; none of this establishes a live rank.
