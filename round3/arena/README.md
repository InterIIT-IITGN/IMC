# Round 3 arena: earlier Sayeed bots and team submissions, ported to R3

| Path | What |
| --- | --- |
| `legacy/` | originals: `sayeed_r1_v1/v2/v4/v5`, `sayeed_v3` (from `origin/sayeed`), `sub_r1_3089` (R1 submission), `sub_r2_3089` (R2 submission) |
| `make_ports.py` | builds `ports/*_r3.py`: constants retuned (C = A + B, R3 vols, drawdown stops widened; R2: A-E optimiser replaced by a C vs A + B arb), then `chassis_r3.py` appended |
| `chassis_r3.py` | R3 trend book + hedging (as in `3089_round3`); the legacy `quote()` sees positions relative to the book target and drift-shifted prices. `r3_book=False` = the legacy bot alone |
| `arena.py` | all candidates in the **same** sessions + rivals from a `points.py` population to 40 teams, scored with the competition formula |
| `results/` | `arena1.txt` (14 candidates), `tune_subr1.json`, `tune_v5.json`, `arena_final.txt`, `nodrift_final.txt` |

```bash
python round3/arena/make_ports.py
python round3/arena/arena.py BOT [BOT ...] --pop competitive,trend,hogwar --source synth,replay --rounds 2 --sessions 40
```

## Arena 1 (14 candidates, competitive + trend, synth + replay, seeds 3000+)

Mean points: sayeed_r3_mm 1601, 3089_round3 1573, sub_r1 port 1388, v1 1312, v3 1309, v5 1288, v4 1282, sub_r2 1237;
without the chassis (`r3_book=False`) 567-953, with avg PnL +4 to +13. The trend book is the PnL. With the chassis the
legacy bots have the best PnL (~440-460) but quote at positive edges and win almost no RFQs. v2 = v1 at R3 load (its
variance budget scales with RFQ count and never binds), so it was dropped.

## Tuning (`points.py`, alone vs 39 rivals, competitive / hogwar / trend, seeds 4000+)

- **sub_r1 port**: `min_profit` (floor on markup + edge) is the knob. 0.002 → 1659-1672, −0.03 → ~1828, **−0.06 → 1889-1901**;
  `win_bonus` 0.4 best (1901 everywhere, ties sayeed_r3_mm).
- **v5 port**: `min_unit_profit=-0.06, probe=False, lam_notional=2` → 1881 (untuned 1658).

## Final arena (5 finalists in shared sessions, 3 populations × synth/replay, seeds 8000+) and no-drift stress

| bot | mean pts | worst cell | no drift fit / impact (PnL) |
| --- | ---: | ---: | ---: |
| `sayeed_r3_mm` | **1722** | **1679** | −11 / +56 |
| `3089_round3` | 1673 | 1580 | −62 / +7 |
| sub_r1 port `{"win_bonus":0.4,"min_profit":-0.06}` | 1669 | 1495 | −31 / +37 |
| sub_r1 port `{"win_bonus":0.15,"min_profit":-0.06}` | 1644 | 1496 | **+21 / +90** |
| v5 port `{"lam_order":1,"lam_notional":2,"min_unit_profit":-0.06,"probe":false}` | 1644 | 1510 | +13 / +79 |

sayeed_r3_mm wins overall and has the best worst case. The learned-markup ports win some cells (sub_r1 0.4 tops hogwar
replay) and are the only ones that stay positive with no drift. Caveat: the five finalists share one trend book, so in
this arena they compete with each other for the same flow; live there is only one of ours.
