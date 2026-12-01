# Instructions for AI agents working in this repository

Read `CLAUDE.md` first, then `round8/TESTING.md`.

**Testing rule: use only the real-time backtester (`round8/backtest/`).** The fast simulator (`round6/sim/` and its arenas /
sweeps) was deleted on 2026-11-26 because it ranked bots the wrong way round (no latency). Do not restore it from git
history, do not write a new offline or "fast" simulator, arena, sweep or replay to rank bots, and do not use the older rounds'
simulators (`round2/sim` ... `round5/sim`) for Round 8 or later. Results made with the fast simulator must not be used for
decisions.
