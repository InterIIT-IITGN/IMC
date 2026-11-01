# Round 4 simulator (`round4/sim/`)

200 products P001..P200 on the organisers' engine (`rfq/engine.py` via `round2/sim/r2sim.py` `R2Engine`: two limit tiers, penalties,
fees, matching, tie-breaking), the R4 specs imported from `r4/r4_exchange.py` (`PRODUCT_SPECS`), settlement from
`r4/r4_settlement_rules.csv`. One 10-interval session with 22 rivals and a light bot takes **~0.1 s**; 960 sessions in 35 s on 4 cores.

| File | What |
| --- | --- |
| `r4sim.py` | the simulator: rules parser/resolver, `SynthPrices`, `ReplayPrices`, `SynthCustomers`, `HistoryCustomers`, `RivalDealer`, `run_session()` |
| `points.py` | 23-team points (CLAUDE.md rule), rival populations `naive / competitive / volwar / sleepy / hogwar`, `evaluate()`, CLI |
| `fit_prices.py` | refits `synth_params.json` from `r4/r4_data.csv` |
| `synth_params.json` | fitted: tick log-sd of P001-P030, gap phi, gap innovation sd of P031-P200, per-interval vol of every product, start levels |
| `test_sim.py` | tests (`python round4/sim/test_sim.py`; `--demo` also compares with the organisers' demo, +70 s) |
| `tiny_bot.py` | reference bot: exchange price +- edge, optional flatten-everything |

```bash
python round4/sim/test_sim.py [--demo]
python round4/sim/points.py BOT[:{json params}] [BOT ...] --pop competitive,volwar --mode synthetic,holdout --limits abs --rounds 3 --sessions 30
python round4/arena/arena.py BOT [BOT ...]            # same engine, leaderboard over all cells (round4/arena/README.md)
python round4/sim/fit_prices.py                       # refit synth_params.json
```

```python
from round4.sim import r4sim as S, points as P
res = S.run_session([("me", "round4/strategies/x.py", {}), ] + P.population("competitive", n=22),
                    seed=1, source="synth", limit_mode="abs", customers="default", intervals=10)
res["dealers"]["me"]   # pnl, fees, penalties, cust_trades, cust_notional, edge_fair, by_type{smart,dumb,normal}, final_pos, rejects, stopped...
```

`run_session` options: `source` synth|replay, `start_row` (replay), `intervals` (default 10), `customers` clean|default|strong or a model object,
`limit_mode` abs|vol, `vol_mult`, `gap_mult` (synth stress), `rand` draw|mean, `detail` False|True|"all", `time_limit`.
Same seed => same prices, RFQs and rand draws whichever bots play. Bots are called as in `rfq/runner.py` (a candidate gets `quote` + `hedge` after
every price update, `on_market` / `on_fill(fill, portfolio, exchange)` / `on_customer_result` at the interval boundary; the organisers' `Exchange`
handle works in `on_market` / `on_fill`; a bot that raises or takes > 1 s is withdrawn). Rivals quote once per interval, on the last price update
before matching (equivalent for matching, since quotes are replaced).

## What is modelled

- **Settlement.** P001-P030 last price. P031-P200: the rule evaluated in file order on the settled prices of its legs; every `rand(lo, hi)` is
  drawn uniformly once per session per rule, so chained rules share the draw (P034 = 2*P031 carries 2x P031's draw). 30 rules have a rand term;
  P132's is rand(-776, 777).
- **Exchange price of a formula product** = formula on the legs' exchange prices with rand at its *mean* + AR(1) gap (phi 0.93, per-product
  innovation sd fitted, starts at 0 like the data). It never reveals the draw: settlement differs from `formula_fair` by the rand part
  (sd 450 for P132, 2.9 for P031). Test: `test_rand_draws`. The gap mean in the data is 0.003 +- 0.03 against this definition.
- **synth** prices: P001-P030 independent driftless random walks (data: cross-correlation 0.000 +- 0.018, variance ratio 1.1), per-product tick sd
  from the data (median per-interval vol of a base product 1.08 dollars; of a formula product 3.1; max 61), start levels from a random data row.
- **replay**: window of `r4_data.csv` (start row rounded to a multiple of 10) + the history's own RFQs of that window (50 per interval), fresh rand.
- **Customers** (synth): 50 RFQs per interval, ids with the history's shares, sizes 2/4/10, products from the history's empirical frequencies
  (nearly uniform), side 50/50. Hidden limit offset U(0.05, 0.25) as `r4_exchange.py`; `limit_mode="abs"` = price units (default, mirrors the
  organisers), `"vol"` = that fraction of the product's per-interval vol. **Types** from `CUSTOMER_TYPES`: after a smart (dumb) customer's RFQ,
  filled or not, the fair value of the RFQ product ramps with (against) the RFQ side by `impact x per-interval fair sd` over 30 ticks, spread over the
  legs by variance share, from the second tick of the interval. `default` impact 0.08 (calibrated: the signed fair move after smart RFQs in the
  history is +0.03..+0.05 tick-sd per sqrt(tick) at 10-50 ticks, t 1.7-2.8; dumb the mirror image), `strong` 0.30, `clean` 0.
- **Engine semantics** (all from the organisers' engine): exchange trades fill at the current exchange price, fee per unit; trades that would go
  further past the *during* limit are rejected (`POSITION_LIMIT`); customer fills may exceed either limit; penalties charged at every interval
  boundary before matching (during limits) and at settlement (end limits); PnL = cash + positions at settlement prices - 100,000.
- **Rivals.** `RivalDealer(ref, lo, hi, skew, hedge_frac, order_bonus, smart_extra, dumb_extra, base_cap, side_income)`; edges in units of the
  product's per-interval vol (rival scale = the vol, clipped to [0.3, 1.5] dollars in `abs` mode). `side_income = (mean, sd)` is added to a rival's
  PnL in the points evaluation only (arbs/trend books we do not simulate); ~85% of rivals have one (`--income`, default 200/session, sets the PnL
  ranking only), so ~20 of 22 are eligible as in R1-R3 (22 of 23 were PnL-positive each round).

## Checked against the organisers' demo

`python round4/sim/test_sim.py --demo` runs `tiny_bot.py` through `r4/r4_demo.py` (local `rfq/` cannot parse `rand()`, so the demo gets a rules
file with every rand replaced by its mean; the simulator runs `rand="mean"`): replay window 0, seed 42, 6 intervals, 294 customer trades:
PnL -14028.1445 = -14028.1445 (no hedging, 14,173.60 of penalties) and 343.3498 = 343.3498 (flatten every tick, 261 exchange trades, fees 52.16).
This also pins the final window to 3 price updates after the last match (5 s interval, 2 s window).

## Assumptions and open questions (also listed in `round4/experiments_log.md`)

1. **Hidden limit scale.** The kit uses 0.05-0.25 *price units* whatever the product (prices run 20 to 17,000, per-interval vol 0.4 to 61). In
   `abs` mode a quote must then be within ~0.25 of the *exchange* price to win: formula-priced quotes lose on formula products (gap sd 0.4, up to
   12 for P132), and almost nobody wins the expensive products. If the live limit scales with price or vol, use `--limits vol`. Run both.
2. **Smart/dumb magnitude** is a modest calibrated guess; `strong` is 4x. It is the only place customer types enter.
3. **Rival populations and their side books** are assumptions; the real field's PnL scale in R4 is unknown. Rivals are RFQ-pricing bots only.
4. Gaussian tick returns (no fat tails), independent legs, constant vol; no overnight jumps.
5. Number of intervals per session in the real R4 is not stated (default 10, as R3); `--intervals` changes it.
