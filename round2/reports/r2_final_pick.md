# Round 2: which bot to submit (2026-10-25)

**Recommendation: submit `round2/strategies/harsh_r2_v2.py`.** It scores the most points on average with both price
sources and wins 4 of the 6 rival fields by 17-42 points. The one fallback is `hem_r2_v1`: it wins by 30-44 points in
fields where several rivals buy customer flow at a loss (R1-like, volume war), and its worst field is much better.
Pick hem_v1 instead only if the team thinks that kind of field has more than about a 40% chance of happening in R2
(break-even below).

## The scoring rule (checked in `IMC_TRADING.pdf`, "Scoring mechanism")

Points = ((N - r) / N)^2 x P for net PnL, and x P/2 each for customer notional and RFQs filled. Dense ranking.
A team with average PnL <= 0 gets nothing from any ranking. The PDF says "1st gets full points", but its formula gives
rank 1 only ((N-1)/N)^2 = 0.92 of P (N = 23). We use the formula.

The idea "a bit more PnL is worth dropping 2-3 places in volume" is only half right. With N = 23:

| Move | Points |
| --- | ---: |
| PnL rank 2 -> 1 | +8.1 |
| PnL rank 4 -> 3 | +7.4 |
| volume rank 1 -> 3 (or orders) | -7.9 |
| volume rank 1 -> 4 | -11.6 |
| volume and orders both 1 -> 3 | -15.9 |
| volume and orders both 1 -> 4 | -23.3 |

- One PnL rank is worth about two volume ranks, so 1-for-2 is break-even and 1-for-3 is a loss.
- Volume and orders ranks move together, since both come from the same fills. Losing 2-3 places in both costs 15-23
  points, against about +8 for one PnL rank.
- Extra PnL earns nothing unless it changes the PnL rank. The exception is the eligibility cliff: the PnL that keeps
  the average positive is worth everything.

`hem_r2_v2` shows this in practice. It has the best PnL rank (1-2) in almost every field but fills only about 11 RFQs
a session, so its volume and orders ranks fall to 9-13 and it finishes 6th of our bots.

## Arena

- **Entrants:** every bot in `round2/strategies/` (12 files), plus `kalp_harsh_r2_v1` with `adaptive=True` = 13 of ours.
- **Field:** 10 rivals, taken as every second bot of each `points.py` population, which keeps that population's mix.
  23 teams in total, as in the real round.
- **Sessions:** all teams play the same sessions and compete for the same RFQs. 20 intervals x 50 RFQs.
- **Prices:** volatility as in the given data, per the team's decision.
  - Synthetic: the generator fitted to `r2_data.csv`, base parameters, 200 sessions per field, seeds 400001+.
  - Replay of `r2_data.csv`: 100 sessions per field, seeds 410001+.
- **Points:** each team is scored with the PDF formula on 300 bootstrapped 100-session rounds.

Reproduce:

    python round2/analysis/r2_final_arena_all.py pit out/arena_synth.json --fields synth --pops r1like,competitive,hogwar,sleepy,arbheavy,tightmm --sessions 200 --seed0 400001
    python round2/analysis/r2_final_arena_all.py pit out/arena_replay.json --fields replay --pops r1like,competitive,hogwar,sleepy,arbheavy,tightmm --sessions 100 --seed0 410001
    python round2/analysis/r2_final_report.py out/arena_synth.json out/arena_replay.json

### Points per round (max 200), mean over the 6 fields

| Bot | Synthetic | Replay | Worst field | PnL / session (synth / replay) | RFQs / session | Eligible rounds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **harsh_r2_v2** | **149.8** | **144.6** | 101.3 | 55.9 / 64.7 | 88 | 100% |
| hem_r2_v1 | 146.1 | 138.2 | **129.1** | 50.8 / 59.4 | 51 | 100% |
| kalp_harsh_r2_v1 (defaults) | 127.6 | 133.4 | 120.9 | 51.9 / 63.8 | 36 | 100% |
| harsh_r2_v1 (current submission) | 124.0 | 133.4 | 117.6 | 51.4 / 64.0 | 36 | 100% |
| kalp_harsh_r2_v1 adaptive | 125.5 | 124.3 | 108.6 | 51.5 / 62.8 | 36 | 100% |
| hem_r2_v2 | 112.1 | 102.7 | 86.2 | 54.7 / 63.4 | 11 | 100% |
| kalp_r2_v7 | 85.9 | 85.9 | 63.8 | 26.9 / 23.5 | 16-18 | 98-99% |
| kalp_r2_v5, v6 | 81-83 | | 62.6 | ~27 | 14-15 | 98-99% |
| kalp_r2_v1..v4 | 8-52 | | 0-15 | -42 to +10 | | often ineligible |

No bot paid a penalty. The raw session data was not kept in the repo; the commands above regenerate it (about 10 minutes on 11 cores).

### The two leaders, field by field

| Field | harsh_v2 (synth / replay) | hem_v1 (synth / replay) | harsh_v2 - hem_v1 (avg) |
| --- | ---: | ---: | ---: |
| competitive (rivals tight and learning) | 157 / 161 | 145 / 129 | +22 |
| tightmm (price war, nobody below fair) | 159 / 153 | 136 / 136 | +20 |
| sleepy (wide quoters, arb-only teams) | 182 / 177 | 156 / 135 | +34 |
| arbheavy (most teams harvest gaps) | 173 / 165 | 138 / 143 | +28 |
| r1like (R1 field: 5 of 22 buy flow through the mid) | 120 / 110 | 149 / 142 | -30 |
| hogwar (9 of 22 buy flow through the mid) | 108 / 101 | 152 / 144 | -44 |

- **Why harsh_v2 wins most fields:** it prices each fill by its value after hedging (`harsh_r2_v2.md`: continuation
  value, soft capacity reserve, order bonus 0.60). So it quotes tighter than hem_v1 wherever that still pays. It
  fills about 88 RFQs a session, against 51, and takes volume and orders rank 1-2.
- **Why it loses to hem_v1 when rivals buy flow at a loss:** harsh_v2 will not follow those rivals' prices. Its fills
  drop to about 3-4 a session and its volume rank to about 10. hem_v1 keeps 7-8 fills a session there and holds
  volume rank 1-2.
- **Break-even:** harsh_v2 gains about +26 on the four normal fields and loses about -37 on the two loss-leader fields.
  It is the better pick unless the chance of a loss-leader field is above 26 / (26 + 37) = 41%.

### Why we expect fewer loss-leaders in R2 than in R1

- R1 had 36 RFQs per session. Buying them through the mid cost the loss-leaders a few units of PnL, and the arb
  covered it.
- R2 has about 5,300 units of customer flow per session. At R1's -0.10 per unit through the mid, that costs hundreds
  per session, far more than the arb's ~+28. Teams doing that would fail the eligibility cliff, and anyone who tests
  on the R2 kit will see it.
- Some teams will still buy flow, but a field full of them (hogwar) is unlikely to survive.
- This is a judgement, not a measurement. It is the one assumption the recommendation depends on.

## Caveats

- **Our bots fill 13 of the 23 seats.** In the real round only one of them plays, and the rivals are unknown.
  - An earlier 5-bot shared pit (5 candidates + 18 rivals, 300 sessions per field, seeds 300001+) gave the same
    ordering and the same split by field: harsh_v2 first in competitive, tightmm, sleepy and arbheavy; hem_v1 first
    in r1like and hogwar.
  - Solo runs (one bot against 22 rivals) were stopped before they finished, at the team's request.
- **Stress volatility is not tested here,** following the team's call that R2 volatility matches the data. Harsh's
  own benchmark shows harsh_v2 losing money when volatility is doubled and gaps are halved (`harsh_r2_v2_benchmark.md`).
  If live prices turn out much more volatile than the sample, hem_v1 is the safe choice.
- **The current submission (`harsh_r2_v1`) is 11-26 points behind both leaders** in every view, so it should be
  replaced either way.
- **Pre-flight passes for all five R2 candidates.** Before shipping, copy `harsh_r2_v2.py` to
  `round2/final_submission/3089_round2.py` and rerun the check. Its docstring says "Derived from harsh_r2_v1 and
  hem_r2_v1". Those are not IIT names, but reword it the same way the v1 submission was reworded.
