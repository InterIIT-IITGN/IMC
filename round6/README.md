# Round 6 (branch `kalp_r6`)

Start with `PLAN.md` (rules, data findings, architecture, plan). Every experiment and its numbers are in
`experiments_log.md`.

## Folder

| Path | What |
| --- | --- |
| `../r6/` | organisers' R6 kit as received (zip of 2026-11-07). **Missing from the zip:** `kit/round_kit.py`, the updated `rfq/` sdk and the new `PARTICIPANTS.md`, so `r6/r6_demo.py` cannot run yet |
| `analysis/` | EDA scripts (`eda_*.py`) and diagnostics (`diag_fair.py`) |
| `sim/` | fast R6 simulator: `kit6.py` (specs, groups, formulas), `market6.py` (synthetic and replay sessions, customers), `engine6.py` (walk-the-book impact with cap and random half-lives, 3-tier limits, breaches and halting, live-like shared ordering), `sdk6.py` (R6 sdk helpers from the note), `run.py`, `grid.py`, `test_sim6.py` |
| `strategies/` | `_body_core.py` (the strategy) + `build.py` (stamps each strategy's defaults into a single-file bot). Bots: `kalp_r6_alpha.py`, `kalp_r6_balanced.py`, `kalp_r6_volume.py`, `kalp_r6_flow.py`, `kalp_r6_core.py` (body defaults), `kalp_r6_v1.py` (first version) |
| `results/` | CSV / JSON outputs of the sweeps |

## Commands

```bash
python -m round6.sim.test_sim6                       # engine checks (all pass)
python round6/strategies/build.py                    # rebuild the bots after editing _body_core.py
python -m round6.sim.run round6/strategies/kalp_r6_balanced.py r6/r6_participant.py --sessions 22 --intervals 400
python -m round6.sim.run BOT1 BOT2 ... --shared --sessions 22 --intervals 200      # same sessions: shared flow + impact
python -m round6.sim.run BOT --source replay --intervals 289                         # real history prices + RFQs
python -m round6.sim.grid round6/strategies/kalp_r6_core.py --grid '{"order_bonus":[0,3,8]}' --sessions 22
#   --field none|naive|tight|informed|fierce|brutal
#   --opts '{"acc_mult":0.5,"horizon":3,"vol_mult":1.3,"cap_mult":0.5,"limit_bps":[1,10],"n_events":30,"rfq_mode":"max","time_calls":true}'
```

## The strategy in one paragraph

Every RFQ is public at the start of its interval, and each customer id has a fixed accuracy on the sign of its product's
fair move over the next **5 intervals** (smart UU9Y / FR3J / CJ2K ≈ 0.54-0.56, dumb CE3M / TJ3G / TN8B ≈ 0.43-0.45, the
other six ≈ 0.5). The bot:

- turns every RFQ into an expected move of the 50 base legs (Gaussian projection through the formulas). Accuracies and the
  horizon profile are learned online, with the history as the prior;
- **quotes customers at fair × (1 + expected move)**, with the margin chosen to beat the observed rival quotes (Kaplan-Meier
  on winning prices) plus a bonus per order / per notional for the points;
- runs a **limit-priced exchange alpha book on every product** at the first row of each interval (target k·(m − fee)/γ inside
  the product and group limits; chunks rejected if the crowd got there first);
- keeps its fair as screen less **all** dealers' estimated impact (price changes without a new price_version are impact;
  expected lognormal-half-life decay);
- never lets a trade leave a product or group beyond max_risk.

## Results (simulated, per session; details in `experiments_log.md`)

| | alpha | balanced | volume | flow-only | starter |
| --- | ---: | ---: | ---: | ---: | ---: |
| solo, 400 int, PnL | 348k | 329k | 299k | 61k | 7k |
| solo, 400 int, fills / notional | 32.8k / 47M | 39.8k / 66M | 44.3k / 82M | 42.0k / 71M | 4.3k / 6M |
| history replay, 289 int, PnL | 251k | 242k | 222k | 56k | 5k |
| shared arena (all of these together), 200 int | 79k | 69k | 27k (p(loss) 0.23) | −3k | 0.5k |

Recommendation so far: **`kalp_r6_balanced.py`**. It is within ~6% of alpha's PnL, with 20% more orders and 40% more
notional, and it is positive in every scenario tested. Volume is attractive only if the field turns out to be naive.
