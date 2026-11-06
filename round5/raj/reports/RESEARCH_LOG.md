# R5 Research Log — 5 November 2026

All entries are training-data-only observations.
No holdout values, statistics or results enter this log.
Branch: raj_r4, HEAD 36984db.

---

## Session 1 — 2026-11-05

### Data overview

| Dimension | Value |
|---|---|
| Products | 300 (50 LAST_PRICE roots + 250 derived) |
| Primitive shocks | 50 |
| Price rows (train) | 1801 (rows 0..1800) |
| RFQs (train) | 18000 (intervals 1..180) |
| Customers | 12 (unlabelled) |

---

### Research 1: Customer Flow (CUSTOMER_RESEARCH.md)

**Method:** 10-tick formula-fair signed markouts, normalised by per-product px_SD. Z-score over 18000 RFQs. Four chronological blocks (intervals 1–45, 46–90, 91–135, 136–180).

| Customer | Mean (10-tick) | Z | Block consistent? | Interpretation |
|---|---|---|---|---|
| TC8R | +0.0226 | **3.88** | ✅ | Buys into rising price |
| VN9G | -0.0192 | **-3.48** | ✅ | Sells into falling price |
| BL2Y | +0.0131 | **2.30** | ✅ | Buys into rising price |
| PG1H | +0.0124 | 2.20 | ❌ | Positive but last block flips |
| MW1V | -0.0121 | -2.05 | ❌ | Negative but last block flips |
| EK6B | -0.0108 | -1.82 | ❌ | Flips in block 1 |
| UD5M | +0.0099 | 1.72 | ❌ | Unstable |
| YK3S | -0.0057 | -0.99 | ❌ | Noise |
| XF7A | -0.0021 | -0.35 | ❌ | Noise |
| JH4X | +0.0021 | 0.35 | ❌ | Noise |
| LR8E | -0.0014 | -0.23 | ❌ | Noise |
| QS3Z | -0.0009 | -0.15 | ❌ | Noise |

**Note on discrepancy with DATA_STUDY:** DATA_STUDY used 30-tick markouts normalised differently — larger means but less stable. Our 10-tick blocked analysis is stricter. The training.json used 10-tick exchange-price markouts; we use formula-fair to exclude transient gap noise.

**Actionable conclusions:**
- Only TC8R (Z=3.88, ✅) and VN9G (Z=-3.48, ✅) pass both filters
- BL2Y (Z=2.30, ✅) borderline — small alpha only
- Do NOT add flow signals yet. Run a controlled regression controlling for shared product exposure first
- If we add flow: max alpha = 0.3 × |mean_markout|, only for TC8R/VN9G

---

### Research 2: Risk & Shock Structure (RISK_RESEARCH.md)

**Formula complexity (300 products):**

| Metric | Median | Max |
|---|---|---|
| Graph depth (approx) | 3 | 6 |
| Root legs | 4 | 39 |
| Shock legs | 0 | 7 |

**Top-5 highest breach penalty (from data_study.json):**

| Rank | Product | Penalty/unit | Gap SD |
|---|---|---|---|
| 1 | P264 | 1835.08 | 100.5 |
| 2 | P165 | 1242.16 | 113.6 |
| 3 | P192 | 618.28 | 53.1 |
| 4 | P273 | 578.30 | 50.9 |
| 5 | P154 | 556.58 | 61.6 |

**Top-5 highest settlement random SD:**

| Product | Settlement shock SD |
|---|---|
| P154 | 2149.87 |
| P264 | 2149.87 |
| P151 | 952.24 |
| P136 | 634.80 |
| P235 | 451.49 |

**Shock clustering:**
- shock_0 affects **51 products** — largest single shock fan-out
- shock_2 affects **47 products**
- Median fan-out: 2 products/shock
- Shocks with fan-out ≥ 10: **5**
- Shocks with fan-out ≥ 20: **2**
- If shock_0 fires, up to 51 positions need simultaneous repair → 200-cap is under pressure

**Complexity vs volatility correlation:**
- Root-leg count ↔ SD: Pearson r=**0.625** (p≈0), Spearman ρ=**0.766**
- Shock-leg count ↔ SD: Pearson r=**0.549** (p≈0)
- Strong positive: more complex products ARE more volatile. Use leg count as a volatility proxy when fitting.

**200-action cap worst case:**
- 300 positions, all 300 breach simultaneously
- 100 products can't be touched in one callback
- Sorted by penalty×|position|: P264 (1835) should always be first
- A 1-tick delay on P264 with position=1 costs 1835 — equal to ignoring ~18 median products

---

### Research 3: Gap Reversion & Pricing (PRICING_RESEARCH.md)

**Key result: gaps are NOT fast-reverting for most products.**

| Class | Count | φ range | Mean half-life |
|---|---|---|---|
| Strong (φ<0.80) | 0 | — | — |
| Medium (0.80–0.95) | 62 | 0.916–0.949 | 10.2 ticks |
| Slow (φ≥0.95) | 188 | 0.997–1.000 | 280 ticks |

**φ median = 1.000** — most derived products have a near-random-walk gap relative to formula fair. This means the exchange price IS the formula fair + a unit-root component. Gap fading is not a reliable alpha.

**Best 62 medium-reverting products:** φ ≈ 0.92–0.95, half-life 8–12 ticks. Small but real EV from fade at short horizons (EV_h1 ≈ 0.008–0.016 per gap_SD).

**The 50 roots (P001..P050) have gap SD of 2–19 price units** — they ARE the exchange price, so their gap = 0 by definition (roots are LAST_PRICE). The "gap SD" shown for them is just price SD.

**Riskiest products (high φ × gap_SD):** P165 (SD 113), P264 (SD 100), P154 (SD 62), P192 (SD 53), P273 (SD 51). These require enormous spreads to cover adverse selection.

**Spread formula (recommended):**
```
half_spread = tick_vol × sqrt(hold_ticks)    # root random walk exposure
            + phi × gap_sd × 0.10            # adverse selection (10% informed)
            + target_edge                    # profit margin
```

---

### Base strategy v2 built (raj_r5_v2.py)

**File:** `round5/strategies/raj_r5_v2.py`

**Architecture changes over v1:**
1. AR1 gap tracking per product (tick-to-tick gap state)
2. Gap-fade logic: fades toward formula fair proportional to gap magnitude
3. Volatility-scaled spread floor (tick_vol × spread_ticks)
4. Gap-magnitude spread widening (wider when gap is large)
5. Penalty-prioritised hedge (P264/P165/P192/P273/P154 first under 200-cap)
6. Subsidy from checkpoint.json

**Known issue in v2:** Loads from checkpoint.json which doesn't include gap_phi/gap_sd/penalty per product. These need to be baked in from data_study.json or gap_study.json. TODO: update build.py to export these arrays, or hard-code the top-risk products.

**Untuned parameters:**
- risk = 1e-5
- spread_ticks = 2
- gap_fade_max = 1.5
- subsidy_scale = 1.0

---

### Open questions (next session)

1. **Why do 188/250 products have φ≈1.0?** Either the formula-fair computation is nearly perfect (gap ≈ 0 always) or the gap is a unit-root process. Check: is exchange price ≈ formula fair for derived products?
2. **Penalty column not in RFQs.** Breach penalty comes from the live SDK at runtime (not the training CSVs). v2 strategy needs to read it from `market['products'][pid]['breach_penalty_per_unit']` at runtime.
3. **Customer flow control study.** TC8R/VN9G show real signal but the observations are heavily correlated (same products, shared shocks). Need product-level regression before enabling flow alpha.
4. **v2 validation.** Run v2 on dev split; compare PnL vs v1 on same seeds.
5. **Stress test.** Concentrated shock (shock_0 fires 51 products simultaneously); check repair count vs 200-cap.

---

### Scripts available

| Script | Command | Output |
|---|---|---|
| `round5/analysis/build.py` | `.venv-r4/bin/python -m round5.analysis.build` | `model.json`, `raj_r5_v1.py` |
| `round5/analysis/inspect.py` | `.venv-r4/bin/python -m round5.analysis.inspect` | `DATA_STUDY.md`, `data_study.json` |
| `round5/analysis/risk_analysis.py` | `.venv-r4/bin/python -m round5.analysis.risk_analysis` | `RISK_RESEARCH.md`, `risk_study.json` |
| `round5/analysis/gap_research.py` | `.venv-r4/bin/python -m round5.analysis.gap_research` | `PRICING_RESEARCH.md`, `gap_study.json` |
| `round5/analysis/customer_research.py` | `.venv-r4/bin/python -m round5.analysis.customer_research` | `CUSTOMER_RESEARCH.md`, `customer_study.json` |

### Files generated this session

- `round5/strategies/raj_r5_v2.py` — base strategy
- `round5/analysis/risk_analysis.py` — risk/shock script
- `round5/analysis/gap_research.py` — gap reversion script
- `round5/analysis/customer_research.py` — customer flow script
- `round5/reports/RISK_RESEARCH.md` + `risk_study.json`
- `round5/reports/PRICING_RESEARCH.md` + `gap_study.json`
- `round5/reports/CUSTOMER_RESEARCH.md` + `customer_study.json`
- `round5/reports/RESEARCH_LOG.md` (this file)
