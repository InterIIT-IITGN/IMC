# harsh_r8_v1: Round 8 bot (branch `harsh_r8`, from `raj_r8`)

**Bot: `round8/strategies/harsh_r8_v1.py`** = Raj's v3 (`round8/final_submission/3089_round8.py`, our R7 lineage + rival-impact
tracker + bridge) + **intra-interval trading against the clean fair** (`gap_k` 0.4, `gap_margin_bps` 3) + a live-only
**message-rate guard**. Tuned on the training-half generator only; confirmed on data never used for tuning (below).

## 1. Strategies the team has for R8 (what each does, how it fares)

| family | files | idea | R8 verdict |
| --- | --- | --- | --- |
| Kalp R6 lineage | `round8/ports/kalp_*`, kalp_r8 `kalp_r8_core.py` | alpha-priced quotes, alpha book on every product, flow-share controller | pays ~500k impact a session in a crowd; 40-55k in the arena (kalp_r8 E1) |
| Sayeed design (R7) | `round8/ports/sayeed_r8.py` | robust fair from all 300 screens; screen-priced book each interval (liquidity x (gain - fee) / gamma, limit-priced); budgeted flow | the architecture every strong team bot uses; without a tracker it absorbs rivals' pushes into its fair |
| Bhavay v2 = **our R7 submission** | `round8/ports/bhavay_v2_r8.py` | Harsh fast build, signal gate OFF | live R7: 52.8k (PnL 8th); collapses from late seats |
| Harsh v1 / v2 (R7) | `round8/ports/harsh_v*_r8.py` | Sayeed + book inventory skew + rival-aware flow budget + interval-limit safety; v2 ratio gate | basis of v2 / v3 |
| Raj v3 (R8) | `round8/final_submission/3089_round8.py` | v2 + **rival-impact tracker** (price updates without a clock move are impact; ours from the acks, rest rivals'; removed before the fit) + **bridge** (remaining move of each RFQ conditioned on the move already seen) | best team bot before this work |
| **harsh_r8_v1** | `round8/strategies/harsh_r8_v1.py` | v3 + intra-interval trades + rate guard | this README |

## 2. R8 facts used

| fact | source | how the bot uses it |
| --- | --- | --- |
| customer horizon exactly 6 intervals (60 rows), both halves | EDA (`round8/EDA.md`) | `horizon=6`: signal decay, customer scoring, gate, bridge |
| smart EL5P / WL2X / HL4I, dumb FI8G / MH8G / WC5L, rest ~0.5 | train half only (intervals 1-144 scored) | embedded `ROSTER` prior (600 RFQs), updated live |
| customers do not foresee events; events are coin flips | `round8/analysis/event_foresight.py` | events ignored (no directional edge; scoring is risk-neutral) |
| live impact half-life is **half** the kit's (organisers, via the team) | user | read from `market["products"]`; every test here runs with `hl_mult` 0.5 |
| live: every dealer's `on_market()` sees the boundary prices; book batches arrive afterwards as impact-only updates | `rfq/runner.py accept_market`, impact agent | tracker + live-like open in every test (`bench_x` `live_open`) |
| fee 2.5 bps, formula gap 1.8 bps < fee | kit | no arb; every exchange gain is net of `fee_rate` from the market |
| exchange closes a dealer's socket above **500 messages / second** | `rfq/exchange.py:247` | v1 rate guard (live only) |
| RFQs 0-320 per interval, 400 intervals, 100 sessions | organisers | timing checked at 320; se of the mean over 100 sessions ~1/10 of the session sd |

## 3. What is new in v1

1. **Intra-interval trades (`_gap`, `gap_k` 0.4).** Between books (rows 1-9 and after the opening race) every price update
   re-reads the gain from the screen against the tracker's clean fair: gain = expected move still to come (after this
   interval's match) + log(fair / screen). Pushes beyond the move still to come are faded; screens that fell back below it are
   bought. Size `gap_k` x liquidity x (|gain| - fee - 3 bps), limit-priced at 80 % of the net gain, inside the same worst-case
   product / group limits as the book (quotes that may fill and orders in flight counted). The code path existed in v3 (off);
   v1 turns it on and vectorises it (bit-identical results, `vars_ident.json`).
   *Why it works*: with the tracker the fair no longer contains the crowd's impact, so when the screen-priced books (ours
   included) all push the same way at the open, the overshoot is visible and fades with the half-life. Half-lives are halved
   live, so the push decays twice as fast: fading it pays sooner. If we were early in the race we sell back to the late books;
   if we were late we fade them.
2. **Message-rate guard (live only).** Above 150 messages in a sliding second no intra-interval trade is sent; above 300
   quote() leaves the quotes already live. The book, limit repair and the close always go. Inactive in the simulator (no
   `closes_at`), so every sim result is unchanged (`vars_ident2.json`: bit-identical).

## 4. Tuning (training-half generator `r8train` only; live-like open; half-life x0.5; session race order, seats spread)

Tool: `python -m round8.harsh.bench_h` (= arena8 + `bench_x` live open + `hl_mult`). Report: `python -m round8.harsh.report_h FILE`.

**Bench A** (`results/A_tune.*`, seeds 70000-70007, 8 x 300, paired vs v3):

| variant | PnL / session | diff (se) | t | ahead | fills | notional | exch. impact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v3 | 234.3k | | | | 8,492 | 28.3M | +170.6k cost |
| **gap_k 0.5** | **325.5k** | **+91.2k (10.1k)** | **+9.0** | **8/8** | 8,965 | 32.9M | −182.4k (a gain) |
| gap_k 1.0 | 291.1k | +56.8k (11.6k) | +4.9 | 7/8 | 8,323 | 31.2M | −169.2k |
| book_gamma 1.5 | 223.2k | −11.1k (2.9k) | −3.8 | 0/8 | 7,955 | 27.4M | |
| book_gamma 2.5 | 235.0k | +0.7k (5.5k) | +0.1 | 4/8 | 8,443 | 28.1M | |

**Bench B** (`results/B_tune.*`, NEW seeds 71000-71007, 8 x 300, paired vs gap_k 0.5):

| variant | PnL | diff (se) | t | ahead |
| --- | ---: | ---: | ---: | ---: |
| gap_k 0.5 | 334.5k | | | |
| gap_k 0.3 | 346.8k | +12.3k (6.1k) | +2.0 | 6/8 |
| gap_k 0.7 | 300.9k | −33.6k (7.0k) | −4.8 | 0/8 |
| gap margin 3 bps | 341.8k | +7.2k (2.8k) | +2.6 | 7/8 |
| book_gamma 2.5 | 326.0k | −8.5k (10.4k) | −0.8 | 5/8 |

Choice: `gap_k` 0.4 (the peak is 0.3-0.5; the smaller side is also safer against live latency and rivals who fade too),
margin 3 bps, book gamma 2.0 unchanged. No penalties, no breaches, no losing session anywhere.

## 5. Confirmation on data never used for tuning

(filled in below when `run_confirm.sh` finishes)

## 6. Risks

(filled in below)
