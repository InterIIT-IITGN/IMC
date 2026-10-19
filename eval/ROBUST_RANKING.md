# Robust ranking of every local bot (`eval/robust.py`)

**Pick for Round 1: `strategies/round1/sayeed_r1_v5.py`.** (Older versions v1–v4 live on the `sayeed` branch.) It is 1st of 31 in the full arena, 1st of 15 in the crowded field at 3 RFQs, and competitive against the kit's demo dealers.

## The two testers

```bash
python eval/robust.py demo  --bots auto --suite check --loads 3,36    # each bot alone vs the 2 example dealers
python eval/robust.py arena --bots auto --suite check --loads 3,36    # every bot in the same sessions
python eval/robust.py arena --suite quick --loads 3                   # ~5-minute check
```

| | `demo` | `arena` |
|---|---|---|
| Field | the bot + the kit's 2 example dealers (markups U(0.03, 0.20), flatten every position), as in `demo/run_demo.py` | all bots together, seats rotated each session, as in the real event |
| Ranked against | the other bots, as if their identical sessions were one round | each other, in those same sessions |

**Common to both:**
- **Bots:** `--bots auto` finds every `strategies/**/*.py` with a `Dealer` class and counts identical files once (preferring `round1/`). A file that can't load scores nothing.
- **Price paths by source**, scored separately and pooled:
  - fresh synthetic windows nothing was tuned on (`synth_check1-3` / `synth_final1-3`, 120 windows);
  - stress windows: fat tails, 2× volatility, slow and fast gap reversion (40);
  - both demo files (36 sessions).
  - Every (window, repeat) gets its own customer seed.
- **Kit failure rules (strict):** an exception, a call over 1 s or a wrong return type shuts the bot down for the rest of the session. Its quotes are withdrawn, and its positions stay and are settled.
- **Scoring (`IMC_TRADING.pdf`):**
  - A = average-PnL rank (P), B = summed customer notional rank (P/2), C = summed orders rank (P/2), each ((N − r)/N)²;
  - PnL and notional rounded to 0.01; tied teams share the points of the ranks they occupy;
  - ineligible teams are removed and the rest re-ranked: average PnL ≤ 0 scores nothing, and B/C also need at least 1 customer trade.
- **Uncertainty:** block bootstrap over price windows gives expected points (5–95%) and P(1st). P(average ≤ 0) is computed for 10- and 20-session rounds, since the live count isn't published.
- **Consistency:** rank by source, so you can see whether a position holds on every kind of path.

## Results

### Arena: 31 bots, new price files (`check` suite, 196 sessions per load)

| # | Bot | Exp. points @3 | @36 | **Mean** | P(1st) @3 / @36 | P(avg ≤ 0), 10 sessions |
|---|---|---:|---:|---:|---:|---:|
| 1 | **sayeed_r1_v5** | 159 | **183** | **171** | 3% / 67% | 6% |
| 2 | sayeed_r1_v4 | **193** | 119 | 156 | 82% / 2% | 16% |
| 3 | sayeed_r1_v1 | 148 | 137 | 142 | 13% / 10% | 25% |
| 4 | sayeed_r1_v2 | 116 | 149 | 133 | 1% / 17% | 22% |
| 5 | team/kalp_v4 | 127 | 120 | 124 | 0% / 0% | 5% |
| 7 | round1/kalp_v4 | 80 | 137 | 108 | 0% / 0% | 1% |
| 8 | round1/raj_v4 | 74 | 137 | 106 | 0% / 1% | 10% |
| 10 | round1/kalp_v3 | 104 | 85 | 95 | 0% / 0% | 12% |

Our four versions share these sessions and undercut each other. At 3 RFQs, v5's price discovery hands v4 some orders. Alone (below), v5 matches v4.

### Crowded field, one of ours at a time + 14 stand-ins (`eval/round_eval.py`, 120 new windows)

| | 3 RFQs: exp. points (rank of 15), PnL | 36 RFQs: exp. points (rank), PnL |
|---|---|---|
| v4 | 165 (1st), +8.51 | 139 (2nd), +7.01 |
| **v5** | 164 (1st), +8.53 | 124 (5th), +5.77 (vs v4: −1.2 ± 1.9) |

### Demo dealers: top teammate bots + ours (8 bots, `check` suite)

| # | Bot | Exp. points @3 | @36 | Mean | P(1st) @3 / @36 |
|---|---|---:|---:|---:|---:|
| 1 | kalp_v4 | 127 | 133 | 130 | 37% / 40% |
| 2 | raj_v4 | 118 | 100 | 109 | 25% / 4% |
| 3 | kalp_v3 | 104 | 103 | 104 | 4% / 1% |
| 4 | raj_v3 | 45 | 131 | 88 | 0% / 49% |
| 5 | **v5** | 101 | 57 | 79 | **34%** / 5% |
| 6 | v4 | 102 | 3 | 53 | 0% / 0% |

What this table says:
- **3 RFQs:** v5 has the steadiest PnL (+12.6, 95% of sessions positive).
- **36 RFQs:** PnL is tied (+74 to +75), but kalp_v4 wins more orders (376 vs 339). That's v5's remaining weakness, and it only shows when every rival is weak and the load is high.

### The full 30-bot demo ranking (`standard` suite, before v5)

raj_v4 145, raj_v3 138, kalp_v4 125, kalp_v3 112, … sayeed_r1_v4 47.
- **v4 at 36 RFQs:** +43 vs about +75 for the others. That's what led to v5.
- **Cause 1:** the markout filter declined 35% of orders on noise.
- **Cause 2:** the learner never learned to charge more when it won everything.

## Why v5

| Scenario | v5 |
|---|---|
| All teams in one session, 3 RFQs (the most likely Round 1 setup) | 1st of 15 alone; 2nd of 31 in the full arena behind v4 |
| All teams in one session, 36 RFQs | 1st of 31 (67%) |
| Rivals as weak as the example dealers, 3 RFQs | 34% chance of 1st, steadiest PnL |
| Rivals as weak as the example dealers, 36 RFQs | tied PnL, behind on volume |
| Failures | 0 crashes, 0 timeouts; max call 68 ms at 36 RFQs |
| Pre-flight (`demo/run_demo.py`) | +11.27, rank 1 of 3, 0 rejections, 0 late messages |

Next work: volume at high load against weak rivals (kalp_v4 takes 376 orders to our 339), and about 3 more in fees per session at 36 RFQs.
