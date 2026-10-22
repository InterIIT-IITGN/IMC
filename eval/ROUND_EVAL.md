> Note: this was written for v4. The current pick is v5 (`strategies/round1/sayeed_r1_v5.py`, see `ROBUST_RANKING.md`); v1–v4 are on the `sayeed` branch.

# Round evaluation: how to tell which bot is best, and the Round 1 pick

**Pick for Round 1: `strategies/sayeed_r1_v4.py`** (v3 with selective, calibrated pre-hedging), renamed to the team code.
It ranks 1st–3rd of 15 at 3 RFQs per interval and 1st of 15 at 36, with an 87% chance of 1st at 36.
It keeps v3's low variance when competition is thin. It passes the pre-flight check: a full session, rank 1 of 3, 0 rejections, 0 late messages.

## 1. What the problem statement implies for testing

| Rule (`IMC_TRADING.pdf`) | Consequence |
|---|---|
| "Every participating dealer receives the same request simultaneously"; interval 1 starts when every team's bot has connected | **One crowded session with all N teams**, not you vs 2 example dealers |
| 5 s intervals, 10 price updates, 2 s final hedge window | The live clock matters only for crashes and timeouts (checked live, §4) |
| RFQs per interval "grow with the round (3 in small rounds, 50+ in large ones)" | Round 1's load is unknown: **test 3 and 36** |
| Live sessions are new paths "from the same model"; `demo_data.csv` is Round 1's data | **Evaluate on fresh paths** from the fitted model (`analysis/make_synthetic.py`), never on files anyone tuned on |
| Average PnL rank (P) + summed notional rank (P/2) + summed orders rank (P/2); ((N−r)/N)²; ties share; average ≤ 0 means zero points | **Score with exactly that**, and report P(1st) and P(average ≤ 0) |

## 2. Why earlier backtests disagreed

| Backtest | What misled it |
|---|---|
| Us vs 2 example dealers (`eval/harness.py`, `tools/backtest.py`) | **Wrong field.** With 2 weak rivals we win most RFQs at a wide markup. In a 15–20 dealer session the markup collapses |
| Dashboard arena, default rows `0,300,600,900` | **Only 4 price paths.** "80 sessions" was 20 customer seeds × 4 start rows, but the price path drives most of the PnL. The dashboard also keeps each bot in a fixed seat and ranks by mean PnL / win %, not by points |
| Raj's 36-RFQ runs (v2 negative) | At 36 RFQs a session swings ±30–70. On the same 16 sessions v2 was −14.8 live and −24.9 offline, so it's those windows, **not** the live clock. On 120 fresh windows v2 is +11 |
| 14/17-bot arenas with v1, v2 and v3 all in the session | **Our own bots undercut each other** for the same orders, which cut each one's orders from about 12 to 3–6 per session and its PnL rank. In the real round the team has one bot |
| The demo files (training / holdout) | Only 9–13 independent windows each; every team has tuned on training, and holdout has been looked at many times |

Live and offline agree when compared on the *same* sessions: no systematic live penalty for our bots (`eval/offline_twin.py`). The offline engine is the kit's own matching code without the clock, about 100× faster.

## 3. The framework (`eval/round_eval.py`)

1. **Field:** the candidate, alone, plus stand-ins for other teams in the same sessions, seats rotated each session.
   - Stand-ins: all 10 teammate bots (independent implementations) and 4 example dealers with wide / wide / tight / sub-fee markups.
   - N = 15.
2. **Loads:** 3 and 36 RFQs per interval. A bot must be good at both.
3. **Paths:** fresh synthetic windows from the fitted model, used once. Tune on one set (`synth_tune1`), decide on another (`synth_final1-3`, 120 windows).
4. **Score:** the official formula on the round's sessions; window-block bootstrap for expected points, P(1st) and P(average ≤ 0).
5. **Compare candidates one at a time** against the same field and sessions, with paired PnL differences (`eval/final_compare.py`).
6. **Live check** at 5 s (`eval/web_arena.py --interval 5`) for crashes, timeouts and late messages.

## 4. Results (final set: 120 fresh windows, nothing tuned on them)

| Candidate | 3 RFQs: exp. points (rank of 15) | avg PnL | 36 RFQs: exp. points (rank) | avg PnL | P(1st) @3 / @36 | Mean |
|---|---:|---:|---:|---:|---:|---:|
| v4, pre-hedge off | 179 (1) | +9.24 | 171 (1) | +9.83 | 78% / 60% | 175 |
| **v4, selective pre-hedge** | 155 (3) | +8.37 | **188 (1)** | **+15.37** | 50% / **87%** | 172 |
| v3 | 155 (2) | +8.39 | 182 (1) | +12.77 | 46% / 81% | 169 |
| v2 | 151 (2) | +8.28 | 174 (1) | +11.04 | 44% / 70% | 163 |
| v1 | 145 (3) | +8.02 | 175 (1) | +11.17 | 30% / 71% | 160 |

Paired PnL differences vs v4 (selective), on the same sessions:
- **3 RFQs:** off +0.87 ± 0.88, v3 +0.02 ± 0.50, v2 −0.10 ± 0.55, v1 −0.35 ± 0.56. All of these are noise.
- **36 RFQs:** off −5.54 ± 2.69, v3 −2.60 ± 2.57, v2 −4.33 ± 2.57, v1 −4.20 ± 2.58.

What the results say:
- **At 3 RFQs every version of ours is tied on PnL.** The field's best PnL is +9.4 (kalp_v4). We lead both volume rankings with about 12 orders per session, against about 2 for the teammate bots.
- **At 36 RFQs selective pre-hedging is clearly best.**
- **Thin field (vs 2 example dealers):** off has the same mean but a session std of 16–18, with a 9% chance of a negative 10-session average on holdout. Selective keeps v3's std of 3.7 / 5.2.

**Gate risk** (P(average ≤ 0)) depends on how many sessions the round has; the organisers don't say.

| Load | Bot | 10-session round | 20 | 50 |
|---|---|---:|---:|---:|
| 3 RFQs | ours and teammates' | ≤ 0.3% | 0% | 0% |
| 36 RFQs | v4 selective | 10% | 3.5% | 0.1% |
| 36 RFQs | v3 | 15% | 6% | 0.6% |
| 36 RFQs | kalp_v4 | 14% | 7% | 1.1% |
| 36 RFQs | raj_v4 | 30% | 23% | 12% |

At high load, every bot carries real gate risk in short rounds. Reducing it is the next improvement for Rounds 2+.

**The selective pre-hedge.** An order is pre-hedged only when its calibrated win probability is at least 0.6.
- Calibration: wins / predicted wins over pre-hedged orders, shrunk to 1 and capped at 1.
- Its quote's risk charge uses P(1−P) when the order will be pre-hedged, and P otherwise.
- Pre-hedging costs fees on about q·P·(1 + 2(1−P)) of turnover to remove q²P² of variance, so it only pays for likely wins.

## 5. Reproduce

```bash
python eval/round_eval.py --bots "v4=strategies/sayeed_r1_v4.py" --field eval/team_field.txt \
    --data data/synth_final1.csv,data/synth_final2.csv,data/synth_final3.csv --repeats 1 --loads 3,36 --out eval/out/final_v4_sel.md
python eval/final_compare.py v4_sel v4_off v3 v2 v1          # after one round_eval per candidate
python eval/offline_twin.py eval/out/real_rfq36.json --bots-file eval/real_field.txt --data data/synth_base.csv --rfqs 36
python eval/web_arena.py --bots "$(cat eval/live_v4_field.txt)" --data data/synth_final1.csv --seeds 201-210 \
    --rows 0-1116:124 --zip --rfqs 36 --interval 5 --out eval/out/live_v4_rfq36.json
python demo/run_demo.py --bot strategies/sayeed_r1_v4.py
```

`data/synth_tune1.csv` and `synth_final1-3.csv` are written by `analysis/make_synthetic.py`'s `make()` with seeds 71000 and 90000 + i·104729 (`PYTHONHASHSEED=0`).

**Caveats:**
- The stand-in field is our teammates and the kit's example dealers, not the other teams' bots.
- The synthetic paths come from our fitted model of the demo data.
- The real RFQ load and session count are unknown.
