# Round 4 data policy for our simulator, arena and bots

Adopted from Raj's `round4/DATA_POLICY.md` (branch `raj_r4`). Row boundaries live in `round4/sim/splits.py`.

| Use | Rows (inclusive, zero-based) | Intervals |
| --- | --- | --- |
| Fitting (generator, bot constants, RFQ mix) | 0-1800 | 1-180 |
| Embargo | 1801-1899 | |
| Development (`dev`, selection) | 1900-2400 | 191-240 |
| Reserved holdout (arena `--mode holdout`) | 2401-3000 | 241-300 |

Rules: nothing is fitted on dev or holdout. `fit_prices.py`, the RFQ product/customer mix in `r4sim.py` and the `SIG` constants
embedded in `round4/strategies/kalp_r4_v*.py` (via `embed.py`) read train rows only. The holdout holds 60 intervals, so holdout
sessions are capped at 59 intervals: a short-window diagnostic, not full-length evidence. Full-length (100-interval) evidence
comes from the synthetic generator.

Disclosure: the exploratory analysis in `round4/analysis/` (written before this policy) looked at all 3,001 rows. Its conclusions
(no drift, mean-reverting gaps, weak customer signal) are the same on train and holdout (`synth_gen.py validate`), and no parameter
used by the bots or the simulator comes from the dev or holdout rows. The earlier arena results in `round4/experiments_log.md`
(fit on all rows, `--source`) predate this policy and should be re-run with `--mode`.

## Arena modes

```bash
python round4/arena/arena.py BOT [BOT ...] --mode synthetic --intervals 100 --sessions 100   # fitted on train only
python round4/arena/arena.py BOT [BOT ...] --mode holdout   --sessions 30                    # reserved rows, <= 59 intervals
python round4/arena/arena.py BOT [BOT ...] --mode synthetic,holdout                          # both
python round4/sim/synth_gen.py validate                  # synthetic vs train vs holdout statistics
python round4/sim/synth_gen.py csv out.csv --seed 3 --ticks 1001   # a synthetic history in r4_data.csv format
```
