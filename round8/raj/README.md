# raj_r8: Round 8 bot (branch `raj_r8`)

Research first: `round8/RESEARCH.md` (what changed from R7, customers, events, the R7 lessons).

## Files

| File | What |
| --- | --- |
| `round8/port_r8.py` | ports the team's R7 bots and the arena's rival engines to R8 (`round8/ports/`): R8 rules, train-half (intervals 1-150) vol and roster on the 6-interval move, horizon 6 |
| `round8/raj/raj_r8.py` | development bot = harsh_r7_v2 port + `roster_band` + `gate_floor`; its switches span every team R7 final |
| `round8/raj/raj_r8_fast.py` | the same decisions on Kalp's fast build (claude_r7_v2 port) + `gate_mode` / `gate_floor` / `floor_info` / `roster_band` |
| `round8/arena8.py` | 23-team R8 arena (PS points), `--bench` paired variants in the `ours` slot, race orders `random` / `session` / `fixed`, `seat_map`, resumable |
| `round8/pair8.py`, `round8/show8.py`, `round8/gate_probe.py` | paired tables across bench files, full arena tables, gate trace of one session |
| `round8/results/` | every bench (`*.json` per session, `*.txt` summary) |

## Data protocol (no held-out data used to build or tune)

- Embedded constants: training half of the R8 history only (`round8/port_r8.py`).
- Tuning: `--gen r8train` (generator and roster fitted on intervals 1-150), seeds 50000-50007.
- Confirmation: fresh seeds of the full-history generator (`--gen r8`), the real held-out half (`--gen holdout`).

## Results so far (r6like field: our slot + Harsh v2, claude_v2, Sayeed ports + 19 R6-modelled rivals; 8 x 400)

### Bench 1: the R7 finals ported to R8, random race order (`b1_ports`)

| bot | PnL | vs R7 final (se) | fills | notional | impact |
|---|---:|---:|---:|---:|---:|
| R7 final (kalp_harsh) | 160k | | 4,671 | 19.1M | 547k |
| harsh_v2 (ratio gate) | 195k | +35k (9k) | 5,948 | 24.4M | 165k |
| claude_v2 | 200k | +39k (13k) | 5,434 | 22.0M | 442k |
| sayeed | 178k | +17k (7k) | 3,731 | 16.4M | 545k |
| bhavay_v2 (gate off) | 223k | +63k (6k) | 6,364 | 25.8M | 389k |

### Bench 2: settings on harsh_v2, random order (`b2_h2knobs.txt`; 4 of 8 variants, the rest lost to a container restart)

quote skew 20 + end 3 / book stop 1: 208.3k (+13k, 1st on PnL) | t-gate 200.6k | retry off 196.0k | gap_w 1.25 195.7k
(harsh_v2 195.3k). C1 = harsh_v2 + quote skew 20 + end 3 / stop 1.

### Bench 5: the gate, live-like race order (fixed within a session, reshuffled per session; `b5_session`)

| variant | PnL | vs C1 (se) | ahead | fills | impact |
|---|---:|---:|---:|---:|---:|
| C1 (ratio gate) | 127.5k | | | 3,982 | 133k |
| gate off | 95.6k | −31.8k (8.4k) | 1/8 | 2,894 | 503k |
| t-gate | 105.2k | −22.3k (5.9k) | 1/8 | 3,630 | 334k |
| gate floor 0.5 | 138.3k | +10.8k (4.4k) | 6/8 | 4,288 | 206k |
| R7 final | 112.4k | −15.1k (12.5k) | 1/8 | 3,493 | 397k |

Random order rewards the gate off (bench 1); a fixed order per session (how the live broadcast race works: every bot has
its own runner process and the exchange sends to dealers in connection order, random per session) punishes it.

### Bench 6: our seat always LAST to the exchange (`b6_last`)

| variant | PnL | vs C1 (se) | ahead | fills | impact |
|---|---:|---:|---:|---:|---:|
| C1 (ratio gate) | 89.8k | | | 4,372 | 75k |
| gate off | 57.5k | −32.4k (11.7k) | 1/8 | 2,675 | 480k |
| t-gate | 68.8k | −21.0k (5.7k) | 1/8 | 4,344 | 191k |
| gate floor 0.5 | 102.2k | +12.4k (4.9k) | 6/8 | 4,319 | 189k |
| R7 final | 88.5k | −1.3k (10.6k) | 5/8 | 4,480 | 240k |

The floor (the gate never below 0.5) gains in both race tests: the ratio gate alone shrinks the signal too far.
Risk of a floor: with uninformed customers it keeps half the signal on. `floor_info` (raj_r8_fast) scales the floor by
how much the signal predicts the legs from the fair one interval before the RFQs arrived (no dealer can have traded on
them yet): ~1 with informed customers (crowded or not), falls toward 0 without information (`round8/gate_probe.py`:
informed 200 int: b_info 1.0, gate 0.72, +102k; acc_mult 0: b_info 0.28, gate 0.14, +1k).
