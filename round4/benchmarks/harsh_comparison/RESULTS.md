# Raj V4, latest Harsh and latest Kalp: shared arenas

Fetched 2 November 2026. Exact source commits and SHA256 hashes are in manifest.json. Each bot uses constructor defaults; no tuning occurred. Kalp latest is his final submission at2c78e65, rather than the old Kalp v2 reference. Harsh is harsh_r4_v1 at3075d13.

Main arena: 100 sessions per population, 100 intervals and50RFQs per interval, 23seats (3actual team bots +20synthetic rivals). Side-income scale200 for synthetic rivals. Seat order rotates. Populations reuse seeds910000..910099:100distinct base paths, not300independent paths. Existing training-prefix simulator fits were used; no holdout observations or statistics were accessed.

Independent checks use Raj’s different generator, all3team bots together and5sessions per scenario, without generated rivals. These small stress cells are diagnostics, not complete competition rounds. Scores depend on field size.

Observed linear scoring follows official_points.py: all teams receive PnL points, positive-PnL teams receive notional/orders points including zero-customer teams. Squared scoring retains the positive-PnL gate. The old eligible-only linear approximation is retained in JSON for historical comparison.

| Arena | Bot | Mean PnL | Notional/session | Orders/session | Squared | Observed linear | Losses |
|---|---|---:|---:|---:|---:|---:|---:|
| competitive | raj_v4 | 69658.79 | 10331473 | 880.6 | 1748.58 | 1857.49 | 0/100 |
| competitive | harsh_v1 | 133711.64 | 13609470 | 2935.9 | 2000.00 | 2000.00 | 0/100 |
| competitive | kalp_latest | 69723.20 | 10185537 | 863.0 | 1748.58 | 1845.41 | 0/100 |
| volwar | raj_v4 | 69625.97 | 10462326 | 870.7 | 1748.58 | 1857.49 | 0/100 |
| volwar | harsh_v1 | 133743.07 | 13511579 | 2933.6 | 2000.00 | 2000.00 | 0/100 |
| volwar | kalp_latest | 69826.73 | 10089817 | 848.2 | 1748.58 | 1845.41 | 0/100 |
| hogwar | raj_v4 | 69938.81 | 9894567 | 761.4 | 1707.94 | 1838.04 | 0/100 |
| hogwar | harsh_v1 | 133280.72 | 13176822 | 2953.1 | 2000.00 | 2000.00 | 0/100 |
| hogwar | kalp_latest | 69944.68 | 9914353 | 760.2 | 1789.22 | 1881.52 | 0/100 |
| independent_fit | raj_v4 | 58030.95 | 10585231 | 1139.0 | 555.56 | 1000.00 | 0/5 |
| independent_fit | harsh_v1 | 112120.27 | 12979568 | 2393.6 | 2000.00 | 2000.00 | 0/5 |
| independent_fit | kalp_latest | 58760.83 | 10166217 | 1084.8 | 555.56 | 1000.00 | 0/5 |
| independent_basis_walk | raj_v4 | -51107.90 | 12843161 | 1410.6 | 0.00 | 333.33 | 5/5 |
| independent_basis_walk | harsh_v1 | 10511.04 | 2798642 | 823.8 | 2000.00 | 2000.00 | 2/5 |
| independent_basis_walk | kalp_latest | -25365.48 | 9063696 | 1042.0 | 0.00 | 666.67 | 5/5 |
| independent_volatile | raj_v4 | 133662.01 | 9686530 | 829.6 | 722.22 | 1166.67 | 0/5 |
| independent_volatile | harsh_v1 | 278604.90 | 13272911 | 2852.0 | 2000.00 | 2000.00 | 0/5 |
| independent_volatile | kalp_latest | 133262.20 | 9804937 | 828.6 | 388.89 | 833.33 | 0/5 |

Callback times, penalties, rejections, PnL dispersion and paired bootstrap intervals are retained in results.json. Bootstrap uncertainty is conditional on these models and opponents; reused populations are not independent evidence. Full session outputs and logs are committed under raw_results/; raw_manifest.json records hashes. Local originals are under out/round4_research/harsh_*. No score establishes live competition rank.

## Completed comparison

Harsh ranked first on PnL, notional and orders in all three main populations and scored2000 under both rules. Across population means, Harsh earned133578.48 PnL,13.43million notional and2940.8orders/session; Raj69741.19,10.23million,837.6orders; Kalp69831.53,10.06million,823.8orders. Raj-versus-Kalp paired PnL confidence intervals include zero in each population; these runs do not establish a meaningful PnL advantage for either.

All three actual bots had positive PnL in every main-arena session. Across315shared sessions (300main plus15independent), no bot stops, rejected actions or penalties were recorded. Maximum actual-team callback352.37ms, below1000ms. Exact source/model/harness hashes matched after evaluation.

Harsh also led every independent diagnostic on average PnL. Non-reverting basis: Harsh+10511.04 with2/5losses; Raj-51107.90 and Kalp-25365.48, both5/5losses. This is evidence of better simulated resilience, not a guarantee of profitability. No retuning or submission changes were performed during evaluation. Benchmark artifacts and handover are committed separately at Raj’s request.
