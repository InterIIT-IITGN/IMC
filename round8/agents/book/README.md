# Book sizing and execution (agent "book", R8, 2026-11-23)

Direction: the exchange book's sizing and execution, on top of the Round 8 baseline v2
(`round8/final_submission/3089_round8.py`, book gamma 2.0). Tuning data only (`--gen r8train`); nothing fitted to
history intervals 151-300; `--gen r8` / `holdout` never used.

STATUS: L1 (live-like open) running; summary below is provisional.

## The bot: `book_bot.py`

A copy of the baseline with five switches. Every default reproduces the baseline exactly (checked three times as the
code grew: same PnL, fills and impact on a 40-interval arena session, `b0_identity*.txt`).

| switch | default (= baseline) | what it does |
|---|---|---|
| `slip_w`, `slip_alpha`, `slip_max` | 0 (off) | **crowding measured from our own book executions** (below). Book sizes x (1 - slip_w x clip(pi, 0, slip_max)) |
| `gamma_crowd`, `gamma_ref`, `gamma_lo`, `gamma_hi`, `gamma_src`, `gamma_from` | 0 (off) | crowding-adaptive size from the gate: gamma_eff = book_gamma x clip((gamma_ref / gate)^gamma_crowd, gamma_lo, gamma_hi) |
| `book_floor` | None (the gate) | the BOOK's signal gate uses this floor (x b_info) instead of `gate_floor`; quotes and the flow budget keep the floored gate. 0 = the book follows the raw ratio estimate |
| `own_w` | None (= gap_w 1.5) | weight of our OWN residual impact in the book's gap term (the rest keeps gap_w) |
| `diag` | False | per-interval record: gate, raw gate, b_info, gamma, desired / sent book lots, slip pi (no effect on decisions) |

`slip_w` in detail. For every book order the bot keeps the screen S it was sized on, its side, lots q, net edge and its
own expected walk (log of the mean of e^(+-i/k), i = 1..q). The book's ack (one batch: 300 orders < the runner's 500 per
action) gives each order's push = how far faster dealers had moved that price before our walk, in our direction:
live `price_before / S` (exact); in the simulator (no `price_before` in executions) the average fill over S less our own
walk. An order rejected by its limit counts as a push of book_lim x net minus its walk (a lower bound). At the next
book: pi = EWMA(sum q x push x S) / EWMA(sum q x net x S), alpha 0.1, separately for independent and formula products.
The best size given an expected push P = pi x net is k (net - P) / gamma, hence the factor (1 - pi). Our seat in the
exchange race is fixed for a whole live session (connection order), so the push share is persistent and learnable.

Tools: `probe.py` (one arena session with the diagnostics; our seat chosen; `--live_open` uses the impact agent's
`BoundaryOpen` read-only), `peek.py` (paired per-session table from a bench checkpoint, with seats), `stylized.py`
(single-pulse model of persistent impact).

## 1. Mechanisms

### 1a. Persistence alone does not argue for smaller or slower books (`stylized.py`, `stylized.txt`)

One RFQ pulse (move m played out linearly over 6 intervals), walk 1/k per lot, impact persisting 0.81 per interval,
fee 2.5 bps, no rivals, unbiased signal. The best schedule trades almost everything at once (the signal decays 1/6 per
interval, faster than the impact); the baseline's per-interval rule with gamma 1 is within 1 % of it. Gamma 2 keeps
80-91 % of the best profit; pricing our own residual impact at 1.0 instead of gap_w 1.5 adds ~6-8 points. So in a
world without rivals bigger books win: the arena's preference for gamma 2 (and the coordinator's always-last result,
v2 90.7k vs v1 76.9k) comes from the race, not from persistence. A target-position book would unwind positions that
cost nothing to hold (settlement at fair, no risk aversion): rejected on mechanism, not run.

### 1b. Where crowding shows (`probe_seats.txt`, `probe_slip.txt`; seed 61000, 100 intervals)

| setting | gate (int 76-100) | raw gate | slip pi indep / formula | impact cost per lot | our PnL |
|---|---:|---:|---:|---:|---:|
| default open, seat 1 | 0.90 | 0.90 | | 0.23 | 167k |
| default open, seat 8 | 0.47 | 0.37 | | 0.71 | 49k |
| default open, seat 23 | 0.48 | 0.21 | -0.22 / -0.16 | 1.01 | 28k |
| live-like open, seat 1 | 0.90 | 0.90 | -0.07 / -0.01 | | 183k (slip_w 1) |
| live-like open, seat 23 | 0.89 | 0.89 | **+0.13 / +0.31** (int 1-25: +0.25 / +0.33) | | 33k (slip_w 1) |

- In the simulator's default open, seat j's `on_market()` already sees seats 1..j-1's book trades: the fit absorbs
  part of them and the ratio gate falls (0.2-0.4 behind). Live, every dealer decides on the same boundary prices (impact
  agent, `round8/agents/impact/README.md`); with `live_open` the gate stays at ~0.9-1.0 even at seat 23.
- So **any sizing driven by the gate (`gamma_crowd`, `book_floor`) only reacts to crowding in the default sim**. Live it
  would see "first" everywhere: `gamma_crowd` (gamma = 2 x 0.75 / gate) would trade gamma ~1.5-1.7 at every seat, i.e.
  the v1 book the coordinator just measured 13.8k worse when last; `book_floor` would change nothing.
- The execution push sees crowding in the live-like open (+0.25-0.33 of the net edge at seat 23, <= 0 at seat 1) and
  reads <= 0 in the default open (we trade at the screen we saw), where `slip_w` is then inactive.
- Measurement bias in the simulator: the impact cap makes the last lots of a crowded product fill cheaper than the
  uncapped walk, so the inferred push is biased low (-0.2 at seat 23 of the default open, where the true push is 0).
  Clipping at 0 makes this conservative: the simulator under-shrinks. Live, `price_before` gives the push exactly.

## 2. Bench b1: default open (arena8, r6like, r8train, 6 x 300, session order, seats 5/14/10/23/19/1; `b1.*`)

| variant | n | PnL | diff vs BASE (se) | ahead | without seat 1 | impact | ex_units | fills | notional |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BASE (v2) | 6 | 160.5k | | | | | | | |
| `gamma_crowd` 1 (ref 0.75, gamma 1.5-4) | 6 | 166.4k | +5.9k (7.1k) | 4/6 | -0.7k (3.5k) | -19.1k | -28k | +397 | +1.13M |
| `book_floor` 0 | 6 | 162.4k | +2.0k (2.2k) | 2/6 (seat 1 tie) | +2.4k (2.6k) | -23.1k | -7k | +370 | +1.12M |
| `own_w` 1.0 | 2 | 114.4k | -3.0k (13.2k) | 1/2 | | +9.2k | +1k | +140 | +0.76M |

Per seat (diff vs BASE): `gamma_crowd` seat 1 +38.7k, 23 +9.3k, 19 +2.9k, 5 +1.1k, 14 -10.5k, 10 -6.1k; `book_floor` 0
seat 23 +8.3k, 19 +9.0k, 5 -2.0k, 14 -3.2k, 10 -0.1k, 1 0. The b1 run was stopped by the container restart after 20 of
30 sessions and not resumed (own_w 2 of 6, gamma 2.5 moved to the live-like bench): the gate-driven variants are moot
live (1b), and own_w was inconclusive and weak in mechanism once the race dominates.

## 3. Bench L1: live-like open (impact agent's `bench_x` read-only, `"live_open": true`; same sessions as b1; `L1.*`)

(pending)

## Files

| file | what |
|---|---|
| `book_bot.py` | baseline + switches (defaults = baseline) |
| `vars0*.json`, `b0_identity*.txt` | switch-off identity checks |
| `vars1.json`, `b1.json.partial.json`, `b1.txt`, `b1_peek.txt` | bench b1 (default open) |
| `vars2.json`, `L1.*` | bench L1 (live-like open) |
| `probe.py`, `probe_seats.txt`, `probe_slip.txt` | gate / slip diagnostics by seat and open model |
| `stylized.py`, `stylized.txt` | persistence model |
| `peek.py` | paired per-session tables from bench checkpoints |
