# Rival-impact-aware fair value (agent "impact", R8)

Direction: remove the rivals' exchange impact from the screens before the fair fit, instead of over-weighting the
fair-vs-screen gap (`gap_w` 1.5). Bot: `impact_bot.py` (= `round8/final_submission/3089_round8.py` + the switch
`rival_track`; off = the baseline, verified bit-identical for all 23 bots, `b0_equiv.*`).

(work in progress; sections are filled as results arrive)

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
