# Rounds 8-9 backtester: the kit's exchange and runner, on the live job's machine

**Round 9 is the default (`--round r9`; pass `--round r8` to resume an R8 run).** R9 fields: `round9/fields/make_live_field.py` (rivals that
quote as deep as the live R7 winners), clearing-edge check `round9/analysis/edge_report.py`, pipeline `round9/backtest/run_own.sh`.

**This is the only testing tool for Rounds 8-9 (`round8/TESTING.md`).** The fast simulator was deleted on 2026-11-26.

Every session is one Linux container that copies the organisers' session job: the kit's exchange (`rfq.exchange`, `rfq.engine`,
`kit/round_kit.py`) and one kit runner per bot (`rfq.runner --isolate`), all on one machine over localhost.

```
python round8/backtest/backtest.py build                                              # docker image, once
python round8/backtest/backtest.py run --field FIELD.json --sessions 20 --out round8/results/bt_NAME
python round8/backtest/backtest.py report --out round8/results/bt_NAME                # any time, also mid-run
python round8/backtest/backtest.py run --field FIELD.json --sessions 1 --intervals 12 --out out/bt_smoke   # ~70 s check
python -m round8.backtest.check_gen                                                    # generated sessions vs the history
```

`FIELD.json` is a list of 23 `{"name": "3089", "file": "round8/strategies/x.py", "params": {}}`. Files must be inside the
repository, which the container mounts read-only. With `--isolate`, as live, a bot can import only the standard library, numpy,
`rfq.sdk` and its own folder. Examples: `field_smoke.json` (our R7 final, the starter and 21 `impact_dealer`s), `field_solo.json`.

## Running on a Linux machine over SSH

```
ssh user@host
git clone https://github.com/InterIIT-IITGN/IMC.git && cd IMC && git checkout kalp_r8      # or git pull
bash round8/backtest/remote/setup_linux.sh docker      # Docker image (preferred), or:  ... setup_linux.sh native
# start detached (survives the SSH session ending); `run` resumes, so the same command continues after a stop
nohup python3 round8/backtest/backtest.py run --field round8/fields/bt_v2.json --sessions 20 --parallel 2 \
      --out round8/results/bt_v2 > round8/results/bt_v2.log 2>&1 &
tail -f round8/results/bt_v2.log                        # progress;  report at any time:
python3 round8/backtest/backtest.py report --out round8/results/bt_v2
python3 round8/backtest/race_stats.py round8/results/bt_v2
```

Without Docker add `--native --python .venv-bt/bin/python`: each session runs under `systemd-run --user --scope -p
CPUQuota=600% -p MemoryMax=16G` (the same quota as `docker --cpus 6`), and every session gets its own port.

- **Parallel sessions:** each takes 6 CPUs. `--parallel k` is faithful only if the machine has at least 6k + 2 cores and nothing
  else runs; the setup script prints the maximum. Check `CPU ... throttled` in the report: a much higher figure than in a
  `--parallel 1` run means the sessions compete.
- **Copy results back:** `rsync -av user@host:IMC/round8/results/bt_v2 round8/results/` (the per-session folders are
  git-ignored; commit only the report tables).
- **Speed matters:** latency and who reaches the exchange first depend on per-core speed. Compare bots within the same machine.
  Don't compare absolute latencies across machines.

## What matches live (organisers' notes, 2026-11-23)

| Live | Backtester |
| --- | --- |
| Exchange, engine, runner | the kit's code, unmodified. `serve.py` subclasses `ExchangeServer` for the two points below only |
| Updates go out in a random order | each broadcast is queued to the dealers in a fresh random order (the kit uses connection order) |
| Results written after the last message reached every bot | results written after the server's drain (changes no PnL) |
| 6 CPUs, 16 GB, no pinning, equal priority, shared by the exchange and 23 bots | `docker run --cpus 6 --memory 16g` (CFS quota, no cpuset), every process in one container |
| Localhost, Linux, Python 3.12.13, numpy 2.3.5, websockets 16.0 | `python:3.12.13-slim` + numpy 2.3.5 + websockets 16.0 (checked at build) |
| numpy/BLAS one thread per bot | `OPENBLAS_NUM_THREADS=1` (also OMP, MKL) for every process |
| 1 s per call, 400 intervals, one session per job | the kit runner's limits (1 s, 0.5 s timer, 200 actions, 500 messages/s); 400 x 5 s in real time; one container per session |
| Bots that fall behind skip old price updates | the kit runner's own skipping |

**Price model (important).** The kit's demo price model (`ReplayPrices`) recomputes all 300 prices from every outstanding
impact after each exchange trade. With ~13 book-trading bots that kept the demo exchange at 98-99 % of one core for the whole
session, and every bot saw 200-1,600 ms of latency (E6). The engine supports incremental re-pricing for "the live Rounds 6-9
price model" (`reprice`), so live does not pay that cost. `fast_prices.FastReplayPrices` is the kit's model with incremental
re-pricing: it produces bit-identical prices, fills and accounts (`test_fast_prices.py` drives two kit engines with the same
random trades, quotes, ticks and advances). It is the default; `BT_PRICE_MODEL=kit` restores the kit's. With it, the same field
in a 40-interval session gives: exchange 74 % of a core, tick lateness p50 32 / p99 114 ms, our reaction ~117 ms, and the
6-CPU quota binds (4.7 CPUs busy, throttled in 58 % of periods). `--profile-exchange` writes `exchange.prof` (cProfile).

**Sessions.** The live exchange generates a fresh session for every job; the kit only replays its 300-interval history.
`gen_session.py` writes one new 400-interval session per seed in the kit's file format, fitted on `r8_data.csv`, and the kit's
`ReplayPrices` / `ReplayCustomers` play it:
- independent legs are Gaussian log walks with each product's own volatility, starting from a random row of the history;
- formula products are their formula times an AR(1) gap fitted per product;
- RFQs: uniform 0-320 per interval; customer, product and size uniform; side right with probability `ROSTER[customer]` about
  the 6-interval fair move.

Impact, damping, caps, random half-lives, customer limits, groups, max risk, halts, events and settlement are the kit's own
code. Events are drawn by the kit's `PriceEvents` on top of the path, so customers do not foresee them (R6 live finding).
`check_gen.py` compares a generated session with the history: volatility, kurtosis, autocorrelation, gap size and persistence,
RFQ rate, the horizon peak (60 rows) and every customer's accuracy all match.

**Hidden settings** are in `hidden_live.py`; override any of them per run with `--hidden '{"LIMIT_BPS": [1, 10]}'`.
- Estimated from the history: the roster, horizon 6, and 9 events per 400 intervals (10-interval windows, means 0.5-1.5 %).
- Not observable, so the demo values are kept: `LIMIT_BPS` 3-25, `DAMPING` 0.01, `IMPACT_CAP` 0.3-1.2 %,
  `HALF_LIFE_SIGMA` 0.4. Test a bot across a range of these.

## Outputs (per session folder `s<seed>/`)

| File | What it holds |
| --- | --- |
| `summary.json` | per dealer: PnL, customer orders and notional, exchange notional, fees, penalties, breaches, halt, late messages (STALE_QUOTE / STALE_PRICE), rejects, slow-call warnings, skipped updates, reaction latency, stops, reconnects. Also: CPU use and throttling, CPU seconds per process (exchange, each runner, each bot worker), peak memory, exchange tick lateness, versions |
| `results.json`, `trades.csv`, `events.csv`, `breaches.csv` | the exchange's own outputs |
| `latency.json`, `logs/<dealer>.log`, `exchange.log`, `truth.json` | latency detail, logs, and the generated session's facts plus the hidden settings |

`report` prints, for every dealer:
- mean PnL (se), customer notional and orders summed over sessions;
- the **PS points** (quadratic, dense rank, 1st = r 0, N = 23, P = 2,500), with a bootstrap over sessions (p5-p95, P(1st));
- the health table.

**Reading the health table.**
- **Reaction latency** is the measure of falling behind: the time from the broadcast of the price version a trade was decided
  on, to that trade's arrival. It covers queueing, transport, the runner and the bot.
- **Skipped updates** are not a slowness measure. Every exchange trade by any dealer is a new price version, broadcast to all,
  so in a crowd every bot skips most versions even when it is fast.

## First measurements (smoke field, 12 intervals)

| | 3089 alone | 23 bots, 6 CPUs | 23 bots, 12 CPUs |
| --- | --- | --- | --- |
| our reaction latency, p50 / p99 | 13 / 22 ms | 65 / 390 ms | |
| CPU busy (average) | 0.08 | 1.05, throttled in 13 % of 100 ms periods | 1.1, no throttling |
| skipped updates (median bot, of 120 ticks) | 0 | 85-120 | 106 |
| exchange tick lateness p50 / p99 | | 7 / 40 ms | |
| exchange CPU | | 9.6 s per 60 s (16 % of a core) | |

Average load is low, but every price version reaches all 23 bots at once, so demand comes in bursts that exceed the 6-CPU
quota inside a 100 ms period. That is why the crowd matters more than the average load.

**Full live-length session (400 intervals, smoke field, 2026-11-23):**
- completed in 2,012 s of wall time, peak memory 2.1 GB, no stops or reconnects;
- CPU busy 0.9 on average, throttled in 4 % of periods; the exchange used 431 CPU-s (21 % of one core);
- exchange tick lateness p50 17 ms, p99 82 ms, worst 0.92 s;
- our bot's reaction latency p50 82 ms, p99 294 ms;
- one `impact_dealer` was halted after its max-risk breaches.

## Known differences from live (use results with these in mind)

1. **CPU model.** This laptop has an i5-12450H (4 performance + 4 efficiency cores, 12 threads) under WSL2. The cluster's cores
   are unknown. Absolute latencies scale with per-core speed; comparisons between bots in the same session hold better.
2. **Memory.** Docker Desktop's VM has 8 GB here (WSL default, half the machine), not 16. `summary.json` records the peak. To
   allow more, set `memory=14GB` under `[wsl2]` in `%UserProfile%\.wslconfig` and restart Docker.
3. **`--parallel` > 1** runs containers side by side on this 12-thread machine; they then compete for CPU. Use 1 for numbers you
   will trust.
4. **Hidden settings** (above) and the **rival field** (you choose the 23 bots) are assumptions. The live price model is a
   generator, not a replay. The engine supports both through the same interface (impact overlay on a fair path), and settlement
   is the formula of the unimpacted path 1 interval after the close in both.
5. **Session count.** A session takes ~35 minutes of real time. 10 sessions are ~6 h, 100 sessions are ~2.5 days serial.
   Averages over few sessions are noisy: read the bootstrap band, not the point estimate.
