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
