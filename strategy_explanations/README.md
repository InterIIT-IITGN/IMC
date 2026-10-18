# Strategy explanations

One markdown file per dealer strategy in [`../strategies/`](../strategies/), plus shared notes on how we
test and what we have already tried. The goal is that anyone picking up a strategy file can learn what it
does, why it is built that way, what changed from the previous version, and what the evidence is,
without reading the code first.

## Index

| Strategy file | Explanation | Based on | Status | One-line summary |
| --- | --- | --- | --- | --- |
| [`my_strategy.py`](../strategies/my_strategy.py) | [my_strategy.md](my_strategy.md) | `demo/demo_participant.py` (identical copy) | reference baseline | Fixed 0.10 markup around the exchange price; flattens every position at once. |
| [`kalp_round1.py`](../strategies/kalp_round1.py) | [kalp_round1.md](kalp_round1.md) | `my_strategy.py` (rewritten) | superseded by v2 | Settlement-aware fair value, learned markups, netted hedging, basket arbitrage. |
| [`kalp_v2_round1.py`](../strategies/kalp_v2_round1.py) | [kalp_v2_round1.md](kalp_v2_round1.md) | `kalp_round1.py` | superseded by v3 | Same engine; five fixes/tunings: more volume, arbitrage that cannot overrun its hedge legs, safer errors. |
| [`kalp_v3_round1.py`](../strategies/kalp_v3_round1.py) | [kalp_v3_round1.md](kalp_v3_round1.md) | `kalp_v2_round1.py` | **current best** | Hedges with B when cheaper than A; `win_bonus` 0.04 for more orders. Deadband and exposure skew tested and rejected. |

Shared notes:

| File | What it holds |
| --- | --- |
| [backtesting_protocol.md](backtesting_protocol.md) | How to run comparable tests, the settings we use, and the traps that produced misleading numbers. |
| [experiments_log.md](experiments_log.md) | Every idea we tested (including the ones that failed), with numbers and the decision taken. |
| [TEMPLATE.md](TEMPLATE.md) | Copy this when you add a new strategy. |

## Rules for keeping this folder useful

1. **One explanation file per strategy file, same stem** (`foo_round1.py` -> `foo_round1.md`). Add a row to the
   index above in the same commit as the strategy.
2. **Never rewrite an old explanation to match new code.** If you change a strategy materially, copy it to a new
   file (`foo_v3_round1.py`), explain the new one, and set the old one's status to "superseded by ...". Small
   bug fixes to a file may be edited in place, but add a dated line under "Revision notes" in its explanation.
3. **Every explanation has a "Changes from the previous version" section** with the reason and the evidence
   for each change (use the template). "Tuned by feel" is a legitimate reason, but say so.
4. **Report results with sample size and a spread**, and say which data file, opponents and settings were
   used. A single session has a standard deviation of about 15 PnL points in the demo, so single runs
   prove nothing. See [backtesting_protocol.md](backtesting_protocol.md).
5. **Record failed ideas** in [experiments_log.md](experiments_log.md) so nobody repeats them.
6. **Say what is measured and what is inferred.** Numbers from our own runs are written as results;
   numbers taken from someone's message or note are labelled as reported.
7. Before a submission, the checklist in the strategy's explanation (round rules pasted in, limits checked,
   file renamed `<team>_<round>.py`) must be done and the explanation updated with what was submitted.

## Where things live

| What | Where |
| --- | --- |
| Challenge kit docs | [`../PARTICIPANTS.md`](../PARTICIPANTS.md), [`../README.md`](../README.md) |
| Strategies | [`../strategies/`](../strategies/) |
| Simulator | [`../demo/run_demo.py`](../demo/run_demo.py) (`--help` lists every option) |
| Dashboard (data explorer and backtester) | `python web/server.py`, see the README |
