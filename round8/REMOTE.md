# Round 8 on the Linux machine (over SSH)

Stage 1 of the tuning ran on the Windows machine and its results are committed (`round8/results/tune/sweep.json`,
`sweep_cands.json`, `sweep_report.md`). Everything below continues from there on the Linux machine, from the repository root.

## 0. Setup (once)

```
git clone https://github.com/InterIIT-IITGN/IMC.git && cd IMC && git checkout kalp_r8      # later: git pull
bash round8/backtest/remote/setup_linux.sh native    # .venv-bt: Python 3.12.13, numpy 2.3.5, websockets 16.0, pandas, pytest
bash round8/backtest/remote/setup_linux.sh docker    # the backtester's Docker image (if Docker is there)
source .venv-bt/bin/activate
```

Long jobs: start them with `nohup ... > LOG 2>&1 &` (or inside `tmux`). Every stage below resumes if it is started again.

## 1. Tuning (removed)

The fast-simulator tuning (tune8.py) was deleted on 2026-11-26: see `round8/TESTING.md`. Tune in the real-time backtester.

## 2. Pre-flight every bot that might be submitted (live numpy)

```
for f in round8/strategies/*_r8_tuned.py round8/strategies/*_r8.py; do
  python r8/r8_demo.py --bot "$f" --check-only | tail -2; done
python r8/r8_demo.py --bot FILE --rfq-mode max      # timing at 320 RFQs per interval
```

## 3. Real-time 23-bot backtests (the decisive test; see round8/backtest/README.md)

```
python round8/fields/make_bt_field.py round8/fields/bt_v3.json \
  'bhavay=round8/strategies/bhavay_r8.py' 'bhavay_t=round8/strategies/bhavay_r8_tuned.py' \
  'harsh=round8/strategies/harsh_r8.py'   'harsh_t=round8/strategies/harsh_r8_tuned.py' \
  'akshit=round8/strategies/akshit_r8.py' 'akshit_t=round8/strategies/akshit_r8_tuned.py' \
  'sayeed_t=round8/strategies/sayeed_r8_tuned.py'
nohup python3 round8/backtest/backtest.py run --field round8/fields/bt_v3.json --sessions 20 --parallel P \
      --out round8/results/bt_v3 > round8/results/bt_v3.log 2>&1 &      # P <= (cores - 2) / 6
python3 round8/backtest/backtest.py report --out round8/results/bt_v3 --us bhavay_t
python3 round8/backtest/race_stats.py round8/results/bt_v3
```

Also queued: `round8/fields/bt_v2.json` (E8: Bhavay and Harsh with the rebook off, Akshit without its t-gate), 6+ sessions.

- **Sessions needed.** A session's PnL se is ~30-40k. Telling two bots 10k apart takes ~20+ sessions; points rankings need fewer
  sessions when the flow gap is large.
- **Health check.** The `report` health table shows reaction latency, late messages, stops and halts. Its CPU line ("throttled
  in x %") with `--parallel` > 1 should stay close to a `--parallel 1` run.

## 4. Record

Add each result table to `round8/experiments_log.md` (E8, E9, ...) and commit it with the small JSON summaries. The
per-session backtest folders `round8/results/bt*/` are git-ignored; keep them on the machine.
