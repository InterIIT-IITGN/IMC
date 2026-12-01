# Round 9, new method: post-batch overshoot fade (2026-11-30, branch `raj_r9`)

Baseline: raj_v3 (`round9/final_submission/3089_round9.py`, PR #29). New bot: `round9/strategies/raj_r9_fade.py`, built by
`round9/strategies/make_fade.py` from the baseline + one new module. With `fade_k=0` it is the baseline byte for byte.

## 1. Where the baseline's money comes from (real-time sessions, field B)

`round9/analysis/bt_decomp9.py` (per session): the exchange book is the PnL; customer flow is about break-even and is bought for points.

| raj_v3, field B (9 sessions) | notional | net |
| --- | ---: | ---: |
| exchange book | 170M | ~+112k |
| customers (smart / normal / dumb) | 21M | ~+2k |

## 2. What happens at the interval open (exact clean prices)

`round9/analysis/batch_diag.py` regenerates each session's clean price path from its seed (the generator's prices without
anyone's impact). It gives, for every exchange fill, the exact outstanding impact on the screen, X = log(screen / clean), and the
clean move afterwards, so there is no reconstruction and no settlement noise. Each interval's rows are anchored on its own
first fills: 95-97 % of them land on row 0, and the session clock drifts ~2 ms per interval.

**The open is one batch.** About 14 signal traders send their book within ~0.75 s of the first fill, in random order. raj_v3
lands ~8th on average and is first ~5 % of the time. ~97 units on the same product and side trade ahead of each of its units.

raj_v3's book fills by arrival rank (field B, 4 sessions, bps, + = good for us):

| rank | units / session | impact paid | walk | clean move 1 interval | clean move 5 intervals |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1st | 35k | −3.9 | −7.6 | +6.4 | +29.3 |
| 2-4 | 120k | −14.1 | −4.1 | +7.7 | +37.0 |
| 5-9 | 155k | −23.5 | −1.3 | +9.2 | +42.1 |
| 10+ | 146k | −22.2 | −1.0 | +5.9 | +45.0 |
| all | 456k | −19.1 | −2.4 | +7.5 | +40.6 |

The net 5-interval markout after fee is +16 to +20 bps at every rank: late fills pay more impact but are selected (only the
strong signals still pass the limit price). **Speed is not worth chasing.**

**After the batch:** the screen's push in the crowd's direction against the clean move that follows (field B, 4 sessions):

| push after the batch | (interval, product) / session | mean push | clean move, 5 intervals | push − move |
| --- | ---: | ---: | ---: | ---: |
| 0-10 bps | 12.7k | 5.2 | 9.9 | −4.7 (follow) |
| 10-25 | 29.4k | 18.9 | 25.0 | −6.1 (follow) |
| 25-50 | 29.1k | 35.4 | 30.7 | +4.7 |
| **50+** | **8.8k** | **65.7** | **38.5** | **+27.3 (fade)** |

The crowd is right about the direction: its push predicts the move, as the cumulative crowd flow does in Neuman & Voß's
crowd model. Beyond ~50 bps, though, it overshoots by ~27 bps. A unit sold into such a push and held (settlement is at the
clean fair) is worth ~+27 bps before fee and walk. Upper bound, ignoring limits and other faders: fading each push back to
35-50 bps is worth +240k to +340k a session of gross markout in this field.

Field A has the bots that trade inside the interval (best_r9, harsh_v1, the gap trades). Their trades after the batch FOLLOW
the push: they pay −29 to −34 bps of impact for a +28 to +31 bps move, about zero before fees. That is the wrong side of the
same fact.

A correction found on the way: under pandas 3, `to_datetime(...).astype("int64")` is in milliseconds, so every "seconds
after the open" figure from the R8 scripts run outside their Docker image (pandas 2.2) was wrong, e.g. "all trades in 0-0.1 s".
The R9 scripts now convert unit-safely.

## 3. Literature

- Brunnermeier & Pedersen, *Predatory Trading* (J. Finance 2005): when many traders must trade the same way, others trade
  ahead and then provide liquidity back at the overshoot. The predator's profit comes from the prey's impact, not its own.
  Our book trades with the crowd at the open (sometimes ahead of it); the fade gives liquidity back where the crowd overshot.
- Schied & Zhang, *A market impact game under transient price impact* ([arXiv 1305.4013](https://www.arxiv.org/pdf/1305.4013)),
  Strehle ([arXiv 1609.00599](https://www.arxiv.org/pdf/1609.00599)), Campbell & Nutz, *Optimal execution among N traders with
  transient price impact* ([arXiv 2501.09638](https://arxiv.org/abs/2501.09638v2)): N-trader Obizhaeva-Wang games have block
  trades and, for small instantaneous costs, "hot-potato" round trips, so equilibria include trading against the others'
  transient impact.
- Neuman & Voß, *Trading with the crowd* ([arXiv 2106.09267](https://arxiv.org/pdf/2106.09267)): agents sharing a predictive
  signal with aggregated transient impact; the cumulative order flow becomes an endogenous signal used by all. Here the push
  predicts the move (rows above) but over-reacts at the top.
- Lehalle & Neuman, *Incorporating signals into optimal trading* (Finance Stoch. 2019, [arXiv 1704.00847](https://arxiv.org/pdf/1704.00847v2.pdf));
  Neuman & Voß, signal-adaptive trading with transient impact ([arXiv 2002.09549](https://arxiv.org/abs/2002.09549v3)).
- Live evidence: R6's 1st on PnL (8511) earned +160k of faded impact; R7's 5709 traded toward a clean fair all interval
  (`round8/LIVE_SESSIONS_ANALYSIS.md`).

(arXiv cannot be reached from this container; summaries are from the abstracts.)

## 4. The module (`_fade` in `raj_r9_fade.py`)

From `hedge()` (every price update), once our book for the interval has gone out, at most every `fade_every` = 0.3 s:
- X = log(screen / fair) per product. The fair is the bot's own robust fit over all 300 screens, with our impact (acks) and the
  tracked rivals' impact removed. alpha = β·M, the expected move still to come (the signal the quotes use).
- Trade only **against** the displacement: sign(alpha − X) = −sign(X), and only where |X| ≥ `fade_min_bps` (40).
- Size: `fade_k` (0.5) × liquidity × (|alpha − X| − fee − `fade_margin_bps` (6)) lots, ≤ `fade_max_lots` (40), within the
  book's worst-case interval and group limits.
- Limit price: give back at most `book_lim` (80 %) of the expected gain, as the book does.
- Fades keep their own 2 s reservation of limit room (`fade_ttl`). The shared in-flight counters are read by the quotes and only
  reset at the next book, so a rejected fade would otherwise starve the quotes. The first smoke run showed this: −30 % of orders.
- In the closing window and beyond interval limits the baseline's logic is unchanged.

## 5. Tests (real-time backtester only)

Field C (`round9/fields/bt9_c.json`, seeds 972000.., 3-session tracked blocks):
- **Bases and rivals:** raj_v3, harsh_v2 and v2_qpos, as in field B.
- **Field B's raj_v3 variants:** raj_g25, raj_skew30 and raj_ob10.
- **Fade variants:**
  - `fade` (defaults: 40 bps, margin 6, k 0.5);
  - `fade_agg` (30 bps, margin 4, k 1.0).
- **Fillers:** the 6 crowd bots and 9 impact dealers.

Smoke runs (24 and 30 intervals) were clean: no errors, stops or breaches, and normal customer orders.

### Field C, 3 sessions (2026-12-01)

PnL paired vs raj_v3: fade +14.9k (t +4.1, 3/3 ahead), fade_agg −2.6k (t −0.2); on the R7 live table fade +317, fade_agg
+37 points. Every session healthy (no breaches, halts or stops).

The PnL differences are mostly noise (the book's random place in the batch). Splitting each bot's own order batches (first
action of an interval = book, later actions = fades) and valuing the fades on the exact clean prices (impact faded + clean
5-interval move − walk − fee):

| bot | fade units / session | impact faded | walk | clean m5 | value / session |
| --- | ---: | ---: | ---: | ---: | ---: |
| fade (40 bps, k 0.5) | 7.2k | +10.9 | −4.5 | −4.8 | −1.2k |
| fade_agg (30 bps, k 1) | 24.0k | +18.7 | −8.2 | +3.1 | **+15.4k** |

The fade makes money, but far less than the opportunity (40-130k units of pushes beyond 35-50 bps a session). The likely
reason is that the trigger is alpha − X: our expected move for a heavily traded product is about as large as the crowd's
push, because the crowd uses the same estimate, while the clean move that follows is only ~10 + 0.45 × push.
`fade_alpha_w` (< 1) shrinks alpha for the fade decision only.

### Field C, 6 sessions (2026-12-01; `round9/results/bt9_c_report.txt`, `bt9_c_live_points.txt`)

Every session healthy (rc 0, no breaches, halts or stops for our bots). Paired vs raj_v3:

| variant | dPnL | t | ahead | d orders / session | live-table points (d vs raj_v3) |
| --- | ---: | ---: | ---: | ---: | ---: |
| fade (40 bps, k 0.5) | +14.3k | +2.9 | 5/6 | +392 | 4,029 (+338) |
| fade_agg (30 bps, k 1) | -1.1k | -0.2 | 3/6 | -83 | 3,708 (+17) |
| raj_ob10 | +6.2k | +0.8 | 4/6 | +11 | +48 |
| raj_g25 | +1.3k | +0.1 | 2/6 | +121 | +37 |
| raj_skew30 | -2.7k | -0.2 | 3/6 | +198 | +37 |
| harsh_v2 | -12.6k | -1.8 | 2/6 | +148 | -113 |
| v2_qpos | -10.7k | -1.5 | 2/6 | +1,584 | +177 |

The default fade keeps its lead at 6 sessions, but the clean-price valuation at 3 sessions put its own fades at about zero,
so most of the lead is still unexplained (book placement noise or a side effect of the fade on the book). It needs a field
of its own before it can replace raj_v3.

Field D (`round9/fields/bt9_d.json`, after 6 sessions of C):
- **Base and rivals:** raj_v3, raj_ob10, harsh_v2 and v2_qpos.
- **Fade variants:**
  - fade_agg (the control from field C);
  - fade_w06 (alpha weight 0.6);
  - fade_w03 (weight 0.3, trigger 25 bps);
  - fade_w06k5 (weight 0.6, half size).
