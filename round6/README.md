# Round 6 (branch `kalp_r6`)

Start with `PLAN.md` (rules, data findings, architecture, plan). Every experiment and its numbers are in
`experiments_log.md`.

## Folder

| Path | What |
| --- | --- |
| `../r6/` | organisers' R6 kit as received (zip of 2026-11-07). **Missing from the zip:** `kit/round_kit.py`, the updated `rfq/` sdk and the new `PARTICIPANTS.md`, so `r6/r6_demo.py` cannot run yet |
| `analysis/` | EDA scripts (`eda_*.py`) and diagnostics (`diag_fair.py`) |
| `sim/` | fast R6 simulator: `kit6.py` (specs, groups, formulas), `market6.py` (synthetic and replay sessions, customers), `engine6.py` (walk-the-book impact with cap and random half-lives, 3-tier limits, breaches and halting, live-like shared ordering), `sdk6.py` (R6 sdk helpers from the note), `run.py`, `grid.py`, `test_sim6.py` |
| `strategies/` | `_body_core.py` (the strategy) + `build.py` (stamps each strategy's defaults into a single-file bot). Bots: `kalp_r6_balanced_hf.py` (recommended), `kalp_r6_balanced_hf_ev.py`, `kalp_r6_alpha_hf.py`, `kalp_r6_volume_hf.py`, `kalp_r6_alpha.py`, `kalp_r6_balanced.py`, `kalp_r6_volume.py`, `kalp_r6_flow.py`, `kalp_r6_core.py` (body defaults), `kalp_r6_v1.py` (first version) |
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
| solo, 400 int, informed field: PnL | 352k | 336k | 308k | 61k | 7k |
| fills / notional | 29.9k / 40M | 38.0k / 59M | 43.0k / 77M | 42.0k / 71M | 4.3k / 6M |
| solo, 400 int, fierce field: PnL | 342k | 322k | 300k | | |
| history replay, 289 int: PnL | 252k | 241k | 224k | 56k | 5k |
| shared arena (all together), 200 int | 78k | 64k | 37k | 0.5k | 0.6k |
| arena, versions also move on trades | 78k | 72k | 61k | -19k | 0.6k |

**Final submission (2026-11-13): `final_submission/3089_round6.py` = `strategies/kalp_r6_final.py`.** It is balanced_hf
(alpha-priced customer quotes with order/volume bonuses, hybrid fair, fade of rivals' impact) plus the live-runner work
from the organisers' full kit:
- the row-0 alpha book is sent from `on_market()`;
- `on_ack()` reconciles the book exactly;
- the book is sized for the worst case of pending fills, and caps shrink after breaches;
- the one-off setup runs in `Dealer()`;
- `quote()` is vectorised;
- a flow-share controller targets 15 % of RFQs inside a flow-loss budget.

Real-runner demos under contention and full-session sim results: `experiments_log.md` E29-E35. Live facts: `LIVE_FACTS.md`.

Previous recommendation (2026-11-08): **`kalp_r6_balanced_hf.py`** = balanced + hybrid fair + fade of other dealers'
impact (`EDGES.md`). Solo it ties balanced (−0.4k, se 0.6k per 100 intervals). In six crowded arenas it is never worse
(+0.0k with flow-only rivals) and +4k to +110k per 60 intervals when rivals race the alpha. If the organisers say smart
customers know the event direction, submit `kalp_r6_balanced_hf_ev.py` instead.

Previous recommendation: **`kalp_r6_balanced.py`**.
- About 5% below alpha's PnL, with 27% more orders and 48% more notional.
- Positive with p(loss) 0 in every scenario except the heaviest crowds.
- Its bonuses switch themselves off if customer flow starts losing money.
- Pick `kalp_r6_volume.py` if the team believes the field is naive (most rivals starter-like); pick `kalp_r6_alpha.py` if PnL
  rank is the priority.
- Never submit flow-only: it can go negative against alpha-aware rivals.

## Before submitting (needs the full kit)

1. Get `kit/round_kit.py`, the new `rfq/` and `PARTICIPANTS.md` from the organisers. Run `python r6/r6_demo.py --bot
   round6/strategies/kalp_r6_balanced.py --check-only`, plus `--rfq-mode zero` and `--rfq-mode max`.
2. Check our assumptions against the real engine (`PLAN.md` section 6):
   - result dict fields (`traded`, `price`, `status`);
   - that `price_version` does not move on impact updates;
   - `market["events"]`, `risk_groups(market)`, `breach_count(portfolio)`;
   - when quote() / hedge() are called.
3. Rename to `3089_round6.py` (keep the header free of team names and internal paths).
