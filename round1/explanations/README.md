# Strategy explanations

> Round 1 index, kept for history. Files marked superseded were removed on 2026-10-23; recover them from commit `ede82f1` (see `../README.md`).

One markdown file per dealer strategy in [`../round1/strategies/`](../round1/strategies/), plus shared notes on how we
test and what we have already tried. The goal is that anyone picking up a strategy file can learn what it
does, why it is built that way, what changed from the previous version, and what the evidence is,
without reading the code first.

## Index

| Strategy file | Explanation | Based on | Status | One-line summary |
| --- | --- | --- | --- | --- |
| [`my_strategy.py`](../round1/strategies/my_strategy.py) | [my_strategy.md](round1/my_strategy.md) | `demo/demo_participant.py` (identical copy) | reference baseline | Fixed 0.10 markup around the exchange price; flattens every position at once. |
| [`kalp_round1.py`](../round1/strategies/kalp_round1.py) | [kalp_round1.md](round1/kalp_round1.md) | `my_strategy.py` (rewritten) | superseded by v2 | Settlement-aware fair value, learned markups, netted hedging, basket arbitrage. |
| [`kalp_v2_round1.py`](../round1/strategies/kalp_v2_round1.py) | [kalp_v2_round1.md](round1/kalp_v2_round1.md) | `kalp_round1.py` | superseded by v3 | Same engine; five fixes/tunings: more volume, arbitrage that cannot overrun its hedge legs, safer errors. |
| [`kalp_v3_round1.py`](../round1/strategies/kalp_v3_round1.py) | [kalp_v3_round1.md](round1/kalp_v3_round1.md) | `kalp_v2_round1.py` | superseded by v4 | Hedges with B when cheaper than A; `win_bonus` 0.06 for more orders. |
| [`kalp_v4_round1.py`](../round1/round1/strategies/kalp_v6_round1.py) | - | `kalp_v3_round1.py` | superseded by v5 | Hedge credit in quoting, breach guard, directional capacity limits, forced breach unwinding. |
| [`kalp_v5_round1.py`](../round1/strategies/kalp_v5_round1.py) | [kalp_v5_round1.md](round1/kalp_v5_round1.md) | `kalp_v4_round1.py` | superseded by v6 for a crowded field | Trade netting and trim-to-cap (arbitrage-aware skew tested and switched off: tail risk at high RFQ volume).
| [`kalp_v6_round1.py`](../round1/strategies/kalp_v6_round1.py) | [kalp_v6_round1.md](round1/kalp_v6_round1.md) | `kalp_v5_round1.py` | **Kalp final** | `win_bonus` 0.15, tighter prior, `prior_weight` 6: 2-5x the orders and more PnL against many tight rivals.
| [`round1_hem_v1.py`](../round1/strategies/round1_hem_v1.py) | [round1_hem_v1.md](round1/round1_hem_v1.md) | `kalp_v2_round1.py` | Hem milestone | Customer-fill hard limit guard, 15% headroom reservation, two-part win bonus, internalization band. |
| [`raj_v1_round1.py`](../round1/strategies/raj_v1_round1.py) | - | `kalp_v2_round1.py` | Raj v1 | Fast prior adaptation (`prior_weight = 6.0` vs 12.0) halving learning lag. |
| [`raj_v2_round1.py`](../round1/strategies/raj_v2_round1.py) | - | `raj_v1_round1.py` | Raj v2 | Fast prior + customer adverse selection detection + EWMA volatility-adjusted basket arbitrage. |
| [`raj_v3_round1.py`](../round1/strategies/raj_v3_round1.py) | [raj_v3_round1.md](round1/raj_v3_round1.md) | `raj_v2_round1.py` | Raj v3 | Synthesized fast prior + toxic flow detection + vol-arb + cheapest-leg hedging + volume bonus 0.035. |
| [`raj_v4_round1.py`](../round1/strategies/raj_v4_round1.py) | [raj_v4_round1.md](round1/raj_v4_round1.md) | `raj_v3_round1.py` | **Master Champion** | Adaptive tight prior (0.025), cross-asset cointegration drift alpha, volatility-scaled skew, trade netting, hedge credit, breach guard. |

Shared notes:

| File | What it holds |
| --- | --- |
| [backtesting_protocol.md](round1/backtesting_protocol.md) | How to run comparable tests, the settings we use, and the traps that produced misleading numbers. |
| [experiments_log.md](round1/experiments_log.md) | Every idea we tested (including the ones that failed), with numbers and the decision taken. |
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
   prove nothing. See [backtesting_protocol.md](round1/backtesting_protocol.md).
5. **Record failed ideas** in [experiments_log.md](round1/experiments_log.md) so nobody repeats them.
6. **Say what is measured and what is inferred.** Numbers from our own runs are written as results;
   numbers taken from someone's message or note are labelled as reported.
7. Before a submission, the checklist in the strategy's explanation (round rules pasted in, limits checked,
   file renamed `<team>_<round>.py`) must be done and the explanation updated with what was submitted.

## Where things live

| What | Where |
| --- | --- |
| Challenge kit docs | [`../PARTICIPANTS.md`](../PARTICIPANTS.md), [`../README.md`](../README.md) |
| Strategies | [`../round1/strategies/`](../round1/strategies/) |
| Simulator | [`../demo/run_demo.py`](../demo/run_demo.py) (`--help` lists every option) |
| Dashboard (data explorer and backtester) | `python web/server.py`, see the README |
