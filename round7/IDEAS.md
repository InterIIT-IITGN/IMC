# Round 7 ideas to test (hand-off list)

Each idea below is self-contained: hypothesis, what to change, the exact command, the number to read, and what counts as a
result. Run them one at a time, paste the printed table into `experiments_log.md` as E10, E11, ... with one line of
conclusion, and leave the decision to the full analysis. Ideas marked **[code]** need a small edit to
`round7/strategies/_body_core.py` (then `python round7/strategies/build.py`, no `--sync`, or the edit is overwritten).

## Rules for whoever runs these

1. **Paired runs only.** Every comparison is one `grid.py --list '[{}, {...}]'` call (same seeds), the first entry `{}` = the
   current final. Read the `diff` and `dse` columns; a change is real only if |diff| > 2 x dse.
2. **Synthetic for testing, replay for confirming.** If a change wins on synthetic, re-run it with
   `--source replay --intervals 289 --sessions 6` before calling it a result. Never tune on the replay.
3. **Do not edit** `round7/final_submission/3089_round7.py` or `round7/strategies/kalp_r7_final.py`. Test on
   `round7/strategies/kalp_r7_port.py` (same settings) by passing parameters.
4. Default test size: `--sessions 16 --intervals 200 --seed 7100` (about 6 minutes per 6 configurations on 12 cores). Use
   `--workers 11` when nothing else is running.
5. Record every run, good or bad, with its numbers. Do not commit.

Base command (all ideas use variations of it):
```bash
python -m round6.sim.grid round7/strategies/kalp_r7_port.py --round r7 --list '[{}, {"PARAM": VALUE}]' --sessions 16 --intervals 200 --seed 7100 --workers 11 --out round7/results/gN_name.csv
```

## A. Signal and learning (parameters only)

**A1. Roster prior strength.** The live sessions use the same 12 customer ids as the history, so the roster prior could be
trusted more (or less, if the accuracies drift). Expect: little change; a win for a stronger prior would mean the online
learner adds noise.
```bash
--list '[{}, {"prior_strength":200.0}, {"prior_strength":1500.0}, {"prior_strength":5000.0}, {"learn":false}]'
```
Read: pnl diff. Also run with `--opts '{"acc_mult":0.5}'` to see which setting degrades best when live customers are less
informed than the history.

**A2. Borderline customer UA9J (0.519, z 2.3).** Is it worth treating as smart? Pass a roster with UA9J at 0.5 and at 0.53.
```bash
--list '[{}, {"roster":{"VE4H":0.561,"XC0Y":0.541,"YW1W":0.536,"UA9J":0.5,"FO6W":0.504,"OY0D":0.501,"TC6O":0.494,"UK4Z":0.494,"LG9T":0.492,"GN9K":0.457,"VS9Y":0.446,"GW3U":0.435}}]'
```
Then the same on `--source replay` (the replay has the real UA9J). Read: pnl diff and the `neut` fills column.

**A3. Profile shape.** The signal peaks at exactly 4 intervals; the prior is flat over the horizon. Test fewer lags and a
stronger/weaker profile prior.
```bash
--list '[{}, {"profile_lags":6}, {"profile_lags":8}, {"profile_prior":10.0}, {"profile_prior":100.0}]'
```

**A4. Signal gate speed.** The gate opens on a t-statistic of realised returns. Faster opening = more alpha early in a
session; slower = safer when customers are uninformed. Run both scenarios.
```bash
--list '[{}, {"gate_from":8,"gate_w":1.0}, {"gate_from":25,"gate_w":2.5}, {"gate_from":null}]'
```
and the same list with `--opts '{"acc_mult":0.0}'` (uninformed customers: the base is about 0; the winner is the one that
loses least there while gaining most in the normal run).

**A5. Alpha scale.** Is the expected move used at full size? `alpha_scale` 0.7 / 1.3 and `w_alpha` 0.8 / 1.2.
```bash
--list '[{}, {"alpha_scale":0.7}, {"alpha_scale":1.3}, {"w_alpha":0.8}, {"w_alpha":1.2}]'
```

## B. Points: orders and volume (parameters only)

**B1. Order bonus vs volume bonus separately.** E8 moved both together. Orders points count fills, volume points count
notional; the two bonuses buy different things.
```bash
--list '[{}, {"order_bonus":8.0,"vol_bonus_bps":4.0}, {"order_bonus":4.0,"vol_bonus_bps":8.0}, {"order_bonus":10.0,"vol_bonus_bps":3.0}, {"order_bonus":3.0,"vol_bonus_bps":10.0}]'
```
Read: pnl diff, fills, notional. Report all three; the trade-off is decided later with the points model.

**B2. Flow-share controller in a crowd.** Solo it is inert (E8). In a crowd it sets how hard we chase flow.
```bash
python -m round6.sim.arena_pair --round r7 --crowd mixed6 --cands '{"base": ["round7/strategies/kalp_r7_port.py", {}], "s10": ["round7/strategies/kalp_r7_port.py", {"share_target":0.10}], "s25": ["round7/strategies/kalp_r7_port.py", {"share_target":0.25}], "boost8": ["round7/strategies/kalp_r7_port.py", {"share_target":0.25,"boost_max":8.0}]}' --sessions 8 --intervals 100 --seed 7300 --order last --workers 11 --out round7/results/arena_share.json
```
Read: pnl, fills, notional of each candidate (the crowd is the same for all).

**B3. Size-dependent pricing.** Informed customers' edge is weakest on size 10 in R7 (EDA: q10 edge 0.034 vs q4 0.049).
Does a bigger bonus on size-10 orders buy notional cheaply? **[code]**: in `quote()`, where `order_bonus` is applied, multiply
it by `self.q10_mult` when `quantity >= 10`; add `q10_mult=1.0` to the constructor. Then
`--list '[{}, {"q10_mult":1.5}, {"q10_mult":2.0}, {"q10_mult":0.5}]'`.

## C. Limits, formula depth, penalties

**C1. Skip the book on the deepest products.** R7 has more depth-4+ products with limit 5 and penalties up to 346 per unit;
their formula book earns little per unit of risk. **[code]**: add `book_max_depth=99` to the constructor and, where the book
targets are built, zero the target for products with `self.depth[p] > self.book_max_depth`. Then
`--list '[{}, {"book_max_depth":3}, {"book_max_depth":4}, {"book_max_depth":5}]'`. Read: pnl, impact, fees, pen.

**C2. End-of-session behaviour.** Settlement is at fair one interval after the close; the final windows matter.
```bash
--list '[{}, {"end_intervals":3}, {"end_intervals":10}, {"end_frac":0.7}, {"end_frac":1.0}]' --intervals 100
```
(100 intervals so the end is a larger share of the run; also check `pen_e` and `pen_i`.)

**C3. Capacity in the crowd.** The crowd arena showed 37 of interval penalties per session (E6) from hedges arriving after the
checkpoint. Does a lower `cap_frac` or `hedge_frac` remove them without costing PnL?
```bash
python -m round6.sim.arena_pair --round r7 --crowd mixed6 --cands '{"base": ["round7/strategies/kalp_r7_port.py", {}], "cap90": ["round7/strategies/kalp_r7_port.py", {"cap_frac":0.9}], "hf95": ["round7/strategies/kalp_r7_port.py", {"hedge_frac":0.95}]}' --sessions 8 --intervals 100 --seed 7300 --order last --workers 11
```
Read: `pen` and `pnl` columns.

## D. Hidden-setting robustness (sim options, bot unchanged)

Each run is the base bot under a different hidden setting; the question is only "does it stay clearly positive?".
```bash
python -m round6.sim.run round7/strategies/kalp_r7_port.py --round r7 --sessions 8 --intervals 200 --seed 7400 --workers 11 --opts 'OPTS'
```
with OPTS one of:
- `{"cap_mult":0.5}` and `{"cap_mult":2.0}` (impact cap half / double)
- `{"hl_sigma":0.8}` (more random half-lives), `{"damping":0.05}` (legs move formula products more)
- `{"limit_bps":[1,10]}` and `{"limit_bps":[5,40]}` (customers tighter / looser than the demo's 3-25 bps)
- `{"n_events":30,"event_mean":[1.0,3.0]}` (many large events) and `{"event_informed":false}`
- `{"vol_mult":1.5}` and `{"vol_mult":0.7}`
- `{"rfq_mode":"max"}` (280 RFQs every interval) with `--opts '{"rfq_mode":"max","time_calls":true}'`: read `max call` ms
  at the bottom (must stay well under 1000 ms; live is slower than this machine)
- `{"latency":0.3,"stale":0.2}` and `{"latency":0.6,"stale":0.3}` (hedge batches late / rejected as STALE_PRICE)

Report one table: scenario, pnl, se, p(loss), pen total, breaches, max call.

**D1. Events: bot settings under many events.** With `--opts '{"n_events":30,"event_mean":[1.0,3.0]}'`:
```bash
--list '[{}, {"event_scale":0.5}, {"event_scale":0.0}, {"event_pad":1}, {"event_mode":"informed"}]'
```

## E. Fade and crowd (arena runs)

**E1. Fade margin and strength against racers.**
```bash
python -m round6.sim.arena_pair --round r7 --crowd racers6 --cands '{"base": ["round7/strategies/kalp_r7_port.py", {}], "m10": ["round7/strategies/kalp_r7_port.py", {"fade_margin_bps":10.0}], "k1": ["round7/strategies/kalp_r7_port.py", {"fade_k":1.0}], "k025": ["round7/strategies/kalp_r7_port.py", {"fade_k":0.25}]}' --sessions 8 --intervals 100 --seed 7300 --order last --workers 11
```
Repeat with `--crowd hedgers6` (quiet rivals: the fade should be harmless there) and `--order random`.

**E2. Clone crowd.** 6 copies of our own final in one arena (`run.py --shared`): the R6 result was that everyone still earns.
```bash
python -m round6.sim.run round7/strategies/kalp_r7_port.py round7/strategies/kalp_r7_port.py round7/strategies/kalp_r7_port.py round7/strategies/kalp_r7_port.py round7/strategies/kalp_r7_port.py round7/strategies/kalp_r7_port.py --round r7 --shared --sessions 6 --intervals 150 --seed 7600 --workers 6
```
Read: every bot's pnl (they should be similar and positive) and `pen`.

## F. Data questions (EDA scripts, no bot)

**F1. Per-customer horizon.** Does every informed customer peak at 4 intervals? Run
`python round7/analysis/compare_r6_r7.py customers` and read the R7 table: for VE4H, XC0Y, YW1W, GW3U, VS9Y, GN9K, which
`h` column is furthest from 0.5? Report the six numbers.

**F2. Activity around events.** Do customers send more RFQs, or more one-sided RFQs, on the event product inside its window?
Write a 30-line pandas script: for each row of `r7/r7_events.csv`, count RFQs on `product_id` in intervals
`[first_interval, last_interval]` vs the same product in the 10 intervals before, and the BUY share in each. Report the table.

**F3. Size by customer type.** Do smart customers use size 10 more or less often than neutral ones? One `groupby` on
`r7_rfqs.csv` (`customer_id`, `quantity`). If smart customers favour a size, that size deserves a wider margin.

**F4. RFQ count vs returns.** Is the number of RFQs in an interval related to the size of the next move (a volatility
proxy)? Correlate the count per interval with the mean |5-interval return| of the independent legs. Expected: no relation.

## What to hand back

For each idea: the command run, the printed table (pasted), and one sentence: "better / worse / tie, by how much, se".
Flag anything with |diff| > 2 x dse or any run with errors, penalties > 100, breaches > 0 or `max call` > 300 ms.
