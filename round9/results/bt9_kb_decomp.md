done out/bt9_kb/s980000
done out/bt9_kb/s980001
done out/bt9_kb/s980002
done out/bt9_kb/s980003
done out/bt9_kb/s980004
done out/bt9_kb/s980005
# Backtest decomposition: out/bt9_kb (6 sessions; per session)

## Customers by type (edge = slip+prem vs fair, alpha = fill -> settlement, bps of notional)

| bot | type | fills | notional | edge bps | m1 bps | mH bps | alpha bps | net |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| raj_v6 | smart | 902 | 4.39M | -26.09 | 0.66 | -16.28 | -14.10 | -17,633 |
| raj_v6 | normal | 1,429 | 7.31M | -28.32 | -0.34 | -17.01 | -9.80 | -27,870 |
| raj_v6 | dumb | 524 | 2.86M | -31.38 | -0.04 | -6.31 | -30.80 | -17,796 |

## Exchange by seconds after the interval open (bps of notional; net = slip + prem + alpha - fee)

| bot | bucket | units | notional | slip | prem | m1 | alpha | net bps | net |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| raj_v6 | 0-0.1 | 2,036 | 1.5M | -8.50 | 4.00 | -7.73 | -138.89 | -145.39 | -21,309 |
| raj_v6 | 0.1-0.25 | 65,854 | 31.5M | -6.16 | -5.17 | -3.48 | 18.26 | 4.93 | 15,532 |
| raj_v6 | 0.25-0.5 | 188,848 | 67.7M | -3.77 | -16.20 | -1.74 | 51.84 | 29.87 | 202,326 |
| raj_v6 | 0.5-1 | 128,856 | 43.6M | -2.55 | -26.56 | 0.45 | 32.03 | 0.93 | 4,041 |
| raj_v6 | 1-2 | 2,110 | 0.8M | -1.62 | -34.64 | -7.33 | 58.52 | 20.25 | 1,524 |
| raj_v6 | 2-3.5 | 788 | 0.3M | -2.04 | -18.04 | -11.83 | 30.18 | 8.09 | 239 |
| raj_v6 | 3.5+ | 821 | 0.3M | -2.06 | -31.03 | -7.26 | 94.21 | 59.12 | 1,730 |
| raj_v6 | all | 389,312 | 145.7M | -3.95 | -16.84 | -1.58 | 36.80 | 14.01 | 204,083 |
