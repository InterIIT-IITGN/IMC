# Round 5 (products P001-P300, customer types NOT given)

Read the root `CLAUDE.md` (scoring: quadratic PS rule, positive average PnL is the gate) and `round4/README.md` first.

## Where we stand after Round 4

R4 actual (`r4/scoring.csv`): **8th, 901.7** (PnL 120k/session, 18th of 23 -> 68 points; volume 3rd 417; orders 3rd 417).
Cumulative after R4 (`r4/cumulative_scores.csv`, organisers' table): **11th, 1,603.6**.

Lesson: flow was contested (5709, 7882 and we each took ~17% of all RFQs), so **PnL decided the round**. The PnL leaders (7669,
2152, 9786, 4389, 5624) made ~226-240k/session; we made 120k. The team's cross-evaluations had already found Harsh's basis-book
engine (`round4/strategies/harsh_r4_v1.py` -> `bhavay_r4_v3.py`) at ~2x the PnL of the Kalp portfolio optimiser we submitted,
which is about the live gap. R5 therefore starts from the Harsh engine.

## Round 5 kit facts (`r5/`, from the downloaded zip)

- **300 products P001-P300: 50 bases (P001-P050, LAST_PRICE), 250 formula products** (`r5_settlement_rules.csv`), 50 of them with
  a `rand(lo, hi)` term. The exchange code is byte-identical to R4 apart from file names and the product table (checked by diff).
- **100 RFQs per interval** (R4: 50), sizes 2/4/10 equally likely, 12 new customer ids, ~17% of RFQs on base products.
- Limits: bases 50 end / 100 during, fee 0.01; formula products 5-25 end / 10-50 during, fees 0.01-0.05, penalties up to 1,835/unit.
- `r5_participant.py` has **no CUSTOMER_TYPES** (R4 gave them).
- Organisers' check: `python r5/r5_demo.py --bot FILE --check-only`. Submission name `3089_round5.py`.
- Local Python: only 3.15 is installed and numpy 2.3.5 has no wheel for it; `.venv/` (git-ignored) has numpy 2.5.4. The
  organisers run 3.11 + numpy 2.3.5, so keep bots to plain numpy.

## Data study (`round5/hem/analysis/study.py r5`, compare `... r4`)

| | R4 | R5 |
| --- | --- | --- |
| base tick log-sd (median) | 0.32% | 0.33% |
| variance ratio h=50 / 200 | 0.99 / 0.93 | 1.08 / 0.97 (random walks, no drift; momentum t 1.7) |
| base cross-correlation | 0.000 | 0.001 (independent) |
| gap AR(1) phi / half-life | 0.931 / 9.7 ticks | 0.933 / 10.0 ticks |
| gap sd / fee (median) | 9.9 | 15.5 |
| gap-churn bound per interval | 7.6k | 30.4k (4x: the basis book is the PnL engine) |
| gap closes via | exchange price (0.056/tick) | exchange price (0.076/tick); the legs do not react |

No trend book. The money is the exchange-vs-formula gap of the formula products, recycled within the limits.

**Customer types (inferred, `round5/hem/sim/customer_types.py`).** Signed fair move of the RFQ product after the RFQ, per customer,
in per-tick sd x sqrt(30) units (mean markout at 30 ticks; t with overlap adjustment):

| id | train (1-180) | dev (191-240) | holdout (241-299) | type |
| --- | --- | --- | --- | --- |
| TC8R | +0.120 (t 2.4) | +0.048 | +0.088 | smart |
| BL2Y | +0.107 (2.2) | +0.049 | +0.072 | smart |
| PG1H | +0.087 (1.7) | +0.102 | +0.105 | smart |
| UD5M | +0.062 (1.3) | +0.038 | +0.065 | smart (weakest) |
| JH4X, LR8E, QS3Z, EK6B, XF7A | -0.02..+0.03 | mixed | mixed | normal |
| MW1V | -0.063 (-1.2) | -0.093 | -0.150 | dumb |
| YK3S | -0.069 (-1.4) | -0.105 | -0.075 | dumb |
| VN9G | -0.097 (-2.1) | -0.079 | -0.080 | dumb |

Every labelled sign holds on both later splits. The same method on R4 recovers the given R4 types, with weaker signals; R5's
impact is ~2x R4's (~0.15 vs 0.08 of an interval sd), i.e. ~0.7 price units on a typical formula product after 30 ticks.

## Tools (ports of the R4 ones; 30 -> 50 bases, 200 -> 300 products, 50 -> 100 RFQs, inferred types)

| Path | What |
| --- | --- |
| `analysis/rules.py` | parse + resolve any round's rules to its LAST_PRICE legs |
| `analysis/study.py` | the data study above |
| `analysis/build_r5.py BOT` | writes the MODEL block of a bot (rules, train-only sigma/phi/gap var, types) |
| `sim/r5sim.py`, `sim/synth_params.json` | simulator; `python round5/hem/sim/fit_prices.py` refits (train rows only), `synth_gen.py validate` checks it |
| `sim/points.py`, `arena/arena.py` | points evaluation / arena (as R4); now prints the reason whenever our bot is stopped |
| `sim/sweep.py` | paired solo parameter sweep (PnL split, flow by customer type, stops, max callback ms) |
| `sim/timing.py` | stop reasons and callback times |

Data policy: as R4 (`round4/DATA_POLICY.md`, `sim/splits.py`): fits on rows 0-1800 only.

Customer impact situations (`--customers`): `clean` 0, `weak` 0.08 (R4 level), `default` 0.15 (R5 fit), `strong` 0.40.

## Bot: `strategies/hem_v1.py`

`bhavay_r4_v3` (Harsh's transaction-cost aware basis book + funded, rank-aware RFQ pricing + online gap persistence), generalised
to read the product count and bases from MODEL, rebuilt with the R5 MODEL and the inferred types, plus a 0.3 s time budget on the
book optimiser (it runs ~50 ms per hedge call here; the budget only protects against a slow or loaded machine).

Results: see `experiments_log.md`.
