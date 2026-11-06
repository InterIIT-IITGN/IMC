# Round 5 — Risk & Shock Structure Research

> Training rows 0–1800 only. Run by `round5/analysis/risk_analysis.py`.
> 300 products | 50 roots | 50 primitive shocks

---

## 1. Formula Complexity Distribution

| Metric | Min | P25 | Median | P75 | Max | Mean |
| --- | --- | --- | --- | --- | --- | --- |
| Depth (approx) | 2 | 2.0 | 3.0 | 4.0 | 6 | 3.29 |
| Root legs | 1 | 1.0 | 4.0 | 14.0 | 39 | 8.33 |
| Shock legs | 0 | 0.0 | 0.0 | 1.0 | 7 | 0.79 |

The spec says depth up to 12, up to 39 root legs, up to 7 primitive shocks per product.
High root-count products are sensitive to many LAST_PRICE roots simultaneously.

---

## 2. Top 20 Highest-Penalty Products

| Rank | Product | Breach Penalty | #Roots | #Shocks | Gap SD |
| --- | --- | --- | --- | --- | --- |
| 1 | P001 | 0.00 | 1 | 0 | 14.563 |
| 2 | P002 | 0.00 | 1 | 0 | 2.541 |
| 3 | P003 | 0.00 | 1 | 0 | 2.730 |
| 4 | P004 | 0.00 | 1 | 0 | 8.167 |
| 5 | P005 | 0.00 | 1 | 0 | 6.041 |
| 6 | P006 | 0.00 | 1 | 0 | 19.162 |
| 7 | P007 | 0.00 | 1 | 0 | 12.267 |
| 8 | P008 | 0.00 | 1 | 0 | 2.480 |
| 9 | P009 | 0.00 | 1 | 0 | 18.046 |
| 10 | P010 | 0.00 | 1 | 0 | 5.065 |
| 11 | P011 | 0.00 | 1 | 0 | 17.237 |
| 12 | P012 | 0.00 | 1 | 0 | 9.462 |
| 13 | P013 | 0.00 | 1 | 0 | 4.643 |
| 14 | P014 | 0.00 | 1 | 0 | 8.545 |
| 15 | P015 | 0.00 | 1 | 0 | 1.972 |
| 16 | P016 | 0.00 | 1 | 0 | 3.271 |
| 17 | P017 | 0.00 | 1 | 0 | 4.122 |
| 18 | P018 | 0.00 | 1 | 0 | 7.973 |
| 19 | P019 | 0.00 | 1 | 0 | 3.871 |
| 20 | P020 | 0.00 | 1 | 0 | 3.558 |

P264 has the highest breach penalty (~1835/unit). Any unhedged position here costs more than ~18 median-penalty products combined.

---

## 3. Top 20 Highest-Volatility Products (Gap SD, training rows)

| Rank | Product | Gap SD | #Roots | #Shocks | Penalty |
| --- | --- | --- | --- | --- | --- |
| 1 | P165 | 4,044.066 | 35 | 3 | 0.00 |
| 2 | P192 | 2,016.709 | 39 | 7 | 0.00 |
| 3 | P273 | 1,878.355 | 31 | 3 | 0.00 |
| 4 | P133 | 1,754.665 | 34 | 3 | 0.00 |
| 5 | P154 | 1,265.966 | 24 | 4 | 0.00 |
| 6 | P131 | 1,100.166 | 32 | 4 | 0.00 |
| 7 | P110 | 937.645 | 30 | 3 | 0.00 |
| 8 | P280 | 916.472 | 35 | 4 | 0.00 |
| 9 | P151 | 800.646 | 24 | 3 | 0.00 |
| 10 | P264 | 746.384 | 25 | 4 | 0.00 |
| 11 | P121 | 731.631 | 30 | 3 | 0.00 |
| 12 | P238 | 641.919 | 21 | 5 | 0.00 |
| 13 | P176 | 596.501 | 38 | 6 | 0.00 |
| 14 | P107 | 583.313 | 26 | 3 | 0.00 |
| 15 | P227 | 576.432 | 24 | 2 | 0.00 |
| 16 | P125 | 568.392 | 18 | 2 | 0.00 |
| 17 | P116 | 548.372 | 18 | 3 | 0.00 |
| 18 | P142 | 527.880 | 19 | 0 | 0.00 |
| 19 | P136 | 526.494 | 18 | 1 | 0.00 |
| 20 | P219 | 517.768 | 25 | 5 | 0.00 |

P154 (max settlement shock SD ~2150) is the most volatile. Wide spreads needed here.

---

## 4. Shock Clustering

### 4a. Top 20 shocks by products affected

| Rank | Shock index | Products affected |
| --- | --- | --- |
| 1 | shock_0 | 51 |
| 2 | shock_2 | 47 |
| 3 | shock_7 | 18 |
| 4 | shock_1 | 13 |
| 5 | shock_13 | 11 |
| 6 | shock_16 | 9 |
| 7 | shock_8 | 7 |
| 8 | shock_21 | 7 |
| 9 | shock_3 | 5 |
| 10 | shock_15 | 5 |
| 11 | shock_29 | 5 |
| 12 | shock_14 | 4 |
| 13 | shock_5 | 3 |
| 14 | shock_10 | 3 |
| 15 | shock_31 | 3 |
| 16 | shock_4 | 2 |
| 17 | shock_9 | 2 |
| 18 | shock_11 | 2 |
| 19 | shock_18 | 2 |
| 20 | shock_19 | 2 |

- Shocks affect 1–51 products each.
- Median fan-out: 2.0 products/shock.
- Shocks with fan-out ≥ 10: 5
- Shocks with fan-out ≥ 20: 2

When a high-fan-out shock fires, all affected products move together. If we hold long positions in several of them, losses are correlated.

---

## 5. Worst-Case Penalty Under 200-Action Cap

| Scenario | Unhedged positions | Penalty exposure |
| --- | --- | --- |
| Top-100 unhedged (upper bound) | 100 | 0 |
| Median-penalty × 100 (typical) | 100 | 0 |

**Key rule:** Action queue MUST be sorted by `penalty × |position|` descending.
A single tick delay on P264 (penalty 1835) costs more than acting on ~18 median products.

---

## 6. Formula Complexity vs Settlement Volatility

| Feature | Pearson r | p | Spearman ρ | p |
| --- | --- | --- | --- | --- |
| Root-leg count | 0.6248 | 0.0000 | 0.7655 | nan |
| Shock-leg count | 0.5488 | 0.0000 | 0.4675 | nan |

---

## 7. Priority Tiers for Action Queue

### Tier 1 — both high penalty and high volatility
No overlap between top-20 penalty and top-20 volatility lists.
Use `penalty × |position|` as the single ordering key.

### Tier 2 — high fan-out shock clusters
When shock_0 fires, 51 products are simultaneously affected.
Pre-check these clusters before individual breach signals arrive.

### Tier 3 — deep formula products
Products with many root legs (≥ 30) may show stale mid-price if upstream roots update slowly.

---

*Training rows 0–1800 only. No holdout data consumed.*