# Round 3 run tables (2026-10-29)

Columns of `points.py` runs: POINTS = mean round points (max 1901 at N=40), sd, min = worst round, `pnl vol ord` = points from the PnL / volume / orders rankings (max 951 / 475 / 475), avgPnL = mean PnL per session, orders = customer orders filled per round, informed = PnL on informed customers' fills, rkP rkV rkO = ranks in PnL / volume / orders, elig% = share of rounds with positive average PnL, then the best eligible rival (PnL / notional / orders) and our notional. `points.py` has no `stop` column.

Columns of Harsh-evaluator runs (23 teams, 1 = full weight): total, pnl/vol/ord points, rkP rkV rkO, avgPnL (se), fills per session, notional per session, penalties, stopped (sessions where the bot was stopped), rejects.


## 1. 3089 vs sayeed, 8 populations, 2x40 sessions, seeds 21000+

```
  70/1280 sessions
  140/1280 sessions
  210/1280 sessions
  280/1280 sessions
  350/1280 sessions
  420/1280 sessions
  490/1280 sessions
  560/1280 sessions
  630/1280 sessions
  700/1280 sessions
  770/1280 sessions
  840/1280 sessions
  910/1280 sessions
  980/1280 sessions
  1050/1280 sessions
  1120/1280 sessions
  1190/1280 sessions
  1260/1280 sessions
[population naive]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1901  0  1901  951  475  475  348.5  10372  -57.3  1  1  1  100  7.3 / 0.09M / 114  (ours 3.90M)
sayeed_r3_mm  1901  0  1901  951  475  475  456.0  2487  4.8  1  1  1  100  9.3 / 0.17M / 284  (ours 1.15M)
[population competitive]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1901  0  1901  951  475  475  434.3  5895  -50.2  1  1  1  100  7.4 / 0.02M / 32  (ours 2.78M)
sayeed_r3_mm  1901  0  1901  951  475  475  431.6  6412  -50.2  1  1  1  100  7.1 / 0.04M / 48  (ours 2.99M)
[population aware]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1901  0  1901  951  475  475  437.4  6971  -87.2  1  1  1  100  7.3 / 0.03M / 45  (ours 3.45M)
sayeed_r3_mm  1901  0  1901  951  475  475  405.7  9647  -102.8  1  1  1  100  7.3 / 0.06M / 100  (ours 4.65M)
[population sleepy]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1901  0  1901  951  475  475  414.3  17182  -218.3  1  1  1  100  7.5 / 0.00M / 0  (ours 8.85M)
sayeed_r3_mm  1901  0  1901  951  475  475  378.4  18330  -252.3  1  1  1  100  7.5 / 0.04M / 50  (ours 9.42M)
[population hogwar]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1901  0  1901  951  475  475  403.6  6118  -21.0  1  1  1  100  10.3 / 0.05M / 68  (ours 1.77M)
sayeed_r3_mm  1901  0  1901  951  475  475  474.1  594  0.9  1  1  1  100  7.5 / 0.08M / 150  (ours 0.30M)
[population trend]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1901  0  1901  951  475  475  414.1  6448  8.1  1  1  1  100  274.5 / 0.90M / 2095  (ours 2.65M)
sayeed_r3_mm  1901  0  1901  951  475  475  455.4  3585  16.5  1  1  1  100  266.5 / 0.95M / 2278  (ours 1.42M)
[population volwar]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1901  0  1901  951  475  475  365.6  7144  -2.8  1  1  1  100  289.0 / 1.11M / 2552  (ours 4.55M)
sayeed_r3_mm  1889  12  1877  951  475  463  451.2  2462  20.2  1  1  2  100  275.1 / 1.10M / 2330  (ours 1.87M)
[population volwar_hard]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1877  0  1877  951  475  451  466.5  1722  36.8  1  1  2  100  350.4 / 0.92M / 2062  (ours 1.89M)
sayeed_r3_mm  1572  59  1513  951  311  311  494.6  148  17.4  1  8  8  100  350.4 / 1.14M / 2312  (ours 0.21M)
```

## 2. merged_r3 guard/size variants, 5 populations, 3x40, seeds 24000+

```
  120/2400 sessions
  240/2400 sessions
  360/2400 sessions
  480/2400 sessions
  600/2400 sessions
  720/2400 sessions
  840/2400 sessions
  960/2400 sessions
  1080/2400 sessions
  1200/2400 sessions
  1320/2400 sessions
  1440/2400 sessions
  1560/2400 sessions
  1680/2400 sessions
  1800/2400 sessions
  1920/2400 sessions
  2040/2400 sessions
  2160/2400 sessions
  2280/2400 sessions
  2400/2400 sessions
[population volwar]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
merged_r3  1901  0  1901  951  475  475  294.7  7268  9.9  1  1  1  100  261.5 / 0.83M / 1850  (ours 4.54M)
merged_r3 {"g0":0.5}  1901  0  1901  951  475  475  328.2  5351  29.5  1  1  1  100  261.0 / 0.85M / 1874  (ours 3.38M)
merged_r3 {"g0":0.7,"size_mult":{"10":0.5}}  1901  0  1901  951  475  475  341.4  5116  39.1  1  1  1  100  255.5 / 0.91M / 1924  (ours 2.96M)
merged_r3 {"g0":0.7}  1901  0  1901  951  475  475  325.9  5548  23.6  1  1  1  100  261.6 / 0.86M / 1869  (ours 3.54M)
[population volwar_hard]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
merged_r3  1877  0  1877  951  475  451  388.3  1774  13.5  1  1  2  100  325.1 / 0.87M / 2045  (ours 1.93M)
merged_r3 {"g0":0.5}  1869  11  1854  951  475  443  401.7  1358  28.0  1  1  2  100  325.1 / 0.94M / 2114  (ours 1.46M)
merged_r3 {"g0":0.7}  1869  11  1854  951  475  443  400.3  1387  24.9  1  1  2  100  325.1 / 0.93M / 2102  (ours 1.50M)
merged_r3 {"g0":0.7,"size_mult":{"10":0.5}}  1822  11  1806  951  443  428  419.6  650  22.4  1  2  3  100  325.1 / 1.03M / 2214  (ours 0.72M)
[population trend]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
merged_r3  1901  0  1901  951  475  475  339.7  6685  39.0  1  1  1  100  229.3 / 0.83M / 1854  (ours 2.75M)
merged_r3 {"g0":0.5}  1901  0  1901  951  475  475  351.3  5471  47.9  1  1  1  100  227.1 / 0.84M / 1898  (ours 2.34M)
merged_r3 {"g0":0.7,"size_mult":{"10":0.5}}  1901  0  1901  951  475  475  354.9  5729  35.9  1  1  1  100  226.3 / 0.83M / 1871  (ours 2.15M)
merged_r3 {"g0":0.7}  1901  0  1901  951  475  475  351.1  5620  40.9  1  1  1  100  228.5 / 0.97M / 2174  (ours 2.38M)
[population hogwar]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
merged_r3  1901  0  1901  951  475  475  336.2  6098  -17.7  1  1  1  100  7.9 / 0.05M / 71  (ours 1.75M)
merged_r3 {"g0":0.5}  1901  0  1901  951  475  475  361.2  4454  -8.9  1  1  1  100  8.2 / 0.05M / 87  (ours 1.29M)
merged_r3 {"g0":0.7,"size_mult":{"10":0.5}}  1901  0  1901  951  475  475  365.2  4456  -6.9  1  1  1  100  8.2 / 0.05M / 85  (ours 1.14M)
merged_r3 {"g0":0.7}  1901  0  1901  951  475  475  359.1  4618  -7.2  1  1  1  100  8.2 / 0.05M / 86  (ours 1.33M)
[population naive]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
merged_r3  1901  0  1901  951  475  475  280.9  10330  -40.2  1  1  1  100  9.3 / 0.06M / 126  (ours 3.86M)
merged_r3 {"g0":0.5}  1901  0  1901  951  475  475  321.4  7583  -18.9  1  1  1  100  9.1 / 0.09M / 184  (ours 2.86M)
merged_r3 {"g0":0.7,"size_mult":{"10":0.5}}  1901  0  1901  951  475  475  330.9  7363  -27.2  1  1  1  100  8.1 / 0.10M / 188  (ours 2.40M)
merged_r3 {"g0":0.7}  1901  0  1901  951  475  475  316.3  7881  -21.9  1  1  1  100  9.3 / 0.08M / 207  (ours 2.96M)
```

## 3. ace_r3 quoting-parameter sweep, 6 populations, 4x40, seeds 63000+

```
  390/7680 sessions
  780/7680 sessions
  1170/7680 sessions
  1560/7680 sessions
  1950/7680 sessions
  2340/7680 sessions
  2730/7680 sessions
  3120/7680 sessions
  3510/7680 sessions
  3900/7680 sessions
  4290/7680 sessions
  4680/7680 sessions
  5070/7680 sessions
  5460/7680 sessions
  5850/7680 sessions
  6240/7680 sessions
  6630/7680 sessions
  7020/7680 sessions
  7410/7680 sessions
[population volwar_hard]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
ace_r3  1889  12  1877  951  475  463  513.2  2111  38.4  1  1  2  100  369.2 / 0.85M / 2006  (ours 2.11M)
ace_r3 {"step":0.2}  1883  20  1853  951  469  463  511.8  2231  47.7  1  1  2  100  369.2 / 1.54M / 4228  (ours 2.18M)
ace_r3 {"edge_hi":-0.04}  1877  0  1877  951  475  451  533.3  1423  38.2  1  1  2  100  369.2 / 0.92M / 2110  (ours 1.48M)
ace_r3 {"edge_lo":0.03}  1877  17  1853  951  469  457  513.5  2053  29.6  1  1  2  100  369.2 / 1.58M / 4283  (ours 2.02M)
ace_r3 {"level0":0.2,"step":0.2,"edge_lo":0.03,"order_hi":-0.35}  1877  0  1877  951  475  451  525.2  1514  19.8  1  1  2  100  369.2 / 0.92M / 2118  (ours 1.61M)
ace_r3 {"level0":0.2,"step":0.2}  1877  17  1853  951  469  457  514.0  2011  27.4  1  1  2  100  369.2 / 1.60M / 4290  (ours 1.94M)
ace_r3 {"order_hi":-0.3}  1877  0  1877  951  475  451  530.0  1400  33.5  1  1  2  100  369.2 / 0.93M / 2138  (ours 1.58M)
ace_r3 {"level0":0.2}  1860  10  1854  951  475  434  532.3  1249  19.8  1  1  3  100  369.2 / 0.95M / 2134  (ours 1.30M)
[population volwar]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
ace_r3  1901  0  1901  951  475  475  480.1  5545  56.4  1  1  1  100  279.4 / 0.91M / 2036  (ours 3.41M)
ace_r3 {"edge_hi":-0.04}  1901  0  1901  951  475  475  482.8  5614  54.2  1  1  1  100  278.4 / 0.91M / 2028  (ours 3.30M)
ace_r3 {"edge_lo":0.03}  1901  0  1901  951  475  475  479.4  5598  56.2  1  1  1  100  277.7 / 0.93M / 2056  (ours 3.31M)
ace_r3 {"level0":0.2,"step":0.2,"edge_lo":0.03,"order_hi":-0.35}  1901  0  1901  951  475  475  479.0  5244  29.6  1  1  1  100  272.7 / 0.94M / 2049  (ours 3.05M)
ace_r3 {"level0":0.2,"step":0.2}  1901  0  1901  951  475  475  464.8  5911  22.9  1  1  1  100  283.4 / 0.91M / 1996  (ours 3.43M)
ace_r3 {"level0":0.2}  1901  0  1901  951  475  475  483.6  5149  24.0  1  1  1  100  283.7 / 0.92M / 2040  (ours 3.10M)
ace_r3 {"order_hi":-0.3}  1901  0  1901  951  475  475  480.6  5396  40.9  1  1  1  100  283.0 / 0.91M / 2066  (ours 3.51M)
ace_r3 {"step":0.2}  1901  0  1901  951  475  475  481.8  5123  48.3  1  1  1  100  279.3 / 0.92M / 2040  (ours 3.14M)
[population trend]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
ace_r3  1901  0  1901  951  475  475  501.7  5184  41.2  1  1  1  100  267.4 / 1.03M / 2252  (ours 2.16M)
ace_r3 {"edge_hi":-0.04}  1901  0  1901  951  475  475  500.3  5492  44.1  1  1  1  100  267.7 / 1.03M / 2223  (ours 2.18M)
ace_r3 {"edge_lo":0.03}  1901  0  1901  951  475  475  497.3  5485  43.9  1  1  1  100  268.2 / 1.04M / 2233  (ours 2.21M)
ace_r3 {"level0":0.2,"step":0.2,"edge_lo":0.03,"order_hi":-0.35}  1901  0  1901  951  475  475  492.4  5308  34.9  1  1  1  100  265.4 / 1.24M / 2537  (ours 2.36M)
ace_r3 {"level0":0.2,"step":0.2}  1901  0  1901  951  475  475  478.2  5824  38.5  1  1  1  100  266.0 / 1.16M / 2421  (ours 2.58M)
ace_r3 {"level0":0.2}  1901  0  1901  951  475  475  491.8  5496  38.8  1  1  1  100  265.5 / 1.22M / 2547  (ours 2.35M)
ace_r3 {"order_hi":-0.3}  1901  0  1901  951  475  475  504.4  5160  53.4  1  1  1  100  268.8 / 1.05M / 2293  (ours 2.22M)
ace_r3 {"step":0.2}  1901  0  1901  951  475  475  494.1  5126  37.1  1  1  1  100  268.6 / 1.20M / 2506  (ours 2.20M)
[population hogwar]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
ace_r3  1901  0  1901  951  475  475  458.7  6588  -7.7  1  1  1  100  7.9 / 0.03M / 42  (ours 1.98M)
ace_r3 {"edge_hi":-0.04}  1901  0  1901  951  475  475  479.3  5817  -5.5  1  1  1  100  8.0 / 0.04M / 50  (ours 1.59M)
ace_r3 {"edge_lo":0.03}  1901  0  1901  951  475  475  461.0  6419  -9.9  1  1  1  100  7.9 / 0.04M / 47  (ours 1.92M)
ace_r3 {"level0":0.2,"step":0.2,"edge_lo":0.03,"order_hi":-0.35}  1901  0  1901  951  475  475  491.4  4713  2.6  1  1  1  100  7.8 / 0.05M / 77  (ours 1.41M)
ace_r3 {"level0":0.2,"step":0.2}  1901  0  1901  951  475  475  463.6  5922  -8.9  1  1  1  100  7.8 / 0.05M / 70  (ours 1.86M)
ace_r3 {"level0":0.2}  1901  0  1901  951  475  475  497.9  4204  -3.5  1  1  1  100  7.8 / 0.05M / 81  (ours 1.22M)
ace_r3 {"order_hi":-0.3}  1901  0  1901  951  475  475  500.8  4487  8.8  1  1  1  100  7.8 / 0.05M / 73  (ours 1.31M)
ace_r3 {"step":0.2}  1901  0  1901  951  475  475  449.8  6903  -12.6  1  1  1  100  7.8 / 0.04M / 60  (ours 2.14M)
[population naive]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
ace_r3  1901  0  1901  951  475  475  434.2  8912  -31.3  1  1  1  100  9.2 / 0.07M / 178  (ours 3.34M)
ace_r3 {"edge_hi":-0.04}  1901  0  1901  951  475  475  443.7  8486  -20.3  1  1  1  100  8.4 / 0.11M / 244  (ours 3.00M)
ace_r3 {"edge_lo":0.03}  1901  0  1901  951  475  475  431.9  8861  -30.2  1  1  1  100  8.5 / 0.09M / 177  (ours 3.31M)
ace_r3 {"level0":0.2,"step":0.2,"edge_lo":0.03,"order_hi":-0.35}  1901  0  1901  951  475  475  456.2  7191  -19.7  1  1  1  100  11.2 / 0.09M / 200  (ours 2.82M)
ace_r3 {"level0":0.2,"step":0.2}  1901  0  1901  951  475  475  431.4  8180  -34.2  1  1  1  100  9.0 / 0.08M / 185  (ours 3.27M)
ace_r3 {"level0":0.2}  1901  0  1901  951  475  475  465.2  6708  -6.3  1  1  1  100  11.2 / 0.07M / 161  (ours 2.53M)
ace_r3 {"order_hi":-0.3}  1901  0  1901  951  475  475  462.0  7665  -9.5  1  1  1  100  9.2 / 0.09M / 189  (ours 2.89M)
ace_r3 {"step":0.2}  1901  0  1901  951  475  475  439.8  8190  -27.1  1  1  1  100  9.3 / 0.12M / 234  (ours 3.13M)
[population competitive]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
ace_r3  1901  0  1901  951  475  475  505.6  5538  -52.6  1  1  1  100  9.2 / 0.04M / 61  (ours 2.62M)
ace_r3 {"edge_hi":-0.04}  1901  0  1901  951  475  475  510.7  5442  -42.2  1  1  1  100  8.7 / 0.04M / 65  (ours 2.51M)
ace_r3 {"edge_lo":0.03}  1901  0  1901  951  475  475  509.9  5077  -42.8  1  1  1  100  8.8 / 0.10M / 146  (ours 2.28M)
ace_r3 {"level0":0.2,"step":0.2,"edge_lo":0.03,"order_hi":-0.35}  1901  0  1901  951  475  475  495.5  6152  -30.9  1  1  1  100  9.3 / 0.05M / 73  (ours 2.75M)
ace_r3 {"level0":0.2,"step":0.2}  1901  0  1901  951  475  475  500.9  5909  -42.2  1  1  1  100  9.8 / 0.04M / 69  (ours 2.78M)
ace_r3 {"level0":0.2}  1901  0  1901  951  475  475  517.3  5296  -29.9  1  1  1  100  9.4 / 0.05M / 64  (ours 2.48M)
ace_r3 {"order_hi":-0.3}  1901  0  1901  951  475  475  512.2  5304  -46.0  1  1  1  100  9.4 / 0.04M / 58  (ours 2.59M)
ace_r3 {"step":0.2}  1901  0  1901  951  475  475  506.7  5115  -44.9  1  1  1  100  9.0 / 0.04M / 54  (ours 2.46M)
```

## 4. 3089 / merged / sayeed, 8 populations, 3x40, seeds 31000+

```
  150/2880 sessions
  300/2880 sessions
  450/2880 sessions
  600/2880 sessions
  750/2880 sessions
  900/2880 sessions
  1050/2880 sessions
  1200/2880 sessions
  1350/2880 sessions
  1500/2880 sessions
  1650/2880 sessions
  1800/2880 sessions
  1950/2880 sessions
  2100/2880 sessions
  2250/2880 sessions
  2400/2880 sessions
  2550/2880 sessions
  2700/2880 sessions
  2850/2880 sessions
[population naive]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1901  0  1901  951  475  475  340.6  10428  -44.5  1  1  1  100  7.1 / 0.08M / 192  (ours 3.83M)
merged_r3  1901  0  1901  951  475  475  370.9  8260  -21.6  1  1  1  100  6.9 / 0.08M / 217  (ours 3.03M)
sayeed_r3_mm  1901  0  1901  951  475  475  451.1  2421  10.8  1  1  1  100  7.3 / 0.12M / 373  (ours 1.10M)
[population competitive]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1901  0  1901  951  475  475  439.3  5555  -50.6  1  1  1  100  7.0 / 0.06M / 85  (ours 2.61M)
merged_r3  1901  0  1901  951  475  475  442.6  5213  -46.5  1  1  1  100  6.6 / 0.04M / 54  (ours 2.42M)
sayeed_r3_mm  1901  0  1901  951  475  475  435.6  6378  -49.0  1  1  1  100  7.6 / 0.05M / 70  (ours 2.95M)
[population aware]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1901  0  1901  951  475  475  428.0  7017  -84.8  1  1  1  100  6.7 / 0.03M / 43  (ours 3.37M)
merged_r3  1901  0  1901  951  475  475  429.2  6554  -76.7  1  1  1  100  6.7 / 0.06M / 91  (ours 3.18M)
sayeed_r3_mm  1901  0  1901  951  475  475  406.0  9489  -102.5  1  1  1  100  7.4 / 0.05M / 73  (ours 4.46M)
[population sleepy]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1901  0  1901  951  475  475  408.5  17147  -188.2  1  1  1  100  7.1 / 0.02M / 27  (ours 8.64M)
merged_r3  1901  0  1901  951  475  475  419.8  16962  -175.8  1  1  1  100  7.1 / 0.00M / 2  (ours 8.54M)
sayeed_r3_mm  1901  0  1901  951  475  475  379.7  18396  -225.6  1  1  1  100  7.1 / 0.11M / 127  (ours 9.27M)
[population hogwar]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1901  0  1901  951  475  475  401.6  6157  -13.6  1  1  1  100  7.0 / 0.01M / 14  (ours 1.74M)
merged_r3  1901  0  1901  951  475  475  422.5  4914  -3.7  1  1  1  100  7.0 / 0.02M / 22  (ours 1.39M)
sayeed_r3_mm  1901  0  1901  951  475  475  477.6  557  4.3  1  1  1  100  7.2 / 0.03M / 62  (ours 0.29M)
[population trend]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1901  0  1901  951  475  475  406.2  6198  19.9  1  1  1  100  263.5 / 1.03M / 2346  (ours 2.50M)
merged_r3  1901  0  1901  951  475  475  417.1  5413  28.1  1  1  1  100  262.9 / 0.88M / 2115  (ours 2.25M)
sayeed_r3_mm  1893  11  1877  951  467  475  449.2  3561  32.6  1  1  1  100  261.0 / 1.16M / 2413  (ours 1.41M)
[population volwar]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1901  0  1901  951  475  475  347.2  7214  24.9  1  1  1  100  306.1 / 0.79M / 1782  (ours 4.46M)
merged_r3  1901  0  1901  951  475  475  374.7  5681  43.4  1  1  1  100  303.4 / 0.82M / 1812  (ours 3.57M)
sayeed_r3_mm  1893  11  1877  951  475  467  441.2  2414  55.1  1  1  1  100  290.6 / 1.03M / 2147  (ours 1.82M)
[population volwar_hard]
bot  POINTS  sd  min  pnl  vol  ord  avgPnL  orders informed  rkP  rkV  rkO elig%  best eligible rival: pnl / notional / orders
3089_round3  1877  0  1877  951  475  451  456.9  1758  36.2  1  1  2  100  379.3 / 0.89M / 2118  (ours 1.89M)
merged_r3  1877  0  1877  951  475  451  463.6  1427  35.8  1  1  2  100  379.3 / 0.94M / 2165  (ours 1.54M)
sayeed_r3_mm  1571  16  1551  951  320  300  497.8  151  15.4  1  8  9  100  379.3 / 1.12M / 2353  (ours 0.21M)
```

## 5. Harsh evaluator, 6 bots x 9 scenarios, 200 sessions, seeds 95000000+, field seed 73

```
bot                   scenario                TOTAL   pnl   vol   ord rkP rkV rkO  avgPnL    se  fills  notional   pen stop  rej
harsh                 arms/clean/0.0              0     0     0     0NoneNoneNone  -107.9  30.0   78.4     53855   0.0    0    0
3089_sub              arms/clean/0.0              0     0     0     0NoneNoneNone   -75.9  22.5   46.9     50530   0.0    0    0
sayeed                arms/clean/0.0              0     0     0     0NoneNoneNone   -31.9  21.3    0.3       443   0.0    0    0
merged                arms/clean/0.0              0     0     0     0NoneNoneNone   -52.7  20.5   23.9     24368   0.0    0    0
ace_tuned             arms/clean/0.0              0     0     0     0NoneNoneNone   -70.2  28.7   24.3     24679   0.0    0    0
ace_final             arms/clean/0.0              0     0     0     0NoneNoneNone   -59.7  30.2   26.0     25975   0.0    0    0
ace_final             arms/fit/0.5             1834   834   500   500   3   1   1   314.1  35.7   36.7     37639   0.0    0    0
harsh                 arms/fit/0.5             1682   682   500   500   5   1   1   282.9  35.4  117.4     78283   0.0    0    0
ace_tuned             arms/fit/0.5             1546   546   500   500   7   1   1   255.8  35.6   34.7     35766   0.0    0    0
3089_sub              arms/fit/0.5             1425   425   500   500   9   1   1   152.1  27.6   42.1     45715   0.0    0    0
merged                arms/fit/0.5             1383   425   500   457   9   1   2   156.9  25.6   31.9     32563   0.0    0    0
sayeed                arms/fit/0.5              616   425   114    77   9  13  15   190.3  26.5    0.2       322   0.0    0    0
ace_final             arms/fit/1.0             1546   546   500   500   7   1   1   636.1  45.1   41.8     42578   0.0    0    0
harsh                 arms/fit/1.0             1504   546   500   457   7   1   2   621.9  47.8  135.3     88649   0.0    0    0
ace_tuned             arms/fit/1.0             1425   425   500   500   9   1   1   602.6  45.7   41.7     42376   0.0    0    0
merged                arms/fit/1.0             1383   425   500   457   9   1   2   442.4  34.4   40.2     39960   0.0    0    0
3089_sub              arms/fit/1.0             1224   425   457   341   9   2   5   448.8  35.5   38.0     41082   0.0    0    0
sayeed                arms/fit/1.0              493   425    34    34   9  18  18   477.2  34.5    0.1       157   0.0    0    0
harsh                 arms/impact/1.0          1383   425   500   457   9   1   2   557.5  46.9  130.9     85130   0.0    0    0
merged                arms/impact/1.0          1340   425   457   457   9   2   2   407.4  33.0   41.6     41163   0.0    0    0
ace_tuned             arms/impact/1.0          1340   425   457   457   9   2   2   540.8  44.5   42.6     42711   0.0    0    0
ace_final             arms/impact/1.0          1340   425   457   457   9   2   2   565.3  45.0   41.1     41470   0.0    0    0
3089_sub              arms/impact/1.0          1300   425   457   417   9   2   3   412.3  34.4   39.5     42635   0.0    0    0
sayeed                arms/impact/1.0           518   425    46    46   9  17  17   442.7  33.0    0.2       363   0.0    0    0
harsh                 peers/clean/0.0             0     0     0     0NoneNoneNone   -86.0  31.4   65.6     25880   0.0    0    0
3089_sub              peers/clean/0.0             0     0     0     0NoneNoneNone   -31.5  21.2    0.0         0   0.0    0    0
sayeed                peers/clean/0.0             0     0     0     0NoneNoneNone   -31.5  21.2    0.0         0   0.0    0    0
merged                peers/clean/0.0             0     0     0     0NoneNoneNone   -31.5  21.2    0.0         0   0.0    0    0
ace_tuned             peers/clean/0.0             0     0     0     0NoneNoneNone   -48.4  29.6    1.9      1413   0.0    0    0
ace_final             peers/clean/0.0             0     0     0     0NoneNoneNone   -36.8  31.0    2.1      1523   0.0    0    0
harsh                 peers/fit/0.5            1874  1000   417   457   1   3   2   324.8  36.5   83.1     34185   0.0    0    0
ace_tuned             peers/fit/0.5            1682  1000   341   341   1   5   5   288.1  36.6    2.4      1847   0.0    0    0
ace_final             peers/fit/0.5            1682  1000   341   341   1   5   5   347.8  36.8    2.5      1858   0.0    0    0
3089_sub              peers/fit/0.5             834   834     0     0   3NoneNone   189.9  26.4    0.0         0   0.0    0    0
sayeed                peers/fit/0.5             834   834     0     0   3NoneNone   189.9  26.4    0.0         0   0.0    0    0
merged                peers/fit/0.5             834   834     0     0   3NoneNone   189.9  26.4    0.0         0   0.0    0    0
harsh                 peers/fit/1.0            1915  1000   457   457   1   2   2   666.8  48.2   97.5     39672   0.0    0    0
ace_tuned             peers/fit/1.0            1682  1000   341   341   1   5   5   637.9  46.2    3.0      2302   0.0    0    0
ace_final             peers/fit/1.0            1682  1000   341   341   1   5   5   673.1  45.5    2.8      2152   0.0    0    0
3089_sub              peers/fit/1.0             834   834     0     0   3NoneNone   476.8  34.5    0.0         0   0.0    0    0
sayeed                peers/fit/1.0             834   834     0     0   3NoneNone   476.8  34.5    0.0         0   0.0    0    0
merged                peers/fit/1.0             834   834     0     0   3NoneNone   476.8  34.5    0.0         0   0.0    0    0
harsh                 trend/impact/1.0         2000  1000   500   500   1   1   1   590.9  48.0  143.0     68941   0.0    0    0
3089_sub              trend/impact/1.0         2000  1000   500   500   1   1   1   385.5  33.3  133.4     56681   0.0    0    0
sayeed                trend/impact/1.0         2000  1000   500   500   1   1   1   401.5  32.5  104.5     43699   0.0    0    0
merged                trend/impact/1.0         2000  1000   500   500   1   1   1   383.0  32.8  124.3     53379   0.0    0    0
ace_tuned             trend/impact/1.0         2000  1000   500   500   1   1   1   518.3  45.3  127.6     57975   0.0    0    0
ace_final             trend/impact/1.0         2000  1000   500   500   1   1   1   537.3  45.7  128.6     58698   0.0    0    0
harsh                 volwar_hard/fit/1.0      1957  1000   500   457   1   1   2   655.8  49.3  108.9     76989   0.0    0    0
3089_sub              volwar_hard/fit/1.0      1917  1000   500   417   1   1   3   433.1  35.6   56.7     60730   0.0    0    0
merged                volwar_hard/fit/1.0      1917  1000   500   417   1   1   3   420.6  34.3   70.2     64659   0.0    0    0
ace_tuned             volwar_hard/fit/1.0      1917  1000   500   417   1   1   3   580.2  45.7   69.7     65690   0.0    0    0
ace_final             volwar_hard/fit/1.0      1917  1000   500   417   1   1   3   614.0  45.0   70.4     66272   0.0    0    0
sayeed                volwar_hard/fit/1.0      1455  1000   242   213   1   8   9   483.1  35.2    5.1      6909   0.0    0    0
```

## 6. Harsh evaluator, same, seeds 96000000+, field seed 91

```
bot                   scenario                TOTAL   pnl   vol   ord rkP rkV rkO  avgPnL    se  fills  notional   pen stop  rej
harsh                 arms/clean/0.0              0     0     0     0NoneNoneNone   -85.6  30.1   96.2     65811   0.0    0    0
3089_sub              arms/clean/0.0              0     0     0     0NoneNoneNone   -54.4  23.1   37.9     42153   0.0    0    0
sayeed                arms/clean/0.0              0     0     0     0NoneNoneNone   -18.8  22.3    0.2       232   0.0    0    0
merged                arms/clean/0.0              0     0     0     0NoneNoneNone   -43.8  21.4   24.6     24813   0.0    0    0
ace_tuned             arms/clean/0.0              0     0     0     0NoneNoneNone   -48.0  29.3   27.2     27607   0.0    0    0
ace_final             arms/clean/0.0              0     0     0     0NoneNoneNone   -33.0  30.7   29.0     29490   0.0    0    0
ace_final             arms/fit/0.5             1834   834   500   500   3   1   1   303.6  36.1   38.7     39128   0.0    0    0
harsh                 arms/fit/0.5             1546   546   500   500   7   1   1   269.7  35.5  129.0     85987   0.0    0    0
ace_tuned             arms/fit/0.5             1546   546   500   500   7   1   1   264.4  34.8   36.5     36794   0.0    0    0
3089_sub              arms/fit/0.5             1425   425   500   500   9   1   1   158.6  27.3   36.0     40006   0.0    0    0
merged                arms/fit/0.5             1342   425   500   417   9   1   3   164.3  25.7   31.1     30906   0.0    0    0
sayeed                arms/fit/0.5              745   425   160   160   9  11  11   192.7  26.6    0.1       105   0.0    0    0
ace_final             arms/fit/1.0             1484   484   500   500   8   1   1   616.3  46.7   46.3     46585   0.0    0    0
harsh                 arms/fit/1.0             1425   425   500   500   9   1   1   595.8  47.7  157.3    102415   0.0    0    0
ace_tuned             arms/fit/1.0             1425   425   500   500   9   1   1   577.0  46.2   45.3     45668   0.0    0    0
3089_sub              arms/fit/1.0             1342   425   500   417   9   1   3   434.1  34.9   32.3     35674   0.0    0    0
merged                arms/fit/1.0             1342   425   500   417   9   1   3   427.1  34.0   40.5     40096   0.0    0    0
sayeed                arms/fit/1.0              745   425   160   160   9  11  11   460.9  34.2    0.0        53   0.0    0    0
harsh                 arms/impact/1.0          1425   425   500   500   9   1   1   517.5  47.6  153.5     99526   0.0    0    0
ace_tuned             arms/impact/1.0          1425   425   500   500   9   1   1   535.0  48.1   43.4     43538   0.0    0    0
ace_final             arms/impact/1.0          1425   425   500   500   9   1   1   556.7  49.2   43.9     44263   0.0    0    0
3089_sub              arms/impact/1.0          1342   425   500   417   9   1   3   401.9  34.8   32.0     35245   0.0    0    0
merged                arms/impact/1.0          1342   425   500   417   9   1   3   396.1  34.0   38.3     37818   0.0    0    0
sayeed                arms/impact/1.0           745   425   160   160   9  11  11   425.4  34.0    0.0        68   0.0    0    0
harsh                 peers/clean/0.0             0     0     0     0NoneNoneNone   -42.2  32.9   67.9     26816   0.0    0    0
3089_sub              peers/clean/0.0             0     0     0     0NoneNoneNone   -18.6  22.2    0.0         0   0.0    0    0
sayeed                peers/clean/0.0             0     0     0     0NoneNoneNone   -18.6  22.2    0.0         0   0.0    0    0
merged                peers/clean/0.0             0     0     0     0NoneNoneNone   -18.6  22.2    0.0         0   0.0    0    0
ace_tuned             peers/clean/0.0             0     0     0     0NoneNoneNone   -20.6  30.5    2.2      1576   0.0    0    0
ace_final             peers/clean/0.0             0     0     0     0NoneNoneNone    -4.5  32.0    2.1      1509   0.0    0    0
harsh                 peers/fit/0.5            1795  1000   378   417   1   4   3   342.2  38.3   79.2     31710   0.0    0    0
ace_tuned             peers/fit/0.5            1647  1000   341   306   1   5   6   300.4  35.9    2.9      2157   0.0    0    0
ace_final             peers/fit/0.5            1647  1000   341   306   1   5   6   343.1  37.3    2.8      2027   0.0    0    0
merged                peers/fit/0.5            1076   756   160   160   4  11  11   192.9  26.6    0.0        10   0.0    0    0
3089_sub              peers/fit/0.5             756   756     0     0   4NoneNone   192.9  26.6    0.0         0   0.0    0    0
sayeed                peers/fit/0.5             756   756     0     0   4NoneNone   192.9  26.6    0.0         0   0.0    0    0
harsh                 peers/fit/1.0            1874  1000   417   457   1   3   2   681.3  49.4   88.4     35529   0.0    0    0
ace_tuned             peers/fit/1.0            1682  1000   341   341   1   5   5   617.8  46.8    3.3      2442   0.0    0    0
ace_final             peers/fit/1.0            1682  1000   341   341   1   5   5   661.5  47.3    3.0      2266   0.0    0    0
3089_sub              peers/fit/1.0             834   834     0     0   3NoneNone   461.0  34.2    0.0         0   0.0    0    0
sayeed                peers/fit/1.0             834   834     0     0   3NoneNone   461.0  34.2    0.0         0   0.0    0    0
merged                peers/fit/1.0             834   834     0     0   3NoneNone   461.0  34.2    0.0         0   0.0    0    0
harsh                 trend/impact/1.0         2000  1000   500   500   1   1   1   583.4  50.3  175.6     84201   0.0    0    0
3089_sub              trend/impact/1.0         2000  1000   500   500   1   1   1   389.4  34.3  145.6     63767   0.0    0    0
sayeed                trend/impact/1.0         2000  1000   500   500   1   1   1   381.3  33.7  166.8     74066   0.0    0    0
merged                trend/impact/1.0         2000  1000   500   500   1   1   1   378.4  34.2  149.4     65908   0.0    0    0
ace_tuned             trend/impact/1.0         2000  1000   500   500   1   1   1   522.0  49.2  152.8     70887   0.0    0    0
ace_final             trend/impact/1.0         2000  1000   500   500   1   1   1   537.3  50.1  159.5     74315   0.0    0    0
harsh                 volwar_hard/fit/1.0      2000  1000   500   500   1   1   1   594.3  48.3  167.0    109614   0.0    0    0
3089_sub              volwar_hard/fit/1.0      2000  1000   500   500   1   1   1   428.9  35.2   46.6     50464   0.0    0    0
merged                volwar_hard/fit/1.0      2000  1000   500   500   1   1   1   424.8  34.4   54.6     52349   0.0    0    0
ace_tuned             volwar_hard/fit/1.0      2000  1000   500   500   1   1   1   572.6  46.6   54.9     54134   0.0    0    0
ace_final             volwar_hard/fit/1.0      2000  1000   500   500   1   1   1   613.6  47.1   56.6     56159   0.0    0    0
sayeed                volwar_hard/fit/1.0      1756  1000   378   378   1   4   4   469.0  34.9    3.9      5493   0.0    0    0
```

## 7. Harsh evaluator, ace_final controller variants vs harsh, 100 sessions, seeds 97000000+, field seed 73

```
bot                   scenario                TOTAL   pnl   vol   ord rkP rkV rkO  avgPnL    se  fills  notional   pen stop  rej
base                  arms/fit/0.5             1682   682   500   500   5   1   1   373.7  43.6   40.5     41481   0.0    0    0
rb400                 arms/fit/0.5             1682   682   500   500   5   1   1   373.6  43.6   40.7     41678   0.0    0    0
rb1000                arms/fit/0.5             1682   682   500   500   5   1   1   373.6  43.6   40.7     41678   0.0    0    0
eh-.1                 arms/fit/0.5             1546   546   500   500   7   1   1   330.8  41.8   71.2     65303   0.0    0    0
rb1000_oh-.8_l.8      arms/fit/0.5             1546   546   500   500   7   1   1   294.7  41.1  115.7     63750   0.0    0    0
harsh                 arms/fit/0.5             1546   546   500   500   7   1   1   348.9  43.5  127.2     84336   0.0    0    0
oh-.8                 arms/fit/0.5             1425   425   500   500   9   1   1   269.2  39.0  142.3     77853   0.0    0    0
rb1000_oh-.8          arms/fit/0.5             1425   425   500   500   9   1   1   268.6  39.0  142.8     78078   0.0    0    0
rb1000_oh-.8_eh-.1    arms/fit/0.5             1425   425   500   500   9   1   1   230.8  37.7  162.8     95936   0.0    0    0
oh-.8                 arms/fit/1.0             1425   425   500   500   9   1   1   533.8  55.5  162.2     88469   0.0    0    0
rb1000_oh-.8          arms/fit/1.0             1425   425   500   500   9   1   1   533.7  55.5  162.2     88468   0.0    0    0
rb1000_oh-.8_eh-.1    arms/fit/1.0             1425   425   500   500   9   1   1   485.9  54.2  185.8    108780   0.0    0    0
eh-.1                 arms/fit/1.0             1383   425   500   457   9   1   2   604.3  57.4   81.7     75200   0.0    0    0
rb1000_oh-.8_l.8      arms/fit/1.0             1383   425   500   457   9   1   2   567.6  57.7  129.1     70901   0.0    0    0
harsh                 arms/fit/1.0             1383   425   500   457   9   1   2   671.1  60.4  138.1     90801   0.0    0    0
base                  arms/fit/1.0             1340   425   457   457   9   2   2   655.5  58.8   45.6     46346   0.0    0    0
rb400                 arms/fit/1.0             1340   425   457   457   9   2   2   655.5  58.8   45.7     46431   0.0    0    0
rb1000                arms/fit/1.0             1340   425   457   457   9   2   2   655.5  58.8   45.7     46431   0.0    0    0
rb1000_oh-.8          arms/impact/1.0          1425   425   500   500   9   1   1   470.7  57.0  159.4     86653   0.0    0    0
rb1000_oh-.8_eh-.1    arms/impact/1.0          1425   425   500   500   9   1   1   424.5  55.8  181.3    106437   0.0    0    0
oh-.8                 arms/impact/1.0          1383   425   500   457   9   1   2   471.3  57.0  159.1     86514   0.0    0    0
eh-.1                 arms/impact/1.0          1383   425   500   457   9   1   2   540.3  58.6   79.0     72403   0.0    0    0
rb1000_oh-.8_l.8      arms/impact/1.0          1383   425   500   457   9   1   2   499.2  58.1  127.9     70346   0.0    0    0
harsh                 arms/impact/1.0          1383   425   500   457   9   1   2   599.0  64.6  136.3     89700   0.0    0    0
base                  arms/impact/1.0          1340   425   457   457   9   2   2   592.7  60.1   42.9     43693   0.0    0    0
rb400                 arms/impact/1.0          1340   425   457   457   9   2   2   592.7  60.1   43.0     43782   0.0    0    0
rb1000                arms/impact/1.0          1340   425   457   457   9   2   2   592.7  60.1   43.0     43782   0.0    0    0
rb1000_oh-.8_eh-.1    peers/fit/0.5            2000  1000   500   500   1   1   1   289.2  42.0  139.6     48489   0.0    0    0
oh-.8                 peers/fit/0.5            1957  1000   457   500   1   2   1   289.0  40.2  154.4     41224   0.0    0    0
rb1000_oh-.8          peers/fit/0.5            1957  1000   457   500   1   2   1   289.0  40.2  154.4     41224   0.0    0    0
rb1000_oh-.8_l.8      peers/fit/0.5            1917  1000   417   500   1   3   1   316.0  42.4  108.8     36506   0.0    0    0
harsh                 peers/fit/0.5            1915  1000   457   457   1   2   2   401.0  45.0   90.7     37299   0.0    0    0
base                  peers/fit/0.5            1682  1000   341   341   1   5   5   412.7  45.0    3.0      2233   0.0    0    0
rb400                 peers/fit/0.5            1682  1000   341   341   1   5   5   412.7  45.0    3.0      2233   0.0    0    0
rb1000                peers/fit/0.5            1682  1000   341   341   1   5   5   412.7  45.0    3.0      2233   0.0    0    0
eh-.1                 peers/fit/0.5            1682  1000   341   341   1   5   5   395.6  44.5   14.1     11791   0.0    0    0
oh-.8                 peers/fit/1.0            2000  1000   500   500   1   1   1   550.5  55.9  175.0     46689   0.0    0    0
rb1000_oh-.8          peers/fit/1.0            2000  1000   500   500   1   1   1   550.5  55.9  175.0     46689   0.0    0    0
rb1000_oh-.8_eh-.1    peers/fit/1.0            2000  1000   500   500   1   1   1   556.7  57.7  158.0     54509   0.0    0    0
rb1000_oh-.8_l.8      peers/fit/1.0            1957  1000   457   500   1   2   1   590.7  57.8  117.5     39461   0.0    0    0
harsh                 peers/fit/1.0            1915  1000   457   457   1   2   2   717.2  61.5  104.8     42423   0.0    0    0
base                  peers/fit/1.0            1682  1000   341   341   1   5   5   696.5  59.5    3.5      2728   0.0    0    0
rb400                 peers/fit/1.0            1682  1000   341   341   1   5   5   696.5  59.5    3.5      2728   0.0    0    0
rb1000                peers/fit/1.0            1682  1000   341   341   1   5   5   696.5  59.5    3.5      2728   0.0    0    0
eh-.1                 peers/fit/1.0            1682  1000   341   341   1   5   5   676.3  58.8   15.4     13261   0.0    0    0
oh-.8                 volwar_hard/fit/1.0      2000  1000   500   500   1   1   1   535.4  56.8  170.5    107184   0.0    0    0
rb1000_oh-.8          volwar_hard/fit/1.0      2000  1000   500   500   1   1   1   535.4  56.8  170.5    107184   0.0    0    0
rb1000_oh-.8_eh-.1    volwar_hard/fit/1.0      2000  1000   500   500   1   1   1   534.4  57.7  155.8    106988   0.0    0    0
eh-.1                 volwar_hard/fit/1.0      1957  1000   500   457   1   1   2   566.6  56.6  122.8    104029   0.0    0    0
rb1000_oh-.8_l.8      volwar_hard/fit/1.0      1957  1000   500   457   1   1   2   593.2  59.3  110.9     69836   0.0    0    0
harsh                 volwar_hard/fit/1.0      1957  1000   500   457   1   1   2   708.7  62.9  113.6     80067   0.0    0    0
base                  volwar_hard/fit/1.0      1917  1000   500   417   1   1   3   633.1  58.8   75.1     70986   0.0    0    0
rb400                 volwar_hard/fit/1.0      1917  1000   500   417   1   1   3   633.1  58.8   75.1     70986   0.0    0    0
rb1000                volwar_hard/fit/1.0      1917  1000   500   417   1   1   3   633.1  58.8   75.1     70986   0.0    0    0
```
