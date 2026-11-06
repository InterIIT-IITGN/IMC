# R5 training-data study, 5 November 2026 IST

Only price rows0..1800 and RFQ intervals1..180 were consumed. No holdout data, development statistics or future labels enter this study. It is descriptive research; no new strategy parameter or customer label was selected.

- Dimensions: 300products, 50roots, 50primitive shocks, 18000RFQs from 12customers.
- Root log-return correlation: mean 0.0000, SD 0.0239, largest absolute pair 0.0851. Individual extremes among many pairs do not establish predictive lead/lag.
- Root tick volatility range: 0.00189 to 0.00484. Existing training report has variance ratios near1; no momentum book is enabled.
- Median total-gap phi 0.9314, half-life 9.75ticks. Median exchange-gap SD 0.6166price units.
- Formula graph maximum depth 12; up to 39root legs and 7shared shocks per product.
- Largest settlement random SD: {'product': 'P154', 'value': 2149.866610445479}. Highest breach penalty/unit: {'product': 'P264', 'value': 1835.08}.

## Customer signed30-tick markouts

Positive means the fair price moved in the customer’s direction. Formula-fair markouts exclude transient exchange-gap changes. Four chronological block means help expose unstable directions but do not establish customer types. Units are initial per-tick formula SD.

| Customer | RFQs | Fair mean | Exchange mean | Four fair block means |
|---|---:|---:|---:|---|
| BL2Y | 1491 | 0.205 | 0.240 | -0.242, 0.423, 0.387, 0.254 |
| EK6B | 1496 | -0.187 | -0.197 | 0.283, -0.351, 0.032, -0.767 |
| JH4X | 1425 | -0.001 | -0.025 | 0.114, 0.199, 0.242, -0.596 |
| LR8E | 1490 | 0.040 | 0.056 | -0.301, 0.380, 0.225, -0.128 |
| MW1V | 1485 | -0.372 | -0.377 | -0.654, -0.527, -0.437, 0.149 |
| PG1H | 1542 | 0.390 | 0.379 | 0.609, 0.197, 0.809, -0.026 |
| QS3Z | 1517 | -0.057 | -0.060 | -0.188, -0.244, 0.390, -0.170 |
| TC8R | 1513 | 0.219 | 0.270 | 0.525, 0.210, 0.177, -0.069 |
| UD5M | 1483 | 0.246 | 0.269 | 0.408, -0.246, 0.681, 0.115 |
| VN9G | 1514 | -0.112 | -0.132 | 0.046, 0.006, -0.516, -0.009 |
| XF7A | 1496 | -0.360 | -0.361 | -0.308, -0.354, -0.518, -0.278 |
| YK3S | 1548 | -0.181 | -0.189 | -0.441, -0.155, 0.053, -0.211 |

## Implications / remaining uncertainty

Use live spec limits and prioritise the costliest repairs under the200action cap. Model shared shock risk explicitly; a large formula gap is not guaranteed profit. Formula pricing and a cautious gap book are a starting hypothesis. Customer classification needs more robust blocked analysis and costs/markout checks before trading on it. No R4customer identities transfer automatically. No hidden customer limit prices are in the history. Stress smaller/non-reverting gaps and concentrated100-RFQ flow before claiming robustness.
