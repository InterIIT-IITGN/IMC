# harsh_r7_v1 / v2: Round 7 strategy and 23-team arena (branch `harsh_r7`)

**Bots:** `round7/harsh/harsh_r7_v2.py` (2026-11-20, current) and `round7/harsh/harsh_r7_v1.py` (2026-11-19). Single file,
class `Dealer`, every constructor parameter defaulted.
**Arena:** `round7/harsh/arena23.py` (23 teams in shared sessions, PS points rule). **Tables:** `round7/harsh/show.py`.
**Seat test:** `round7/harsh/seats.py` (a few bots, fixed exchange order, seats rotated). **Paired variants:** `round7/harsh/bench2.py`.

## v2 (2026-11-20): Bhavay_r7_v2 + a ratio signal gate

`harsh_r7_v2.py` = `round7/bhavay/Bhavay_r7_v2.py` with one change, `gate_mode="ratio"` (default). Pre-flight passed (249
through-fair warnings, as v1 and Bhavay's). Results in `results/v2/`.

### Why: Kalp's seat claim, checked

Kalp reported (real-time runner, one session per seat) that Akshit's and Bhavay's bots lose money when they are not first to
the exchange, and that kalp_harsh_r7 is the only stable bot. Replica in the fast sim: the same four bots + two example dealers,
**fixed exchange order** (`order_mode="fixed"`, new option in `arena23.py`), every seat rotation on the same 8 sessions,
400 intervals, full-history generator (`seats4.txt`):

| bot | seat 1 | seat 2 | seat 3 | seat 4 | seat average | vs kalp_fast (se, ahead) | impact |
|---|---:|---:|---:|---:|---:|---:|---:|
| kalp_fast (`kalp_harsh_r7_fast`) | +155.1k | +17.4k | +12.1k | −1.1k | +45.9k | ref | 137k |
| akshit (`claude_r7`) | +174.7k | +38.5k | −5.2k | −12.9k | +48.8k | +2.9k (3.0k), 4/8 | 134k |
| bhavay (`Bhavay_r7_v2`) | +172.8k | +2.9k | −24.3k | −33.7k | +29.4k | **−16.5k (3.0k), 1/8** | 219k |
| sayeed_new (`sayeed_r7`) | +178.8k | +19.9k | +5.8k | −1.1k | +50.9k | +5.0k (1.1k), 7/8 | 119k |

- Confirmed for Bhavay's v2 (seats 3-4: −36.5k / −32.6k vs kalp_fast, se ~4k). Not for Akshit's (a tie) and not "only
  kalp_harsh_r7 is stable": Sayeed's bot is as stable and earns more. His single-session magnitudes did not reproduce.
- Caveat: with plain rotations a bot always sits behind the same neighbour, so seats 2-3 are confounded; seat 4 (behind all
  three) is a fair comparison. `--design williams` balances this (each bot directly behind each other once).

**Ablation in Bhavay's seat** (`seats_abl.txt`, `seats_gate.txt`; paired, same sessions): retry off −0.5k (1.1k); book limit
0.5 −1.9k (1.6k); gap weight 1.0 +1.2k (2.9k); **gate back on +9.7k (1.8k)**; gate fully open at t 2.0 / 1.5 / 1.0:
+8.5k / +3.0k / −0.7k. The fragility is the gate switched off.

**What the gate measures.** It compares the move the customer signal predicted 4 intervals ago with how far the legs then
moved *from the price this bot saw at the open*. Trace (`trace.log`, one 200-interval session): the measured share
b = realized / predicted is ~0.75-0.9 in seat 1 and only ~0.1-0.3 behind three bots trading the same signal (they took the
move first). So the gate is also a crowding detector. The old t-gate (fully open at t 2.5) needed ~50 intervals to open,
which is why Bhavay switched it off; switched off, the bot trades the full predicted move into prices already moved.

### The ratio gate

Posterior mean of b from a weighted least-squares slope over every scored interval (R = b·P + noise, P = |A_old|², noise
variance = the gate's existing denominator), prior N(1, 0.5²), clipped to [0, 1]; it multiplies the signal and the flow
budget, as the old gate did. Starts open (b = 1) and follows the data within ~20 intervals. `gate_mode="t"` with
`gate_from=100000` gives Bhavay_r7_v2 exactly. Options tested and left off: `gate_scale` 1.25 (−6.8k, se 1.8k in the seat
test), `gate_book` (book gap and skew follow the gate: +4.0k (4.1k) in the seat test, −8.7k (4.4k) in the arena).

| test | Bhavay_r7_v2 | **harsh_r7_v2** | difference (se) |
|---|---:|---:|---:|
| fixed seats, 4 team bots, 8 x 400 (`seats_ratio.txt`): seat average | +29.4k | **+54.7k** | **+25.3k (2.2k), ahead 8/8** |
| ... by seat 1 / 2 / 3 / 4 | +172.8 / +2.9 / −24.3 / −33.7k | +184.2 / +29.3 / +8.0 / −2.8k | better in every seat |
| ... impact paid | 219k | 106k | |
| 23-team random-order arena, training generator, 12 x 400 (`a1_gate.txt`) | 66.3k, 6,020 fills, 16.2M | 63.0k, 5,134 fills, 14.4M | −3.3k (3.2k) |
| ... points (PS rule) | 5,000 (1st x3) | 5,000 (1st x3) | 0 |

In the same seat runs the other team bots averaged kalp_fast ~49k, akshit ~47k, sayeed_new ~52k (v2 sat in Bhavay's slot,
behind akshit in rotation order, the harder neighbour).

### Data protocol and what was not run

- Embedded constants are Bhavay's file's, which are v1's: training half only. The book settings (claude_r7) were tuned on the
  training generator in this arena.
- **The gate choice was made on seat tests with the full-history generator** (`--gen r7`, synthetic draws; no held-out prices
  or RFQs were replayed). The arena comparison used the training generator.
- **Stopped at the user's request before running:** the confirmation in `confirm_v2.sh` (balanced seat tests on the training
  generator, the real held-out half and fresh seeds; arena tests on the held-out half and fresh seeds). So v2 has **no test on
  the real held-out half** and none through the organisers' real-time runner.
- Risks: the arena costs ~15 % of fills and notional vs Bhavay's v2 (the gate also scales the flow budget); in a random-order
  crowd that is noise-level PnL, in a field where we are the fastest it gives up a little. Uninformed customers: the ratio
  gate shuts the signal when b ~ 0, as the old gate did, but this was not re-tested.

## 1. Data protocol (no testing data used to build the bot)

- The R7 history (300 intervals) is split at interval 150, as in `round7/HOLDOUT_RESULTS.md`.
- **Built from the training half only** (`embed_harsh.py`):
  - the customer roster: accuracy of each id on intervals 1-146, scored on the 4-interval move;
  - the per-leg volatilities: intervals 1-150.
  - Settlement rules, specs and groups are kit rules, not data.
- **Every tuning arena** used `--gen r7train`: the synthetic generator fitted on intervals 1-150 (`round6/sim/synth_r7train.json`)
  and the train roster, seeds 50000-52015.
- **The final test** uses data the bot never saw:
  - fresh seeds 90000+ with the full-history generator (`--gen r7`);
  - the real second half of the history (intervals 151-289) replayed with all 23 teams (`--gen holdout`).
- Kalp's, Raj's and Sayeed's bots embed rosters estimated on all 300 intervals, so their holdout numbers have seen the holdout.

## 2. The arena

`python -m round7.harsh.arena23 --field r6like --sessions 16 --intervals 400 --seed 90000 --gen r7 --out FILE`

- 23 bots share every session: they compete for the same RFQs (best quote wins, ties random) and walk one shared
  impact book. There is no stand-in rival field.
- The engine is the team simulator (`round6/sim/engine6.py`, R7 rules):
  - `version_on_trade` is on: the organisers' engine publishes a new `price_version` on every trade batch;
  - call order is random every row.
- Two fixes make the sim faithful for 23 bots:
  - **a simulated clock.** Each bot module's `time` is replaced by the session clock (0.5 s per price row). Kalp's bot reads
    `time.monotonic()` to throttle re-quotes. A slow 23-bot sim pushed every interval past 3 s of wall time, so it
    re-quoted on every row, which changed its behaviour and made the sim ~10x slower.
  - **`winner` in every customer result**, as the live runner sends it (`rfq/runner.py`: `{**item, "traded": ...}`).
- Points use the PS rule:
  - N = 23, dense ranks, ((N - r) / N)^2;
  - PnL P = 2,500, volume and orders P/2 each;
  - only teams with a positive average PnL are ranked; flow is ranked only among those.
  - A bootstrap over sessions gives each bot's points sd, mean rank and P(1st).

**Fields** (`FIELDS`): the 4 team slots (harsh, kalp = `3089_round7.py`, raj = `raj_r7_kA_end.py`, sayeed = `sayeed_r7.py`) plus
19 rivals modelled on the R6 live table (`r6/total_pnl.csv`):

| Rival | Models | Bot |
| --- | --- | --- |
| x_exbig | 8511 (pure exchange, big book, 1st on PnL in R6) | Kalp core, no quotes, γ 0.75, formula book |
| x_flowA | 7882 / 2792 (our engine plus heavy flow) | Kalp core, F2 flow budget |
| x_port | our R6 submission, ported to R7 | `kalp_r7_port.py` |
| x_exrace, x_racer | 3962, 1960 | Kalp core racers on the legs |
| x_bal, x_flowheavy | 7114 / 5709, 7669 | Kalp core balanced; F3 flow |
| x_wild | 7532 / 6522 (exchange losers) | racer with γ 0.25, no limit prices |
| x_flowdealer, x_flowbuy, x_flowbuy2, x_flowthru, x_hedgeall | flow teams without a book, from careful to reckless (9786, 4860, 2152) | Kalp core variants |
| x_impact*, x_starter* | teams running the organisers' examples | `examples/impact_dealer.py`, `r7/r7_participant.py` |

The other fields: `crowded` has 12 alpha-book rivals. In `sayclone`, four book rivals run Sayeed's design. `light` has 3 book rivals.

## 3. Baseline: the team's R7 bots in the 23-team arena (32 x 400 intervals, seeds 50000, `results/base_r6like.*`)

| Bot | PnL / session | p(loss) | Fills | Notional | Exchange impact | Points |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **sayeed_r7** | **92.7k** | 0.00 | 6,174 | 18.2M | 203k | **5,000** (1st in all three) |
| x_exbig (8511-like) | 47.7k | 0.03 | 0 | 0 | 157k | 2,287 |
| raj_r7_kA_end | 6.7k | 0.50 | 948 | 4.2M | 240k | 4,178 (bootstrap 3,371) |
| x_port (R6 final ported) | 8.0k | 0.47 | 753 | 2.9M | 238k | 3,974 |
| **kalp final (3089_round7.py)** | **1.2k** | **0.47** | 892 | 4.0M | 237k | 3,790 (bootstrap 2,042: eligibility at risk) |

- Every bot on Kalp's engine pays ~237k of impact per session in this field: it buys from a screen that the crowd has
  already pushed, and it fades the other clones.
- Sayeed's book measures its gain from the screen, so it never chases a pushed price and sells into overshoots. It paid
  the least impact per unit (0.48 vs 0.56-0.62), traded the most and never lost a session (worst +3.4k), using about 1/7
  of the CPU.
- **Decision: harsh_r7_v1 is built on Sayeed's architecture**, not Kalp's.

## 4. What harsh_r7_v1 changes, and the screens that chose it

Screens S1-S3: 16 x 400 intervals, the R6-like field (three halted / no-fill naive rivals dropped), harsh variants added to
the same sessions. Differences are paired, vs the harsh base of that arena. These fields hold 5-6 Sayeed-style bots, so
every PnL is much lower than in the baseline: it is the crowded-by-our-own-design stress case.

| Change | Arena | PnL diff (se) | Fills diff | Verdict |
| --- | --- | ---: | ---: | --- |
| intra-interval gap trading (`gap_k` 0.5) | S1 | −9.3k (2.9k) | −168 | rejected (also −3.6k solo) |
| smaller book (γ 2.0) | S1 | −6.8k (2.9k) | +188 | rejected |
| heavier flow budget (loss_frac 0.7, boost 40) | S1 | −7.4k (2.8k) | +345 | rejected |
| **book inventory skew 5 bps** (`book_skew_bps`) | S2 | **+6.0k (3.5k)** | +218 | **adopted**; sd 34k vs 41k, worst session −35k vs −60k; solo +1.9k |
| book orders in 3 same-limit chunks | S2 | +1.9k (3.7k) | +43 | not adopted (noise) |
| larger book (γ 1.2) | S2 | +2.7k (3.5k) | +209 | not adopted (noise) |
| rival-aware flow controller (`flow_adapt`) | S3 | −10.0k (4.3k) | +1,037 (+31 %), notional +28 % | **adopted** (points; see below) |
| (for reference) harsh with the skew vs Sayeed's bot | S3 | **+18.2k (4.3k)** vs Sayeed | +231 | the skew is most of the gap |

**The flow controller** (`flow_adapt`, S3: 4,787 points vs 4,686 for the same bot without it) is a points decision, not a
PnL one:
- **The fact it uses.** Live, every `on_customer_result` carries the winning dealer's id (`rfq/runner.py`), so the bot
  tracks each rival's fills, notional and flow value (edge vs our fair + the move we expect against the filler).
- **Who counts.** A rival is "plausibly eligible" unless its flow loses more than 1.5x what we make outside flow.
  Volume and orders are ranked only among positive-PnL teams.
- **How it moves the budget.** The share of our running profit that flow may cost moves between 0.2 and 0.6:
  - up when a plausibly eligible rival leads us (or is within 15 %) on fills or notional;
  - down when we lead by more than 30 %.
- **Tilt.** A tilt moves the bonus toward whichever ranking (orders or volume) is weaker.
- **What it cost in S3.** The rivals it chased were harsh and Sayeed themselves, so it spent at its cap. A field with weak
  flow rivals makes it spend less than the fixed 0.35, and gain PnL.
- **Why PnL can't go negative.** The total flow cost stays capped at 0.6 x the positive running profit + 5 per interval.

Always on (no PnL effect in the sim, live safety):
- BLAS pinned to one thread before numpy is imported (round7 E48: threaded BLAS made calls 10x slower on a shared CPU).
- `hedge()` trades back anything already beyond an INTERVAL limit mid-session. Sayeed's `hedge()` was idle until the last
  4 intervals, so a late or rejected batch would pay the interval penalty every interval. Pre-flight: "hedge() beyond a
  position limit: 1 trades" (Sayeed: 0).
- Train-half constants (section 1).

Why the book skew helps: position limits bind. In a solo 200-interval run, 35-50 % of formula products and ~20 % of
independents sat at ≥ 90 % of their interval limit at any time, so stale positions from old signals blocked new ones. The
skew removes up to 5 bps of gain at the full limit: near the limit the book buys less in that direction and gives the room
back sooner.

## 5. Final test (never-seen data; the bot file is identical in code to `snap/h_final.py`)

### 5a. Synthetic, fresh seeds

Full R6-like field, all 4 team bots + 19 rivals. 16 x 400 intervals, seeds 90000, full-history generator (`--gen r7`).
Files: `results/final_r6like.*`.

| Bot | PnL / session | sd | Worst | p(loss) | Fills | Notional | PnL / vol / ord rank | Points | Bootstrap points (sd) | P(1st) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| **harsh_r7_v1** | 57.9k | 27.8k | **+6.1k** | **0.00** | **5,204** | **15.4M** | 2 / 1 / 1 | **4,787** | **4,801 (60)** | **0.97** |
| sayeed_r7 | 63.4k | 35.2k | −12.2k | 0.06 | 4,130 | 14.2M | 1 / 2 / 2 | 4,787 | 4,774 (60) | 0.03 |
| x_exbig (8511-like) | 25.8k | 32.9k | | 0.25 | 0 | 0 | 3 / - / - | 2,084 | | 0 |
| kalp (3089_round7.py) | −13.2k | 28.5k | −58.4k | 0.69 | 813 | 3.8M | ineligible | 0 | 122 | 0 |
| raj_r7_kA_end | −11.6k | 28.1k | −46.2k | 0.69 | 721 | 3.4M | ineligible | 0 | 174 | 0 |

Paired vs harsh, same sessions:
- **Sayeed:** −5.5k PnL (se 4.7k: a tie), −1,074 fills, −1.26M notional.
- **Kalp:** −71.1k PnL (se 5.8k).
- **Raj:** −69.5k (se 4.8k).

What drives these numbers:
- harsh pays less impact per exchange unit than Sayeed (0.52 vs 0.57).
- The flow controller spends to lead the flow rankings: about 29k of flow edge a session. That is why its PnL sits a
  little under Sayeed's here, where Sayeed is the flow rival it chases.

### 5b. Real held-out history

The 23-team arena on intervals 151-289 of the R7 history: real prices and real RFQs, one 139-interval path; the 8 seeds
vary only customer limits and call order. Files: `results/final_holdout.*`.

| Bot | PnL / session | Fills | Notional | vs harsh (se) |
| --- | ---: | ---: | ---: | ---: |
| **harsh_r7_v1** | **−1.4k** | 1,431 | 4.10M | |
| sayeed_r7 | −4.1k | 1,422 | 3.85M | −2.8k (2.2k) |
| x_exbig | −14.5k | 0 | 0 | −13.1k (2.6k) |
| raj_r7_kA_end | −35.0k | 356 | 1.50M | −33.6k (3.2k) |
| kalp (3089_round7.py) | −41.1k | 448 | 1.86M | −39.7k (3.5k) |

- On this real path, with 10 alpha-book bots racing the same signal, every book trader loses. harsh loses least.
- The only "eligible" team was a starter variant at +0.1k, so the points column is meaningless here.
- On this same half, Kalp's bot alone against a stand-in field made 82.7k (`round7/HOLDOUT_RESULTS.md`). The loss is
  crowding, not a dead signal.
- The ranking of the team's bots holds on real data: harsh ≥ Sayeed >> Kalp ≈ Raj.

## 6. Risks and what the arena cannot tell

- **Crowding sets the absolute PnL, not the bot.** These fields are probably harsher than live:
  - Our R6 submission (Kalp's engine) made 106k a session live in R6, but −13k in this arena. So the R6 live field
    crowded the exchange less than the 9-10 Kalp-engine bots here.
  - If live R7 is as crowded as the holdout run, average PnL could sit near 0, which is the eligibility cliff.
  - harsh had the best worst case in every arena. Synthetic final: worst session +6.1k, no losing session in 16.
- **Flow controller assumptions.**
  - It relies on `winner` in live results. It is in `rfq/runner.py`; without it the controller stays at the fixed 0.35
    budget share, which is Sayeed's behaviour.
  - Rivals' eligibility is a guess: a rival counts unless its flow loses more than 1.5x our non-flow profit.
- **Uninformed customers live** were not re-tested for harsh. The signal gate is Sayeed's: −9.5k solo in his test at
  loss_frac 0.6.
- **The first `quote()` of an interval returns `{}`** (the portfolio does not include the fills yet), so pre-flight reports
  "priced 0 of 100 sample orders". Live, `quote()` is called again on every price update.
- **Sample sizes are modest:** screens 16 x 400; final 16 x 400 + 8 replay seeds of one path. Differences under ~2 se were
  not acted on.
- **Not run (time):** the `crowded`, `sayclone` and `light` fields, a real-time demo through the organisers' runner, and the
  `--rfq-mode max` timing demo. Pre-flight passes, and its 280-RFQ `quote()` ran. Bot CPU is 20 s per 400-interval session
  (Kalp's: 60-95 s).

## 7. Commands

```bash
python round7/harsh/embed_harsh.py                                    # constants from the training half (rewrites the bot's block)
python -m round7.harsh.arena23 --field r6like --sessions 16 --intervals 400 --seed 90000 --gen r7 --out round7/harsh/results/x.json
python -m round7.harsh.arena23 --field r6like --gen holdout --sessions 8 --intervals 139 --seed 91000 --out round7/harsh/results/h.json
python -m round7.harsh.show round7/harsh/results/x.json --vs harsh --bots harsh,kalp,raj,sayeed
PYTHONIOENCODING=utf-8 python r7/r7_demo.py --bot round7/harsh/harsh_r7_v1.py --check-only
# v2 tools (output in round7/harsh/results/v2/, workers at below-normal priority)
python -m round7.harsh.seats --name s --sessions 8 --intervals 400 --seed 99000 --gen r7      # 4 team bots, fixed seats rotated
python -m round7.harsh.seats --name s --design williams --slot bhavay --variants '{"v": ["round7/harsh/harsh_r7_v2.py", {}]}'
python -m round7.harsh.bench2 --name a --variants @round7/harsh/results/v2/a1_variants.json --gen r7train --sessions 12
sh round7/harsh/confirm_v2.sh                                           # v2's confirmation on unseen data (not run yet)
```

Before submitting:
- copy the bot to `3089_round7.py`;
- re-run the pre-flight;
- ideally run one real-time demo against a teammate's bot.
