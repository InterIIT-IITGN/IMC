# sayeed_r8: v3 + a paced mid-interval fade (2026-11-24)

> **Status (2026-11-27): an experiment, NOT a submission candidate.** The team's real-time 23-bot tests of the same idea
> (`harsh_r8_v1` = v3 + intra-interval trades, `gap_k` 0.4 with a message-rate guard) contradict the simulator numbers
> below: a tie on a quiet machine, about 16k and 23k a session behind v3 in the 100- and 57-session runs (E14, E17), and
> 52.9k behind (se 6.8k, 0/12 ahead, 821 fewer orders) in the 12-session run on `raj_r8`. The trades need speed and use
> up limit room, so fewer customer orders are won. The pacing here addresses the speed part only, and this paced
> version has not been run in a 23-bot real-time field. Keep v3 (`round8/final_submission/3089_round8.py`).

`sayeed_r8.py` is the team's v3 submission (`round8/final_submission/3089_round8.py`) with one addition: between
interval starts it trades back screens that rivals have pushed past where the signal says the product is going.
`python round8/sayeed/build.py` writes it from v3 (three small patches and two defaults; nothing else differs).

| Setting | Value | Meaning |
| --- | --- | --- |
| `gap_k` | 0.25 (v3: 0) | fade size = 0.25 x liquidity x (expected gain from the screen - fee - 1 bp), at least 2 lots |
| `gap_ticks` | (1, 3) (new) | fade only in 0.5 s ticks 1-3 of the interval, at most one batch per tick |
| `gap_n` | 99 (new) | cap on fade batches per interval |

## Why

- v3's settings are at their optimum: 16 one-lever changes (book size, gap weight, gate floor, flow budget, skews, limit
  share, tracker weight) on 8 x 300 training-generator sessions were all within noise of v3 or worse.
- The fade (`gap_k`) existed in the code and was switched off in R7, when it lost money: the fair absorbed the rivals'
  pushes, so a push could not be told from a real move. v3's rival-impact tracker removes that problem, and the fade
  had not been re-tested since.
- **Unpaced, the fade wins in the simulator and loses live.** It fires on every price update, each of its trades
  causes another update, and in the organisers' real-time runner it sent ~27k exchange orders in 80 intervals (v3:
  16k), was still busy when the next interval opened and lost the race for its own book: first to the exchange in 2 of
  80 intervals from the first seat, 6,687 LIMIT rejects, 23.9k against v3's 76.5k. The simulator has no latency and
  cannot see this.
- Paced (one batch per tick, ticks 1-3 only) it is first to the exchange again and level with v3 in real time.

## Evidence

Simulator: `round8.agents.impact.bench_x`, r6like 23-team field, `live_open`, session race order. PnL per session,
paired with v3 on the same sessions (se in brackets). Fresh seeds and seats are the team's g1 sessions.

| Test (data never used for tuning) | v3 | sayeed_r8 | Change | Ahead | Fills |
| --- | ---: | ---: | ---: | ---: | ---: |
| fresh seeds, balanced seats, 12 x 400 | 354.9k | 428.9k | +74.0k (7.3k) | 12/12 | +542 |
| fresh seeds, always last, 8 x 400 | 206.2k | 278.7k | +72.5k (4.9k) | 8/8 | +1,152 |
| real held-out half, 8 x 139 | 110.3k | 133.0k | +22.8k (2.4k) | 8/8 | -26 |
| uninformed customers, 6 x 400 | 0.5k | 15.0k | +14.4k (5.4k) | 5/6 | +84 |

No breaches or penalties; no losing session in the informed tests. Tuning (8 x 300, `--gen r8train`, seeds 70000-70007,
v3 = 275.3k): unpaced fade 0.10 / 0.15 / 0.25 / 0.35 / 0.50 / 1.00 = 324k / 346k / 353k / 352k / 338k / 290k; paced at
0.25: tick 0 only +23k, tick 1 only +34k, ticks 1-3 +52k, ticks 1-6 +59k, all ten +61k.

Real time (`r8/r8_demo.py`, our bot + one opponent + two example dealers, 100 intervals, two history windows; each
cell one session; two v3 runs of the same cell differ by up to 8k):

| Window | Seat | v3 | sayeed_r8 |
| --- | --- | ---: | ---: |
| 1 | first | 158.1k, 159.3k | 154.9k |
| 1 | second | 84.3k, 77.4k | 75.8k |
| 2 | first | 107.5k, 99.1k | 106.3k |
| 2 | second | 48.4k, 48.3k | 53.9k |

First to the exchange in 89 and 91 of 100 intervals from the first seat; no late messages, no penalties. Pre-flight
passes; `--rfq-mode zero` and `--rfq-mode max` (20 intervals each) complete with no late messages or penalties.

## What is not shown

- **The simulator's gain is not confirmed in real time.** In a field with one real rival the fade is level with v3; the
  +74k is for a 23-team field with many pushes to fade, which has not been run in real time. The claim supported by
  the evidence is "no worse live in a thin field, better in the simulated crowded one".
- The real-time cells are single sessions.
- Not tested against a field where several rivals also run v3 or a fade.
