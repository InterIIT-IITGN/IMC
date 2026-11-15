# Round 6 submission (`round6/final_submission/3089_round6.py`), 13 Nov 2026

Built by `round6/strategies/build.py` (the `SUBMISSION` settings = `cand_book_light`) from `_body_core.py`.
Settings: formula-book family, hybrid fair + fade, exchange book gamma 0.75 with **adaptive book scale**, customer
bonuses 3 per order and 3 bps of notional under a flow budget of -30 per interval, accuracy prior strength 600.

## Evidence on the OFFICIAL engine (`round6/sim/demo_arena.py`, all bots in the same real-time demo sessions)

| Bot (5-bot crowd, a4 + a5: 6 sessions x 100 intervals) | mean PnL | positive | worst | orders | notional |
|---|---:|---:|---:|---:|---:|
| **cand_book_light (submitted)** | **+20.4k** | 6/6 | +10.5k | ~2,900 | ~5.5M |
| idea_book (no bonuses) | +23.0k | 6/6 | +11.4k | ~370 | ~1.5M |
| alpha_hf | +15.7k | 6/6 | +4.2k | ~2,900 | ~5.0M |
| cand_book_mid (bonuses 6 / 6 bps) | +11.6k | 5/6 | -1.1k | ~3,750 | ~6.9M |

Before the two engine fixes below, the same crowd lost money in every session (a1, a3: -4k to -22k per bot).
Solo on the official engine (history replay, 60 intervals): +31.3k, 0 penalties, 0 late messages.
Official pre-flight passes; `--rfq-mode zero` clean; `--rfq-mode max` 1 late message, no penalties or breaches.

## What was found and changed today

1. **Live-failure review** (independent agent + stress harness, 14 broken-market cases, 0 failures after fixes):
   missing/None prices no longer poison the signal; setup tolerates groups/events/round in other shapes; missing
   limit fields fall back to the R6 ratios (never "no limit"); fade and book leave room for every live quote to fill
   (the double-limit hole that could breach max_risk); risk-adding trading stops at 5 breaches with a counter that does
   not need the sdk; a fade/book error never discards the limit hedges; group limits taper to the session limit;
   state resets if a session restarts in the same object; NaN no longer biases the customer-accuracy learner;
   impact half-life / liquidity of 0 guarded.
2. **Customers do NOT know event jumps.** The regenerated history (`r6_events.csv`, 6 events injected) changed only 4
   of 47,534 RFQ sides, none of the 33-63 that a jump-aware generator would flip. Keep `event_mode="off"`; do not
   submit the `_ev` build.
3. **The official engine issues a new `price_version` for every impact update** (`rfq/engine.py new_version
   (clock_move=False)`). The bot now classifies each update: a clock tick moves most independent products, an impact
   update only the traded ones (`clock_detect`), and takes the row from `closes_at` (`wall_clock`). In the sim with
   version-on-trade this lifts every bot by 9-16k per 100 intervals. The sim default is now `version_on_trade=True`.
4. **Crowding destroys a fixed-size exchange book.** All bots trade the same public signal at the same moment and pay
   each other's impact. **Adaptive book** (`book_adapt`): every book trade is marked to fair 5 intervals later; the
   decayed markout (bps of notional) scales the book in [0.2, 1.5]. a3 -> a4 (same windows, seed): every bot from
   negative to positive.
5. **Customer bonuses lose against rivals that see the same signal**; light bonuses under a tight budget are
   profitable (customer markout +1.2k to +2.7k) and still win ~8x the orders of a no-bonus book.
6. Quotes are reused on impact-only updates (the runner calls quote() on every price update; a crowd floods them).
7. Accuracy prior: 600 is best if live accuracies match the history (+7k / 200 int vs 200); a shuffled roster costs
   21k / 200 int but stays positive (learning + adaptive book). Kept 600.

## Tools added

- `round6/sim/demo_arena.py`: arena on the official demo engine (parallel windows / seeds, markouts per bot).
- `round6/sim/tournament.py`: 20-dealer shared-session tournament scored with the points rule (sim).
- `round6/sim/engine6.py`: closed-form walk of the book (`walk_mean_exp`, exact to 1e-15), ~11x faster sim.
- `round6/sim/kit6.py`: no pandas (blocked by the OS application-control policy on this machine).

The organisers' kit (`kit/`, `rfq/`, updated `r6/`) is installed from the zips of 13 Nov.
