# Rival-impact-aware fair value (agent "impact", R8)

Direction: remove the rivals' exchange impact from the screens before the fair fit, instead of over-weighting the
fair-vs-screen gap (`gap_w` 1.5). Bot: `impact_bot.py` (= `round8/final_submission/3089_round8.py` + the switch
`rival_track`; off = the baseline, verified bit-identical for all 23 bots, `b0_equiv.*`).

## Summary (details and every number below)

1. **Sim vs live at the open.** Live, every dealer's `on_market()` gets the market event, i.e. the boundary prices; all
   book batches reach the exchange afterwards and execute in arrival order, each walking the prices the earlier ones
   left. In arena8 (engine6), seat j's `on_market()` already sees the book trades of seats 1..j-1. So arena8 lets late
   seats size on pushed screens they cannot see live. `bench_x.py` + `"live_open": true` replays the same sessions with
   the live semantics (without the option it is arena8, bit for bit).
2. **The baseline's fair absorbs ~2/3 of the rivals' outstanding impact** (signal-aligned: every screen-priced book
   pushes the same way), so its book over-estimates its edge along the signal; `gap_w` 1.5 corrects only part of it.
   With the live open this costs a lot: the baseline's exchange impact cost doubles (278-425k a session at seats 5-23
   vs 124-181k in arena8) and its PnL falls (4 sessions: -42k, se 20k; -42k instead of +51k at seat 14).
3. **`rival_track`**: between clock moves, any screen change is impact; ours is known from the acks, the rest is the
   rivals'. Tracked per product, decayed, removed before the fit. With the live open it sees nearly all of the rivals'
   impact (slope 0.95 vs truth, zero misclassified updates), cuts the fair error by 2/3 and the book's gap bias to ~0.
   In arena8 it can see little (the impact of the seats ahead of us arrives merged with a clock move).
4. **Result, live open, balanced seats (6 x 300): `rival_track` + `gap_split` +121.8k a session (se 27.6k), 6/6 ahead,
   every seat; fills x2.3; 1st on PnL, volume and orders (5,000 points vs 4,178).** arena8 default: section 5b.
5. A better fair is not free: the oracle (true fair in the gap) makes the book better but its fade inventories push
   the flow controller into over-spending (arena8: -42k). Part of that coupling is the sim's PnL mark for the flow
   budget (the bot's own fair; live it is the exchange's mark at the impacted screen).

## 1. What a dealer sees between rows

### Live (`rfq/engine.py`, `rfq/exchange.py`, `rfq/runner.py`)

- **Clock moves.** `ExchangeServer.step_clock`: a tick every `interval_seconds / 10` = 0.5 s (`Engine.tick()`:
  `step_prices` = fair random-walk step + every impact decayed by 0.5 s; `new_version(clock_move=True)`; a `prices`
  broadcast), and the interval boundary at `closes_at` (`Engine.advance()`: match, interval checkpoint, `step_prices`
  (+ price events), `new_version`, then a `market` broadcast, the fills, `customer_results`, portfolios).
- **Impact updates.** Each accepted `trades` action (a batch) executes its trades in order (walk the book from the
  current outstanding impact, capped), then ONE `impact_update()`: `new_version(clock_move=False)` and a `prices`
  broadcast to every dealer, then the trader's portfolio and ack (executions carry the published `price_before` /
  `price_after`). Impact never decays between ticks (`decay()` runs only inside `step_prices`).
- A `prices` message carries only `interval_id`, `price_version`, `prices`. The exchange knows which versions are
  impact-only (staleness counts clock moves only) but does not say so. Wall clock: `closes_at` (epoch seconds of the
  interval's end) and `interval_seconds` stay in the runner's market between market events.
- **Runner.** A `market` event -> `on_market()` with that event's prices (the boundary prices), then `quote()` (our first
  call of an interval returns `{}`), then fills / results / portfolio -> `hedge()`. A `prices` event -> `quote()` (if
  RFQs) + `hedge()`, unless newer prices are already waiting (then the callback is skipped and only the prices are
  recorded; the next callback sees the merged change). `hedge()` is deferred while our own trades are in flight. Our own
  batch's `prices` broadcast arrives BEFORE our ack, so one `quote()` can see our new impact before `on_ack()`.
- **So, live:** every dealer's `on_market()` decides on the same boundary prices; every book batch (ours and the
  rivals') then reaches us as an impact-only `prices` update, in the first tick slot (0-0.5 s after the boundary);
  rows 1-9 carry only hedges / fades.

### Simulator (`round6/sim/engine6.py` as arena8 runs it: `version_on_trade=True`, `quote_every="last"`, broadcast on)

- Each row: `book.step()` (each trade's impact x 0.5^(0.5 s / its half-life), cross-impact pool too) + a new fair
  row, `price_version` + 1. Every executed exchange trade: `price_version` + 1 (no other change to the version).
- Row r0 (interval open): `on_market()` of each dealer in seat order, **its trades executed (and acked) before the next
  dealer's `on_market()`** -> seat j sees the book trades of seats 1..j-1, merged with the row step in one update. Then,
  per dealer: last match's results, `quote()`, `hedge()` (collected). Phase B: the collected hedge batches execute in
  seat order; after each, every other dealer not in flight gets `hedge()` (an impact-only view).
- Rows r0+1..r0+9: row step, `hedge()` per dealer (and `quote()` on row 9), phase B as above.
- Our callbacks therefore see: `on_market` = clock move + earlier seats' book trades (inseparable); the first callback
  after it (r0 `quote`/`hedge`) = impact only (our trades + later seats'); phase-B `hedge`s = impact only; the first
  callback of every later row = clock only.
- The sim market has no `closes_at`: the bot decays its own impact by price versions (`ticks_per_version` = 10 /
  versions per interval, so trade versions count as clock time; the decay is front-loaded at the open but sums to 5 s
  per interval). `arena8`'s `FakeClock` is never installed in the bots (`round6.sim.run.load_dealer` does not register
  the module in `sys.modules`), so `time.time()` in a sim bot is the wall clock.
- **Sim vs live at the open:** in the sim, seat j's `on_market()` already sees seats 1..j-1's book trades in its
  screens; live it sees the boundary prices and those trades only move its execution price (checked against its limit).
  `bench_x.py` has an opt-in `"live_open": true` (opts) that wraps every dealer so its `on_market()` gets the prices and
  version the first dealer saw (the boundary); execution stays sequential at the pushed prices, as live. Without the
  option `bench_x` reproduces arena8 bit for bit (`b0x_equiv` vs `b0_equiv`, all 23 bots).
- **Sim vs live, the flow budget's PnL:** live, `portfolio["pnl"]` is the exchange's mark at the published (impacted)
  screen prices (`Engine.portfolio`); the sim's portfolio has no `pnl`, so the bot marks at its own fair estimate
  (`cash + pos @ fair`). The flow budget (`loss_frac x pnl`) therefore reacts differently to impact live: a position
  with the pushes (the baseline's book) is marked higher live, a position against them (a fader) lower. Not changed in
  `live_open` (a further fidelity fix to consider).

## 2. The feature (`impact_bot.py`, all behind constructor switches; defaults = the baseline)

| switch | default | what it does |
| --- | --- | --- |
| `rival_track` | False | `_observe()` on every callback that carries prices (`on_market`, `quote`, `hedge`): an update with no clock move is impact only; its change minus our own impact (from the acks since the last observation) is added to `Rv` (rivals' outstanding log impact per product). At a clock move `Rv` decays by the elapsed time (live: wall clock; sim: 0.5 s) with each product's `impact_half_life`, and that update's change is not attributed. `_fair` fits `log(screen) - I - rival_w x Rv`. |
| `rival_w` | 1.0 | share of `Rv` removed from the screens |
| `rival_same` | 10 | "no clock move" proof: at least this many independents exactly unchanged (raised automatically when ticks are coarse relative to a tick's move; a clock move leaves ~0.5 of 50 unchanged) |
| `rival_margin` | 0.05 | live slot test: seconds of clock skew tolerated |
| `gap_split` | False | the book's gap term = `-(I + rival_w Rv) + gap_w x (log(fair/S) + I + rival_w Rv)`: impact we know at weight 1, the part the fit leaves unexplained at `gap_w` (baseline: everything at `gap_w`) |

How a clock move is ruled out (any one suffices; otherwise the update counts as a clock move and nothing is attributed):
1. pattern: >= T independents exactly unchanged (a tick moves every fair by ~30 bps, a rounded price ~0.8 bp at ~130
   stays put ~1 % of the time; trading a formula product never moves an independent);
2. live (`closes_at` in the market): the chain of updates since the interval's market is still in tick slot 0
   (`now - (closes_at - interval_seconds)` + calibrated clock offset + margin < 0.5 s): every book batch lands there,
   and one batch can move every independent, so (1) alone would miss them. Offset calibration: a market is processed
   after it was published, so the session minimum of `now - interval start` at markets bounds how far our clock is
   behind the exchange's; markets with an offset beyond one interval (the provisional pre-start deadline) switch the
   rule off for that interval;
3. sim (no `closes_at`): the first update after the interval's market (the engine runs every dealer's book between the
   two, on the same row).
While our own batch is unacknowledged nothing is attributed (live, our batch's `prices` broadcast precedes the ack).
Because our impact is subtracted as the acks report it, (our + rivals') absorbs the whole change of an impact-only
update: the fit's input does not move between clock moves, whatever the split (in the sim our `I` counts q/k even when
the impact cap binds; `Rv` then carries the correction).

Tests: `b0_equiv` (switch off and `rival_w` 0 = baseline, all 23 bots bit-identical); `test_live_path.py` (live path
with a fake clock: in-flight skip, attribution after the ack, tick decay, pattern test, merged tick + trade not
attributed, slot-0 chain, margin, clock 0.3 s behind, provisional deadline); `diag.py` (classification against the
true row in the sim: 2,440 impact-only calls, 0 wrong, 5 conservative misses in 60 intervals).

## 3. Diagnostics: how wrong is the fair, and can the tracker see why? (`diag.py`, 60 intervals, seed 60000)

At every `on_market` of ours: true outstanding impact T = log(screen / true fair); the bot's fit vs a shadow fit with
the tracked `Rv` removed (same screens, same starting legs; with `rival_w` 0 the bot trades as the baseline).
"Signed by move" = mean of x sign(expected move of the product): a positive gap error means the book over-estimates its
edge in the signal direction.

| | arena8, seat 12 | arena8, seat 20 | live-open, seat 12 | live-open, seat 20 |
| --- | ---: | ---: | ---: | ---: |
| tracker classification (impact-only calls / wrong) | 2,440 / 0 | 2,476 / 0 | 3,201 / 0 | 3,181 / 0 |
| T, independents: rms (signed by move) | 54.7 (+42.4) | 53.8 (+40.6) | 50.5 (+24.9) | 50.4 (+25.6) |
| baseline fit absorbs (slope of fair error on true rival impact, indep / formula) | 0.68 / 0.79 | 0.75 / 0.83 | 0.63 / 0.67 | 0.62 / 0.68 |
| tracked Rv vs true rival impact: slope (corr), indep | 0.11 (0.16) | 0.07 (0.10) | **0.94 (0.87)** | **0.95 (0.89)** |
| fair error rms, indep: baseline -> tracker | 41.4 -> 41.3 | 43.8 -> 45.3 | **37.1 -> 13.5** | **36.7 -> 12.0** |
| fair error rms, formula: baseline -> tracker | 31.0 -> 29.7 | 33.8 -> 34.0 | **27.4 -> 6.5** | **27.4 -> 6.5** |
| book gap error, indep, rms (signed): baseline (gap_w 1.5) | 38.4 (+23.0) | | 35.4 (+10.3) | 35.1 (+10.0) |
| ... tracker, gap_w 1.0 | 41.3 (+31.0) | | **13.5 (-1.0)** | **12.0 (-0.8)** |
| ... tracker, gap_split 1.5 | 36.8 (+24.3) | | **14.0 (-1.2)** | **12.2 (-1.2)** |

- **The fair absorbs ~2/3 of the rivals' impact**, and that impact is strongly signal-aligned (every screen-priced book
  pushes the same way), so the baseline's book over-estimates its edge along the signal (+10 to +23 bps) even with
  `gap_w` 1.5.
- **In arena8 the tracker cannot see it**: the impact at our `on_market` is dominated by the seats ahead of us, whose
  book trades the engine executes between the row step and our `on_market`, i.e. merged with a clock move. What it can
  see (later seats, whose lots mostly hit the impact cap, plus phase-B fades, plus the cap correction of our own `I`)
  is small and net against the signal.
- **With the live open, it sees nearly all of it** (slope 0.94-1.01), the fair error falls by 2/3 (formulas by 3/4) and
  the gap bias disappears.

## 4. The oracle: is a better fair worth anything? (`x1_oracle`, arena8 default, 3 x 300, seats 14 / 5 / 19)

`oracle_bot.py` (diagnostic only: reads the simulator's true fair through `bench_x`) puts the TRUE fair in the book's
gap term (`gap_w` 1). It is not a ceiling the bot can simply collect:

| | PnL | book (inventory - impact) | exchange impact cost | flow edge vs fair | fees | fills | points (ranks PnL/vol/ord) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| baseline | 86.5k | 145k | 159k | -31k | 26k | 2,788 | 4,168 (3/3/3) |
| oracle gap, gap_w 1 | 44.8k (-41.7k; 1 of 3 ahead) | 184k | -369k | -101k | 38k | 6,705 | 4,206 (5/1/1) |

With the exact gap the book fades the rivals' pushes (trades 369k better than fair, gives back 269k on inventory) and
makes more (+39k), but its fade inventories drive the flow side (fills x2.4, flow cost -70k, fees +11k): the bot is
tuned as a system around its biased fair. Part of that coupling is the sim's PnL mark (the flow budget scales with
`cash + pos @ our fair`; a fader marked at a cleaner fair looks richer than it is; live marks at the screen, section 1).
In points the oracle ties (+38): it loses the PnL rank and wins volume and orders.

## 5. Results

### 5a. Live open (`bench_x` with `"live_open": true`), session order, balanced seats, r8train, 6 x 300 (`x2_live`)

| variant | PnL | vs baseline (se) | ahead | fills | notional | exch. impact | points (ranks PnL/vol/ord, 0 = 1st) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| baseline | 109.2k | | | 3,664 | 15.5M | 303k | 4,178 (3, 1, 1) |
| **trk_split** (`rival_track`, `gap_split`) | **230.9k** | **+121.8k (27.6k)** | **6/6** | 8,318 | 26.9M | -19k | **5,000 (0, 0, 0)** |

| seed (seat) | baseline | trk_split | diff | book: base -> trk | impact: base -> trk | flow edge: base -> trk | fills |
| --- | ---: | ---: | ---: | --- | --- | --- | --- |
| 60000 (14) | -42.1k | 197.2k | +239.4k | 12k -> 287k | 421k -> 8k | -21k -> -49k | 1,511 -> 8,377 |
| 60001 (5) | 78.3k | 235.5k | +157.3k | 147k -> 337k | 364k -> 35k | -35k -> -57k | 2,895 -> 8,343 |
| 60002 (19) | 49.6k | 139.0k | +89.5k | 116k -> 199k | 278k -> -75k | -43k -> -28k | 2,635 -> 6,753 |
| 60003 (23) | 94.2k | 154.0k | +59.8k | 180k -> 240k | 366k -> 105k | -61k -> -57k | 3,185 -> 6,864 |
| 60004 (10) | 54.2k | 170.6k | +116.4k | 124k -> 249k | 425k -> 97k | -39k -> -41k | 2,336 -> 6,610 |
| 60005 (1) | 421.0k | 489.3k | +68.3k | 594k -> 716k | -33k -> -281k | -119k -> -160k | 9,420 -> 12,961 |

With the live open, every dealer sizes its book on the boundary screens; those carry the decayed pushes of all
earlier intervals, which the baseline's fit has two-thirds absorbed. So it over-buys along the signal into screens
that are about to revert, and then executes behind the seats ahead of it: its exchange impact cost is 278-425k a
session at seats 5-23 (arena8: 124-181k). The tracker has seen every one of those pushes arrive (section 3: slope
0.95) and removes them, so the gap is right at the boundary: the book stops paying for them (impact -75k to +105k)
and keeps its inventory gains.

## How to run

```bash
# the protocol bench (arena8 default open); variants take the `ours` slot
nice -n 5 .venv-r4/bin/python -m round8.arena8 --bench @round8/agents/impact/vars2.json --field r6like --gen r8train \
  --sessions 6 --intervals 300 --seed 60000 --workers 1 --quiet \
  --opts '{"order_mode": "session", "seat_map": {"60000": 14, "60001": 5, "60002": 19, "60003": 23, "60004": 10, "60005": 1}}' \
  --out round8/agents/impact/b1.json
# the same sessions with the live open: bench_x = arena8 + opts "live_open" (bit-identical to arena8 without it)
nice -n 5 .venv-r4/bin/python -m round8.agents.impact.bench_x --bench @round8/agents/impact/vars2.json ... \
  --opts '{"order_mode": "session", "seat_map": {...}, "live_open": true}' --out round8/agents/impact/x2_live.json
python -m round8.pair8 round8/agents/impact/x2_live.json --base x2_live:baseline
# diagnostics: classification vs the true row, fair / gap errors vs the true fair, gate by interval range
nice -n 5 .venv-r4/bin/python -m round8.agents.impact.diag --intervals 60 --seed 60000 --seat 12 [--live-open] \
  --params '{"rival_track": true, "rival_w": 0.0}'     # rival_w 0: the bot trades as the baseline, the tracker watches
.venv-r4/bin/python -m round8.agents.impact.test_live_path   # live code path (closes_at, clock skew) with a fake clock
```

Bench bots are frozen copies (`bots/impact_b1.py`, same md5 as `impact_bot.py` when the benches ran) because a running
bench re-reads the bot file every session. `seed_ck.py` copied the 3 baseline sessions of `x1_oracle` into the `b1`
checkpoint (same sessions; `bench_x` = arena8 checked bit for bit).
