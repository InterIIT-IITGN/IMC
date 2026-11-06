# Round 5: Harsh's two strategies (branch `r5_harsh`)

Live spec (organisers): **100 intervals, 150 RFQs per interval, 1,000 sessions**, 300 products (50 base P001-P050, 250 formula),
P = 1,000 (PnL 1,000, customer notional 500, customer orders 500; quadratic PS rule, positive average PnL gate).

| File | What |
| --- | --- |
| `harsh_r5_v2.py` | **Strategy A**: alpha book + rank-aware shadow-price flow buying (fills undone at once) |
| `strategy_r5_v2.py` | **Strategy B**: alpha book + alpha-priced flow; aligned fills held past the limit until just before the next check |
| `*.template.py`, `build_constants.py`, `build_bots.py` | sources; constants (rules, base tick sd, gap sd) from TRAIN rows 0-1800 only |
| `flow_study.py`, `flow_base.py`, `flow_map.py`, `flow_fit.py`, `flow_profile.py` | customer-impact analysis (train; dev for confirmation) |
| `synth.py` | synthetic sessions at the live spec with causal customer impact |
| `evalr5.py` | evaluation: solo / arena (with teammates' bots), 23-team points under weak / mixed / strong rival-PnL scenarios |
| `ref_alpha.py` | frozen early alpha book (20-tick impact model) used as the "strong rival" PnL reference |

Data policy (`round4/DATA_POLICY.md` split): fit on rows 0-1800, select on dev rows 1900-2400, **rows 2401-3000 (test) never used**.
Simulator: Kalp's `round5/sim/engine.py` (cross-checked against the organisers' engine to the cent) and his R4-calibrated field.

## 1. What R4 says about the points split

R4 (P = 1,000, 23 teams): the four PnL leaders (7669, 2152, 9786, 4389: 237-240k/session) were pure formula-gap arbitrageurs with 139-1,529
customer fills. The winner 5709 was **8th in PnL (181k) but 1st in orders and 4th in volume** (1,362 points). We were 19th in PnL (120k) with
2nd-3rd flow: our flow cost ~43k/session and our arb ran ~60k below the leaders. Lessons: (1) every rank step at the top of PnL is ~80 points,
(2) orders are the cheapest points (cost per order ~20 on small RFQs on cheap products), (3) volume is decided on the most expensive products and
is costly, (4) the arb is non-competitive (exchange fills at the reference price, no impact), so PnL rank among good bots is decided by what
*else* they extract.

## 2. What the R5 data says (train rows only; dev rows to confirm)

1. **Formula gap**: exchange - resolved formula is AR(1) ~0.93/tick, mean ~0, sd grows with depth (EDA). A bang-bang at +-limit on the gap
   alone makes ~600k/session on train windows (100 intervals).
2. **Customer impact is the dominant PnL source.** Three smart ids (TC8R, BL2Y, PG1H) and three dumb ids (YK3S, VN9G, MW1V) move prices.
   The move starts at the interval start (when RFQs are broadcast), builds **linearly for ~20 ticks, then is permanent** (`flow_profile.py`:
   coefficient 0.28 / 0.58 / 0.78 / 1.05 / 1.0 at +5 / +10 / +15 / +20 / +60 ticks). It acts on the **base legs**: each base leg of the
   RFQ's product moves by about `g(size) x leg tick sd x sign(resolved weight)` (best of six mappings on train and dev, `flow_map.py`),
   g = 0.05 / 0.17 / 0.35 for sizes 2 / 4 / 10 (`flow_fit.py`). UD5M and the other five ids carry nothing reliable.
3. On dev rows the impact is a little stronger and longer-lived than on train, so the bots assume a 30-tick life and learn a second, slow
   (60-tick) kernel online.
4. Expected PnL is linear in each product's position and limits are per product, so the PnL-optimal book is **+-limit in the sign of each
   product's expected move**, with a fee/noise hysteresis. Over 1,000 sessions variance does not matter for the ranking.

Alpha book alone (quoting off): train windows **~1.69M/session** (gap only: 0.60M); dev windows (45 intervals) 0.99M vs 0.34M gap only.
Customer types permuted at random (robustness): online learning recovers 1.0-1.36M (gap only 0.53M; frozen wrong prior 0.41M).

## 3. The two strategies

Both share the signal (it is what the data shows) and differ in how they treat customer flow.

**Alpha book (both).** Every price update: fair = resolved formula on base prices (rand at midpoint); gap = price - fair.
Remaining customer-impact drift of each base = sum over the last intervals' RFQs of `w[customer] x g(size) x side x sign(W) x leg sd x
(1 - age / 30)` plus a slow 60-tick kernel, with per-customer weights re-estimated every tick by ridge RLS on the realised base moves
(prior = the train fit). Expected move of product i = `W_i . drift - gap_i`. Target = +-interval limit in its sign, flipped only when it
beats `1.5 x fee + 0.25 x gap sd` (formula) / `1.5 x fee + 0.3 x tick sd` (base). Closing window: formula products to -sign(gap) x end
limit (captured at settlement), bases clipped to the end limit.

**A: `harsh_r5_v2.py`, points buyer.** Each RFQ is worth `lam_o + lam_v x notional - fee - one-tick drift`. The winning subsidy
distribution per (log-price bucket, size) is learnt from every `customer_result` (we see every winning price); the bot bids the quantile
that maximises P(win) x (value - subsidy). Shadow prices decay while we lead the best plausibly eligible rival by 10% in that ranking
(no paying for a rank we hold); a spend cap (`spend_frac` of gross PnL) is the backstop. Fills are undone at the next price update.

**B: `strategy_r5_v2.py`, alpha-priced flow.** Customer fills are not limited, and limits are only checked at interval boundaries, right
before matching. A fill on the side the book already wants is extra exposure that B keeps until 7 updates into the next interval (6 for
high-penalty products), then trims to the limit before the check. Each RFQ is valued at `units x expected move over that hold` (aligned)
or `-(fee + one-tick drift)` (not aligned), plus the same order / notional shadow prices. Dumb customers' RFQs are aligned with their own
impact, so B wins them with positive expected PnL, and its notional costs much less than A's.

## 4. Results (paired sessions; 23-team points, quadratic rule)

Rival-PnL scenarios (multiples of REF = a strong flow-alpha book, `ref_alpha.py`): **weak** (nobody uses the flow, 0.4x), **mixed**
(three flow teams at 0.95/0.9/0.8x minus their flow cost), **strong** (six flow-buying teams at 0.85-1.0x), **elite** (five pure-PnL teams
at 0.9-1.0x, like R4's leaders). Arena = our bot, Kalp's final R5 bot and Bhavay's final R5 bot in the same sessions, plus the
R4-calibrated field scaled x1.5 (rivals 50% more generous than R4).

| Test | Bot | weak | mixed | strong | elite | ranks p/v/o (strong) | PnL/session | orders | notional | giveaway |
| --- | --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| synth live spec, field x1.5 | **B** | 2000 | 2000 | 1756 | 1612 | 4/1/1 | 1.30M | 2,636 | 75.2M | 382k |
| | **A** | 1841 | 1841 | 1841 | 1454 | 1/5/1 | 1.48M | 2,786 | 20.7M | 169k |
| | Kalp final | 1535 | 1302 | 1104 | 1166 | 8/8/4 | 0.96M | 1,848 | 7.9M | 57k |
| | Bhavay final | 695 | 664 | 655 | 664 | 22/6/5 | 0.37M | 1,459 | 16.7M | 135k |
| dev replay (real rows 1900-2400, 45 int.) | **B** | 1872 | 1872 | 1872 | 1791 | 2/1/2 | 0.87M | 1,495 | 28.1M | 159k |
| | **A** | 1957 | 1957 | 1957 | 1872 | 1/2/1 | 0.88M | 1,613 | 19.8M | 126k |
| | Kalp final | 1261 | 1040 | 853 | 911 | 9/8/10 | 0.50M | 42 | 1.8M | 4k |
| mirror (B + B clone + A + Kalp, x1.5) | B | 1750 | 1750 | 1518 | 1382 | 5/4/2 | 1.30M | 3,411 | 53.3M | 368k |
| | A | 1659 | 1659 | 1659 | 1415 | 1/8/3 | 1.52M | 1,969 | 8.1M | 126k |

Robustness (solo, field x1.5, before the warm-up fix): customer types permuted B 1872/1830/1830/1640 vs A 1878/1841/1806/1841;
impact x0.5 B 1872/1629/1439/1421 vs A 1917/1841/1640/1491; **no impact at all** B 201k PnL (1832/1832/1669/1463) vs A 221k
(1874/1874/1836/1487): both stay well above the eligibility gate in every case.

Shadow-price sweep (B, synth, field x1.5, vs Kalp + Bhavay; weak/mixed/strong/elite): lam_o 70 / lam_v 25 bps / cap 0.25:
1878/1878/1793/1491; **80/35/0.30: 1957/1957/1872/1570**; 60/45/0.30: 2000/2000/1756/1612; 100/30/0.30: 1878/1878/1793/1491;
hold x1.3 and rank margin 0.2 no better. Defaults: B 70/40/0.30, A 70/25/0.25.

Alpha-book tuning (quoting off, train / dev): impact life 20 -> 30 ticks +2% / +12%; k_flow 1.2 +0.3% / +1.9%; thresholds and size
fraction are at their optimum (size_frac 0.8 costs 20%).

## 5. Verdict

- **Both bots beat every teammate R5 bot by 300-1,200 points** in every test: their PnL is 1.5-1.9x Kalp's and 4x Bhavay's.
- **A (`harsh_r5_v2`) vs B (`strategy_r5_v2`) is close.** B buys notional ~3x cheaper and wins volume when rivals fight for it
  (synth arena +98 points over A); A spends less, keeps PnL rank 1 more often and is better on the real dev rows (+84), in the mirror
  test, when the impact is weaker and when R4-style pure-PnL leaders return (elite). Averaged over all tests A is ~40 points ahead,
  within noise. (Superseded by the 23-bot arena in section 6: **B is the recommended submission.**)
- Pre-flight passed for both (`python r5/r5_demo.py --bot round5/strategies/<bot>.py --check-only`). Organisers' demo, 10 intervals:
  752 orders, +84k, 0 rejects, 0 late messages, 0 penalties. Max call 17 ms (single process).

## 6. 23-bot arena (every team a real bot, same sessions, no statistical field)

`round5/arena23/arena23.py`: our two bots, every R5 bot on the team branches (r5_kalp final + v1, bhavay_r5 final (= v1),
raj_r5 v1 + v2, Kalp's patched raj v2), and 15 labelled archetypes for the other teams (R4-style gap arbs, order farmer,
volume sniper, a "flow-war" bot = B with lam 150/60 and cap 0.5, pure-PnL flow-alpha books, team-bot parameter variants,
organisers' starter and example dealers). Full tables: `round5/arena23/results_synth.txt`, `results_replay_dev.txt`.

| Team | synth live spec (24 sessions) | ranks p/v/o | PnL/session | dev replay (16 x 45 int.) | ranks p/v/o | PnL/session |
| --- | ---: | --- | ---: | ---: | --- | ---: |
| ARCH flow-war (B, lam 150/60) | **1682** | 5/1/1 | 1.45M | **1834** | 3/1/1 | 0.90M |
| **B strategy_r5_v2** | **1671** | 4/2/2 | 1.53M | **1830** | 2/2/2 | 0.92M |
| **A harsh_r5_v2** | 1492 | 3/8/3 | 1.71M | 1554 | 1/9/5 | 0.96M |
| ARCH flow-alpha 20t + flow | 1236 | 2/12/10 | 1.80M | 1127 | 4/10/10 | 0.90M |
| ARCH kalp c_o20 beta20 | 1001 | 7/9/8 | 1.12M | 1030 | 7/8/8 | 0.52M |
| kalp_final (r5_kalp) | 867 | 6/11/14 | 1.13M | 887 | 6/11/13 | 0.52M |
| bhavay_final (bhavay_r5) | 872 | 15/5/4 | 0.45M | 801 | 15/5/6 | 0.28M |
| raj_r5_v1 (raj_r5) | 777 | 17/4/6 | 0.31M | 877 | 16/4/4 | 0.14M |
| kalp_r5_v1 (r5_kalp) | 473 | 11/15/15 | 0.64M | 461 | 12/14/14 | 0.32M |
| raj_r5_v2 (raj_r5) | 0 | ineligible | -30.0M | 0 | ineligible | -8.1M |
| raj_r5_v2_fixed | 0 | ineligible | -349 | 0 | ineligible | -1.3k |

Both halves of each run give the same ranking. **In a full 23-team field B beats A by ~180-280 points**: A's PnL lead (1st-3rd)
is worth less than B's 2nd places in volume and orders. B is beaten only by a more aggressive copy of itself, by 4-11 points.
Every team-branch bot finishes 400-1,000 points behind B. **Updated recommendation: submit B (`strategy_r5_v2`).**

## Commands

```bash
python round5/harsh/build_constants.py && python round5/harsh/build_bots.py
python round5/harsh/evalr5.py round5/harsh/strategy_r5_v2.py round5/arena/bots/kalp_r5_final.py --labels B,kalp --mode arena --source synth --sessions 12 --field 1.5
python round5/harsh/evalr5.py round5/harsh/harsh_r5_v2.py:'{"quote_on":false}' --source replay --rows 1900,2400 --intervals 45 --sessions 12 --noref
python round5/harsh/flow_profile.py 0:1800
```

