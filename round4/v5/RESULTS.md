# Frozen V5 validation (fresh seeds, no tuning after the freeze)

Bot `round4/strategies/raj_r4_v5.py`, sha256 `ab381ccf3033d0535b069f77b88eec841c441eb86b62c14c6b283a33ec3c7a5c` (`round4/v5/freeze.json`).
Run by `round4/v5/validate.sh` (Python 3.11.18, numpy 2.3.5). Seeds 2,000,000+ were never used before the freeze.
Squared = PDF rule ((N - r)/N)^2 with the positive-PnL gate, N = 23 (3 for Raj's generator); linear = observed organiser rule.
Simulated rivals and generators are assumptions; none of this establishes a live rank.

## Summary

- Team field (60 sessions, 6 cells): V5 first on PnL and notional in every cell, 2nd on orders; squared points V5 1,957 / Harsh 1,872 / V4 1,667 in every cell. Mean PnL 143.7k / 102.9k / 73.7k, no losing sessions.
- Stress (60 sessions, 10 scenarios): V5 first on PnL in all 10, points >= Harsh in all 10 (tie when gaps are 2x), 2,000 in 4. No-reversion (`walk`): V5 +24.2k (1 losing of 6), Harsh -2.9k (ineligible), V4 -87.1k.
- Strong field (20 sessions): V5 1,836 / Harsh 1,663 / V4 1,269; a near-pure-book V4 copy beats V5 on PnL under the total-gap generator.
- Solo vs 22 rivals (24 sessions, local + total-gap generators x 3 populations): both V5 and Harsh 2,000. V5 PnL 151.0k (sd 15.6k), 1,262 orders, 14.07m notional; Harsh PnL 126.8k (sd 3.5k), 2,664 orders, 13.24m notional.
- Raj's generator, 3 team bots only (N = 3): fit V5 1,722 / Harsh 1,167 / V4 222 (PnL 98.6k / 91.8k / 55.8k); volatile 1,444 / 1,444 / 222 (V5 first on PnL, Harsh first on both flows).
- **Failure:** Raj's non-reverting `basis_walk`: V5 mean -900 with 3 of 6 sessions losing (ineligible, 0 points); Harsh +12.4k. On selection seeds the same scenario gave V5 +14.9k: V5's result there is noisy (sd ~31k) around a small mean. V5's per-session PnL sd (16-30k) is much larger than Harsh's (2-6k).
- Health: no stops, rejects or penalties in any run; max callback 141 ms. Organiser pre-flight (bounded adapter) passed with 80 warnings about quotes intentionally priced through fair.

All-cell squared points (team + stress + strong, 18 cells): v5 mean 1939, sd 59, mean - sd 1881; harsh mean 1727, sd 405, mean - sd 1321; v4 mean 1425, sd 502, mean - sd 923

### Team field: V5 + Harsh v1 + V4 + 20 rivals

Seeds: 2000000.. (10 per cell), field `team`.

| Cell | Bot | Squared pts | Linear pts | Mean PnL | PnL sd | Losing | Orders | Notional | Ranks (PnL, vol, ord) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| local/competitive | v5 | 1957 | 1974 | 156989 | 26514 | 0/10 | 1231 | 20.32m | (1, 1, 2) |
| local/competitive | harsh | 1872 | 1930 | 97611 | 3392 | 0/10 | 2897 | 17.03m | (2, 2, 1) |
| local/competitive | v4 | 1667 | 1808 | 74275 | 9541 | 0/10 | 751 | 5.21m | (3, 3, 3) |
| local/volwar | v5 | 1957 | 1974 | 154595 | 27623 | 0/10 | 1245 | 21.05m | (1, 1, 2) |
| local/volwar | harsh | 1872 | 1930 | 97688 | 3561 | 0/10 | 2930 | 16.63m | (2, 2, 1) |
| local/volwar | v4 | 1667 | 1808 | 74870 | 9441 | 0/10 | 630 | 4.68m | (3, 3, 3) |
| local/hogwar | v5 | 1957 | 1975 | 156590 | 27538 | 0/10 | 1204 | 20.06m | (1, 1, 2) |
| local/hogwar | harsh | 1872 | 1932 | 97266 | 3669 | 0/10 | 2841 | 16.66m | (2, 2, 1) |
| local/hogwar | v4 | 1667 | 1813 | 74076 | 9083 | 0/10 | 665 | 5.20m | (3, 3, 3) |
| kalp_total/competitive | v5 | 1957 | 1974 | 131065 | 26256 | 0/10 | 1191 | 21.78m | (1, 1, 2) |
| kalp_total/competitive | harsh | 1872 | 1930 | 108155 | 1919 | 0/10 | 3106 | 17.34m | (2, 2, 1) |
| kalp_total/competitive | v4 | 1667 | 1808 | 72847 | 7323 | 0/10 | 646 | 4.23m | (3, 3, 3) |
| kalp_total/volwar | v5 | 1957 | 1974 | 131073 | 25367 | 0/10 | 1190 | 21.73m | (1, 1, 2) |
| kalp_total/volwar | harsh | 1872 | 1930 | 108222 | 1999 | 0/10 | 3104 | 17.38m | (2, 2, 1) |
| kalp_total/volwar | v4 | 1667 | 1808 | 72885 | 7304 | 0/10 | 600 | 4.13m | (3, 3, 3) |
| kalp_total/hogwar | v5 | 1957 | 1976 | 131667 | 25681 | 0/10 | 1160 | 21.44m | (1, 1, 2) |
| kalp_total/hogwar | harsh | 1872 | 1933 | 108305 | 2016 | 0/10 | 3114 | 17.42m | (2, 2, 1) |
| kalp_total/hogwar | v4 | 1667 | 1818 | 73436 | 7421 | 0/10 | 538 | 3.92m | (3, 3, 3) |

Points over cells (mean, sd, mean - sd): v5 1957, 0, 1957; harsh 1872, 0, 1872; v4 1667, 0, 1667

### Stress scenarios (team field, competitive rivals)

Seeds: 2001000.. (6 per cell), field `team`.

| Cell | Bot | Squared pts | Linear pts | Mean PnL | PnL sd | Losing | Orders | Notional | Ranks (PnL, vol, ord) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| gap_small/competitive | v5 | 2000 | 2000 | 66303 | 12352 | 0/6 | 1822 | 18.24m | (1, 1, 1) |
| gap_small/competitive | harsh | 1830 | 1907 | 33352 | 1503 | 0/6 | 1624 | 12.36m | (2, 2, 2) |
| gap_small/competitive | v4 | 1667 | 1813 | 26614 | 7463 | 0/6 | 1310 | 10.07m | (3, 3, 3) |
| gap_large/competitive | v5 | 1915 | 1947 | 289952 | 15433 | 0/6 | 787 | 17.39m | (1, 2, 2) |
| gap_large/competitive | harsh | 1915 | 1957 | 219930 | 13374 | 0/6 | 3800 | 19.04m | (2, 1, 1) |
| gap_large/competitive | v4 | 1667 | 1808 | 142713 | 14666 | 0/6 | 339 | 5.79m | (3, 3, 3) |
| fast/competitive | v5 | 1957 | 1975 | 331284 | 19504 | 0/6 | 994 | 20.79m | (1, 1, 2) |
| fast/competitive | harsh | 1872 | 1932 | 235536 | 4427 | 0/6 | 3812 | 20.20m | (2, 2, 1) |
| fast/competitive | v4 | 1667 | 1813 | 172795 | 10114 | 0/6 | 172 | 2.44m | (3, 3, 3) |
| slow/competitive | v5 | 2000 | 2000 | 51294 | 24229 | 0/6 | 1390 | 13.90m | (1, 1, 1) |
| slow/competitive | harsh | 1749 | 1845 | 29271 | 3777 | 0/6 | 1100 | 7.97m | (2, 3, 3) |
| slow/competitive | v4 | 1749 | 1857 | 12298 | 6399 | 1/6 | 1112 | 8.94m | (3, 2, 2) |
| walk/competitive | v5 | 2000 | 2000 | 24152 | 22770 | 1/6 | 763 | 8.51m | (1, 1, 1) |
| walk/competitive | harsh | 0 | 261 | -2900 | 20663 | 3/6 | 320 | 1.34m | (None, None, None) |
| walk/competitive | v4 | 0 | 43 | -87130 | 41043 | 6/6 | 1312 | 14.16m | (None, None, None) |
| reveal/competitive | v5 | 2000 | 2000 | 150300 | 14746 | 0/6 | 642 | 10.14m | (1, 1, 1) |
| reveal/competitive | harsh | 1789 | 1849 | 22872 | 27438 | 1/6 | 599 | 3.38m | (2, 3, 2) |
| reveal/competitive | v4 | 0 | 43 | -124312 | 74742 | 6/6 | 1070 | 13.50m | (None, None, None) |
| vol2/competitive | v5 | 1957 | 1975 | 155766 | 29139 | 0/6 | 1329 | 21.45m | (1, 1, 2) |
| vol2/competitive | harsh | 1872 | 1932 | 98884 | 6678 | 0/6 | 2842 | 15.95m | (2, 2, 1) |
| vol2/competitive | v4 | 1667 | 1813 | 77291 | 15095 | 0/6 | 707 | 4.77m | (3, 3, 3) |
| strong_cust/competitive | v5 | 1957 | 1974 | 191591 | 10903 | 0/6 | 1312 | 21.02m | (1, 1, 2) |
| strong_cust/competitive | harsh | 1872 | 1930 | 97092 | 4848 | 0/6 | 2832 | 16.28m | (2, 2, 1) |
| strong_cust/competitive | v4 | 1667 | 1808 | 81999 | 7573 | 0/6 | 748 | 5.05m | (3, 3, 3) |
| vol_limits/competitive | v5 | 1957 | 1974 | 137241 | 17661 | 0/6 | 1279 | 20.79m | (1, 1, 2) |
| vol_limits/competitive | harsh | 1872 | 1930 | 97434 | 4729 | 0/6 | 2813 | 16.18m | (2, 2, 1) |
| vol_limits/competitive | v4 | 1667 | 1808 | 69893 | 8124 | 0/6 | 800 | 5.25m | (3, 3, 3) |
| no_impact/competitive | v5 | 1957 | 1977 | 116892 | 18774 | 0/6 | 1302 | 20.73m | (1, 1, 2) |
| no_impact/competitive | harsh | 1872 | 1934 | 97424 | 4799 | 0/6 | 2799 | 16.37m | (2, 2, 1) |
| no_impact/competitive | v4 | 1667 | 1822 | 65163 | 8560 | 0/6 | 782 | 5.11m | (3, 3, 3) |

Points over cells (mean, sd, mean - sd): v5 1970, 27, 1943; harsh 1664, 557, 1108; v4 1342, 671, 671

### Strong field: + perturbed copies of Harsh v1 and V4 as rivals

Seeds: 2002000.. (5 per cell), field `strong`.

| Cell | Bot | Squared pts | Linear pts | Mean PnL | PnL sd | Losing | Orders | Notional | Ranks (PnL, vol, ord) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| local/competitive | v5 | 1878 | 1917 | 150414 | 28643 | 0/5 | 597 | 12.49m | (1, 1, 4) |
| local/competitive | harsh | 1673 | 1814 | 105737 | 5844 | 0/5 | 1398 | 9.01m | (4, 3, 1) |
| local/competitive | v4 | 1225 | 1505 | 72953 | 4933 | 0/5 | 147 | 1.81m | (6, 6, 6) |
| local/hogwar | v5 | 1878 | 1925 | 150706 | 28698 | 0/5 | 579 | 12.71m | (1, 1, 4) |
| local/hogwar | harsh | 1712 | 1838 | 106207 | 5031 | 0/5 | 1394 | 8.71m | (3, 4, 1) |
| local/hogwar | v4 | 1295 | 1583 | 72666 | 4573 | 0/5 | 120 | 1.93m | (6, 5, 5) |
| kalp_total/competitive | v5 | 1793 | 1885 | 140956 | 16477 | 0/5 | 501 | 13.70m | (2, 1, 4) |
| kalp_total/competitive | harsh | 1669 | 1818 | 124439 | 4258 | 0/5 | 1429 | 8.35m | (3, 4, 2) |
| kalp_total/competitive | v4 | 1295 | 1592 | 75754 | 3642 | 0/5 | 108 | 1.84m | (6, 5, 5) |
| kalp_total/hogwar | v5 | 1793 | 1888 | 139398 | 16452 | 0/5 | 545 | 13.57m | (2, 1, 4) |
| kalp_total/hogwar | harsh | 1599 | 1781 | 122602 | 3306 | 0/5 | 1441 | 8.99m | (5, 3, 1) |
| kalp_total/hogwar | v4 | 1260 | 1578 | 75924 | 3910 | 0/5 | 71 | 1.61m | (6, 5, 6) |

Points over cells (mean, sd, mean - sd): v5 1836, 43, 1793; harsh 1663, 41, 1623; v4 1269, 29, 1240

### Raj's independent generator (round4/sim/synthetic.py), 3 team bots only, 6 sessions each, seeds 2004000..

| Scenario | Bot | Squared pts (N=3) | Mean PnL | PnL sd | Losing share | Orders | Notional |
|---|---|---:|---:|---:|---:|---:|---:|
| fit | v5 | 1722 | 98563 | 30819 | 0.00 | 1459 | 20.89m |
| fit | harsh | 1167 | 91848 | 5755 | 0.00 | 2695 | 16.54m |
| fit | v4 | 222 | 55834 | 9765 | 0.00 | 790 | 5.15m |
| volatile | v5 | 1444 | 224685 | 80837 | 0.00 | 944 | 17.97m |
| volatile | harsh | 1444 | 206627 | 21488 | 0.00 | 3686 | 19.71m |
| volatile | v4 | 222 | 116619 | 22487 | 0.00 | 305 | 4.48m |
| basis_walk | v5 | 0 | -900 | 31655 | 0.50 | 1731 | 6.58m |
| basis_walk | harsh | 2000 | 12379 | 7484 | 0.00 | 560 | 2.57m |
| basis_walk | v4 | 0 | -83042 | 30808 | 1.00 | 1656 | 18.27m |

