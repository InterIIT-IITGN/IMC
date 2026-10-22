# my_strategy.py

| | |
| --- | --- |
| File | `strategies/round1/my_strategy.py` |
| Based on | `demo/demo_participant.py` (byte-for-byte identical apart from line endings) |
| Status | reference baseline, not for submission |
| Created | 2026-10-17, as the starter template when the repository was set up |
| Round | demo data (products A, B) |

## In one paragraph

The organisers' starter bot. Every customer request gets the exchange price plus or minus a fixed
0.10 markup, and every position is flattened on the exchange immediately. It exists so there is a known
reference to beat and a working template to copy; the strategies after it are all measured against it.

## How it works

- **Fair value:** the exchange price of the product (`fair_value()`).
- **Quote:** `fair + base_edge` for a customer BUY (we sell), `fair - base_edge` for a customer SELL (we buy),
  rounded to the tick with `round_quote`. `base_edge` defaults to `0.10`. Every order is quoted, the same way.
- **Hedge:** for every non-zero position, trade the opposite side for the whole position, at once, on every
  call. Net result: inventory is held for at most one price update.
- **Results callback:** counts wins, losses and expired RFQs (not used for decisions).

## Parameters

| Parameter | Default | Meaning |
| --- | --- | --- |
| `base_edge` | 0.10 | Markup in price units added to asks and subtracted from bids. |

## Why it is weak

- **A fixed 0.10 is far above what customers will usually accept.** In the demo, customers accept a
  quote only if it is within a hidden distance of 0.03 to 0.30 of the exchange price, and the example
  opponents quote 0.03 to 0.20. At 0.10 this bot wins roughly 9 orders per 12-interval session.
  Against opponents quoting 0.01 to 0.06 it wins none and earns exactly zero.
- **It ignores the settlement rules.** B settles at exactly 2 x A, but the bot treats B's exchange price
  as fair value, so it never exploits B trading rich or cheap.
- **It pays an exchange fee on every fill** by hedging the whole position each time, including positions
  that a later opposite customer trade would have cancelled for free.

## Reference results

From our own runs (see [backtesting_protocol.md](../backtesting_protocol.md) for the setup; demo example
opponents unless stated):

| Setup | Mean PnL | Customer orders won / session |
| --- | --- | --- |
| `demo_data.csv`, 32 sessions, 3 RFQs per interval | +4.0 (se 1.5) | 8.8 |
| holdout file, 32 sessions | +7.9 (se 1.4) | 8.9 |
| 104 sessions, default opponents (0.03-0.20) | +3.9 (se 0.9) | 9.3 |
| 104 sessions, opponents 0.01-0.06 | +0.05 | 0 |
| 104 sessions, opponents 0.005-0.02 | 0.00 | 0 |

Per [`PARTICIPANTS.md`](../../PARTICIPANTS.md), teams with non-positive average PnL get no customer
volume or order points, so a bot that earns zero is worth nothing in the competition.
