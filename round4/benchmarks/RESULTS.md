# V4 versus Kalp: frozen comparison

All sessions use 100 intervals and 50 RFQs. These are synthetic research populations, not the actual competitors. Kalp simulator price/RFQ models were refitted on training only. Each population has 23 seats: Kalp, V4, V3 and 20 generated rivals. Rival side income scale is 200; it is simulated income, not trading profit. Seat order rotates.

Validation has 10 sessions per population (not a complete 100-session competition round); stress cells have 3. The same seeds are reused across populations: 10 distinct base paths in main validation, not 30 independent price histories. Both score modes are computed from the same outcomes. Confidence intervals are conditional on the simulated model and roster.

| Scenario/population | Bot | Mean PnL | Notional/session | Orders/session | Squared points | Linear points |
|---|---|---:|---:|---:|---:|---:|
| kalp_validation/competitive | kalp | 49330.67 | 15001171 | 1645.2 | 1829.87 | 1741.18 |
| kalp_validation/competitive | v4 | 69200.77 | 15566215 | 2505.3 | 2000.00 | 2000.00 |
| kalp_validation/competitive | v3 | 3816.16 | 2717958 | 463.9 | 1667.30 | 1482.35 |
| kalp_validation/volwar | kalp | 49711.64 | 14975984 | 1656.4 | 1829.87 | 1819.44 |
| kalp_validation/volwar | v4 | 68990.92 | 15546186 | 2467.3 | 2000.00 | 2000.00 |
| kalp_validation/volwar | v3 | 3720.01 | 2105586 | 417.0 | 1667.30 | 1638.89 |
| kalp_validation/hogwar | kalp | 50050.92 | 14449145 | 1262.5 | 1872.40 | 1894.44 |
| kalp_validation/hogwar | v4 | 69880.03 | 14328829 | 2272.8 | 1957.47 | 1944.44 |
| kalp_validation/hogwar | v3 | 3689.29 | 256948 | 183.7 | 1591.68 | 1566.67 |
| quarter_gap/competitive | kalp | 774.07 | 19840293 | 2017.3 | 1639.89 | 1746.53 |
| quarter_gap/competitive | v4 | 18140.24 | 14689108 | 2022.3 | 1957.47 | 1968.75 |
| quarter_gap/competitive | v3 | 775.90 | 2088877 | 367.0 | 1551.04 | 1677.08 |
| quarter_gap/volwar | kalp | 2270.55 | 18622592 | 1735.3 | 1872.40 | 1908.33 |
| quarter_gap/volwar | v4 | 18378.47 | 14151785 | 1863.0 | 1957.47 | 1958.33 |
| quarter_gap/volwar | v3 | 1955.17 | 2620396 | 256.0 | 1551.04 | 1641.67 |
| quarter_gap/hogwar | kalp | 1668.20 | 18350864 | 1459.0 | 1872.40 | 1904.55 |
| quarter_gap/hogwar | v4 | 18561.61 | 13320217 | 1609.7 | 1957.47 | 1954.55 |
| quarter_gap/hogwar | v3 | 1520.71 | 555750 | 244.0 | 1591.68 | 1627.27 |
| zero_gap/competitive | kalp | -988.98 | 12816956 | 1196.3 | 0.00 | 0.00 |
| zero_gap/competitive | v4 | 9787.43 | 15416465 | 1554.0 | 2000.00 | 2000.00 |
| zero_gap/competitive | v3 | 2.25 | 140164 | 38.7 | 580.34 | 509.62 |
| zero_gap/volwar | kalp | 341.69 | 16672108 | 1130.0 | 1756.14 | 1833.33 |
| zero_gap/volwar | v4 | 11404.60 | 11213189 | 1061.7 | 1914.93 | 1800.00 |
| zero_gap/volwar | v3 | 3.50 | 0 | 0.0 | 68.05 | 55.56 |
| zero_gap/hogwar | kalp | -878.44 | 12730691 | 822.7 | 0.00 | 0.00 |
| zero_gap/hogwar | v4 | 11258.31 | 10749544 | 1027.7 | 1957.47 | 1928.57 |
| zero_gap/hogwar | v3 | 3.50 | 0 | 0.0 | 30.25 | 50.00 |

## Independent Raj generator (three bots, three sessions per cell)

| Scenario | Bot | Mean PnL | Orders/session | Squared points | Linear points |
|---|---|---:|---:|---:|---:|
| fit | kalp | 37174.76 | 1252.7 | 888.89 | 1333.33 |
| fit | v4 | 54029.34 | 2901.3 | 2000.00 | 2000.00 |
| fit | v3 | 3234.44 | 679.7 | 222.22 | 666.67 |
| basis_walk | kalp | -19217.17 | 1709.3 | 0.00 | 0.00 |
| basis_walk | v4 | -35425.68 | 1119.3 | 0.00 | 0.00 |
| basis_walk | v3 | -549.75 | 991.3 | 0.00 | 0.00 |
| volatile | kalp | 94756.86 | 1174.0 | 1166.67 | 1500.00 |
| volatile | v4 | 117282.13 | 2564.0 | 1722.22 | 1833.33 |
| volatile | v3 | 8329.13 | 921.7 | 222.22 | 666.67 |

## Validation scope

V4 won both scoring modes in all three main validation populations and all quarter-gap cells. Zero-gap volwar is mixed: V4 won squared points but lost linear points to Kalp, and two zero-gap sessions were negative across the population runs. In the non-reverting-basis stress V4 lost every session and averaged -35425.68 versus Kalp -19217.17; the larger risk budget materially worsens that failure. Across 57 frozen V4 session runs there were no stops, rejected trades or penalties; maximum callback was72.58ms. All28 unit/contract tests passed. Organiser preflight passed with99 warnings about intentional money-losing quotes/trades; this is not a profitability certificate. See results.json for paired PnL confidence intervals, losses and execution health. Three-session stress estimates are especially uncertain. V4 deliberately spends more on flow and carries a larger book. A higher synthetic score does not establish real-round superiority. No holdout data used for this development cycle. Historical bot sources were subsequently removed at Raj’s request; V4 is now the submission copy. Retrieve removed sources from Git commit3a651b2 to reproduce historical manifests.
