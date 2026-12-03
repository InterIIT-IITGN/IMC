done out/bt9_ka/s980000
done out/bt9_ka/s980001
done out/bt9_ka/s980002
done out/bt9_ka/s980003
done out/bt9_ka/s980004
done out/bt9_ka/s980005
# Backtest decomposition: out/bt9_ka (6 sessions; per session)

## Customers by type (edge = slip+prem vs fair, alpha = fill -> settlement, bps of notional)

| bot | type | fills | notional | edge bps | m1 bps | mH bps | alpha bps | net |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| raj_v3 | smart | 569 | 4.76M | -26.65 | -0.74 | -8.50 | -28.48 | -26,245 |
| raj_v3 | normal | 933 | 8.05M | -27.83 | -0.70 | -14.60 | -14.01 | -33,691 |
| raj_v3 | dumb | 335 | 3.19M | -31.32 | 0.03 | -7.36 | -18.95 | -16,036 |

## Exchange by seconds after the interval open (bps of notional; net = slip + prem + alpha - fee)

| bot | bucket | units | notional | slip | prem | m1 | alpha | net bps | net |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| raj_v3 | 0-0.1 | 1,795 | 1.2M | -7.22 | 1.09 | -7.02 | -222.58 | -230.70 | -27,062 |
| raj_v3 | 0.1-0.25 | 54,538 | 26.7M | -6.43 | -3.44 | -3.02 | 6.98 | -4.88 | -13,043 |
| raj_v3 | 0.25-0.5 | 186,750 | 67.5M | -3.64 | -17.38 | -2.17 | 49.46 | 26.44 | 178,417 |
| raj_v3 | 0.5-1 | 134,775 | 45.2M | -2.47 | -26.92 | 0.27 | 46.97 | 15.58 | 70,367 |
| raj_v3 | 1-2 | 2,503 | 1.0M | -1.45 | -38.88 | -5.99 | 139.00 | 96.66 | 9,406 |
| raj_v3 | 2-3.5 | 1,054 | 0.4M | -2.83 | -15.12 | -12.02 | 108.75 | 88.80 | 3,440 |
| raj_v3 | 3.5+ | 915 | 0.4M | -5.41 | -7.46 | -5.44 | 9.74 | -5.13 | -212 |
| raj_v3 | all | 382,329 | 142.3M | -3.81 | -17.75 | -1.66 | 39.11 | 15.55 | 221,312 |
