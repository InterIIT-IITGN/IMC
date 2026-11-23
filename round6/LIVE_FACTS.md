# Round 6: live-session facts (organisers' answers, 2026-11-13) and the full kit

The organisers' updated kit (Drive folder of 2026-11-13) is imported:
- `rfq/` (new engine, runner and sdk);
- `kit/round_kit.py`;
- `r6/r6_events.csv`;
- the new `r6_data.csv`, with the six history events applied;
- `environment.json`.

R5 official results are in `round5/results_official/`.

## Hardware and launch (organisers' answers)

| Question | Answer | What it means for the bot |
| --- | --- | --- |
| Cores | 6 vCPUs (may be hyper-threads), shared cluster, CPU model not fixed; assume a 0.5 overhead (worst case) | about 23 bots on 6 vCPUs: ~0.26 vCPU each, so a 25 ms call can take 100-200 ms |
| Launch | exchange first, then every bot straight away in dealer-ID order (random per session); they all load at once | the 10 s load limit is measured under that load. numpy's import alone takes 2-4 s on a busy machine. The one-off setup now runs inside `Dealer()` (embedded specs), not in the first 1 s callback |
| Start | interval 1 starts when all bots have connected, or after at most 120 s. A late bot joins late; a bot that fails to load does not trade | |
| Tie-breaks | customer ties are random; connection order is used for nothing | |
| Network | the same machine, local websockets, no network hop | |
| Who shares the cores | every team's bot + the exchange (which also logs); no organiser bots | |
| Threads | OMP / OPENBLAS / MKL / NUMEXPR / VECLIB_MAXIMUM_THREADS = 1 | **set them to 1 in local tests too**: multithreaded BLAS made our calls 10x slower on a loaded machine (300 ms vs 23 ms) |
| Update order | updates go to all bots at once, in a new random order every time; replies processed one at a time, in arrival order | |
| Priority | equal priority, no pinning, OS scheduler | |
| Hedge races | won by the time the exchange receives the message; scoring is PnL only; shared CPU and arrival order are part of the challenge | **speed decides who fills first on the same product; late messages are rejected**. It does not help win RFQs: best quote wins, ties random |

## Runner facts (rfq/runner.py, rfq/engine.py)

- **Call order after a match:**
  1. `on_market` (gets an `exchange` handle; its return value may be any action list, including a `trades` action with limit prices);
  2. `on_customer_order` for each RFQ (if defined);
  3. `quote()`;
  4. the fills, then **one `on_customer_result` call per RFQ** (up to 300 IPC round trips);
  5. once the portfolio arrives, `hedge()`, deferred until any in-flight trades are acknowledged.
- **So the row-0 alpha book now goes out from `on_market()` (`early_book=True`)**, before `quote()` and the result callbacks. In a 40-interval demo against our alpha bot, which traded from `hedge()`, the old path reached the exchange first in only 4 of 40 intervals.
- Every exchange trade by any dealer publishes a price update to all bots, which triggers `quote()` + `hedge()`. If newer prices are already waiting, the runner skips the update.
- Staleness:
  - a trade may lag at most 2 clock moves (ticks or boundaries);
  - impact versions are skipped in the lag count.
- Limits:
  - at most 200 actions per callback (a `trades` action is one action, split into 500-item messages);
  - at most 500 actions per second per dealer.
- Events have no convergence: a single permanent jump at the boundary, lognormal size (log-sd 0.5), direction 50/50, published window and mean.
- The interval penalty checkpoint is after the match (Rounds 6-9). Customer fills are never blocked by limits.

## Rule question settled from the data: customers do NOT foresee events

`r6_events.csv` lists six events (A011, A009, A018 twice, A014, A040; mean 0.6-1.5 %; one of −5.5 %). The new history's RFQ
file changed only 4 sides, none tied to the jumps. Two tests:
- 63 RFQs whose 5-interval move changed sign when the jumps were added: their sides agree with the moves **without** the
  jumps (z = −0.93 for "customers foresee the jump").
- Exposure-weighted sides of informed customers in the 5 intervals before each landing, against the jump's sign: combined
  **z = −2.0** (no foresight; if anything the opposite, most likely chance).

So `event_mode="off"`, and `kalp_r6_balanced_hf_ev.py` is not needed.

## Round 5 result (round5/results_official/scoring.csv): what went wrong

- We (3089) finished **18th, with 403.6 points**.
- Mean PnL was 2.07M (PnL points 370.5), but **1 customer order and 11.5k notional in 1,000 sessions** (16.5 + 16.5
  points).
- The flow-heavy teams took 30-40 % of all RFQs. Team 8511 scored 500 orders points with half our PnL.
- 5709 had no customer trades and the top PnL, and scored 1,010.
- At the top, PnL ranks are 1-4 % apart. One PnL rank near the top is worth ~8 % of P (200 points at P = 2,500), about
  as much as two flow ranks (~8 % of P/2 each).
- Lesson: a quote rule that only wins RFQs when rivals are wide gets zero flow points against a field that quotes through
  fair. R6 bots now have a **flow-share controller** (`share_target`): the order and volume bonuses grow until our share
  of all RFQs reaches the target, within a hard flow-loss budget.
