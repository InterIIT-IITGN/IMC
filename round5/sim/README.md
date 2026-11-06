# Round 5 fast simulator (`round5/sim/`)

A numpy re-implementation of the organisers' session loop (`rfq/engine.py` + `rfq/runner.py`) for R4 and R5 kits. There are no
websockets, no wall clock and no 1 s timing: bot methods are called directly, so a 100-interval session (10,000 RFQs, 1,004 price
rows, 300 products) takes ~0.65 s, and 12 cores run ~4.5 sessions/s. Time limits are checked separately (max call time is
reported, and the organisers' `r5_demo.py` runs at the end).

**Validated**: `python round5/sim/test_engine.py` plays the same window, RFQs, bot and rand draws through the organisers' engine and
through this one. PnL, trade counts and positions are identical (PnL 4,056.6050 in both). Settlement matches `settle_with` to 4e-16.

| File | What |
| --- | --- |
| `kit.py` | `load_kit("r5"/"r4")`: specs as arrays, rules parsed with the organisers' parser, resolved to base legs (`W`, `c`), per-draw rand loadings (`R`), `settle()`, depth; `load_history()` |
| `market.py` | price paths (`replay_prices`, `SynthPrices`: base random walks + one-level rules with AR(1) noise, fitted per product) and customers (`history_rfqs`, `SynthRFQs` with smart/dumb accuracy by size); `fit()` writes `synth_r5.json` / `synth_r4.json` from TRAIN rows 0-1800 |
| `validate_flow.py` | checks that `synthflow` sessions reproduce the history's customer-flow impact (per-RFQ markouts by type and size, factor betas) |
| `engine.py` | `run_session(K, X, rfqs, bots, field, n_int, seed, ...)`: penalties at every boundary (during-session limits) before matching, hidden customer limits U(0.05, 0.25), exchange-trade rejection on limit breaches, closing window (4 rows), settlement penalties, settlement at the rand draws; `on_market` / `on_fill` get an Exchange handle |
| `field.py` | `Field`: best rival price per RFQ, drawn from R4 live clearing quantiles (price bin x size x interval phase, `field_r4.json`), rival winner from R4 win shares; `refarb()`: vectorised bang-bang reference arb (sets rivals' PnL) |
| `fit_rivals.py`, `rivals_r4.json`, `validate_rivals.py` | **`BotField`** (use `--opts '{"field":"bots"}'`): every R4 team as its own quoting model (P(quote through the price) and giveaway size in log price, size and phase), MLE on all 105k R4 RFQs; reproduces each team's R4 fills, notional, cost per order and price mix (corr 0.99+) |
| `../arena/arena.py` | arena: several bots in the same sessions + the field, one 23-team table; bots from other branches in `../arena/bots/` |
| `calibrate_field.py` | builds `field_r4.json` from the organisers' R4 session logs (zip not in git) |
| `points.py` | PS-rule points for a simulated round (23 teams: us + 22 R4 rivals); rival PnL = `arb_mult` x R4 arb ratio x refarb − their simulated flow cost |
| `run.py` | parallel paired evaluation CLI: sources `replay` (history windows), `synth`, `synthflow` (history-like customer flow that moves prices), `r4live` (organisers' R4 paths + real RFQs + real winning prices) |
| `grid.py` | grid / random search over constructor parameters; CSV out |
| `r4live.py` | loader for the organisers' R4 session folders |
| `test_engine.py` | the cross-check above |

```bash
python round5/sim/test_engine.py
python round5/sim/run.py round5/strategies/kalp_r5_v1.py 'round5/strategies/kalp_r5_v1.py:{"c_o":20}' --source replay,synth --sessions 24
python round5/sim/run.py BOT --source r4live --r4 PATH/TO/IMC/r4 --sessions 16
python round5/sim/grid.py BOT --grid '{"a":[1,2],"b":[0.25,0.5]}' --opts '{"no_rfq":true}' --objective pnl --out round5/results/x.csv
python round5/sim/grid.py BOT --grid '{"c_o":[0,20]}' --opts '{"arb_mults":[1.0,1.25,1.506]}' --objective points_worst
```

`--opts` keys: `no_rfq` (arb only), `field_scale` (rivals' subsidies x k), `cost_scale` (rivals' flow cost in their PnL x k),
`arb_mults` (rival arb strength scenarios), `gap_mult` (synth gap size), `cust_strength` (synth smart/dumb accuracy x k),
`lag_prob` (exchange trades fill at the next row's price with this probability), `quote_every` (`last` default: quote on the
interval's first and last row only; `tick` as live).

## Modelling choices to keep in mind

- Rivals are a statistical field, not bots. Their best price per RFQ comes from the R4 clearing distribution (all R4 RFQs were filled
  through the exchange price). R5 has 2x the RFQs and products priced up to 182k (R4 max 21k): above the R4 range the top bin's bps
  are used. `field_scale` is the robustness knob.
- Rival PnL: the R4 top cluster earned 1.51x what a gap-sign bang-bang earns on the same paths, for reasons we have not found yet
  (`round5/experiments_log.md`). `arb_mult` = 1.506 assumes their edge carries over to R5; 1.0 assumes it does not.
- The live session length is unknown (R4 live: 100 intervals). Bots never learn it; the closing window is the only end signal.
