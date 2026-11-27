# Live session logs, Rounds 7 and 6: what the leaders did, what we did, what it means for R8 (E13, 2026-11-25)

Sources: the organisers' per-session logs, `r7/sessions.zip` (100 sessions, 89 GB unzipped) and `r6/sessions.zip` (100
sessions, 116 GB, read from the zip). Each session holds every trade of every team (customer and exchange, with the screen
price at the fill), every RFQ with its winner and fill price, every published price version, settlement prices, breaches.
Raw data stays outside the repo (`~/imc_r8/live_sessions/`). Scripts in `round8/analysis/live/`:

| script | what |
| --- | --- |
| `extract.py` | per session: PnL decomposition per trade, customer flow by customer, exchange timing, positions, equity path (one pickle per session, ~5 MB) |
| `aggregate.py` | the tables: `summary_r7/tables.md`, `summary_r6/tables.md` (+ CSVs) |
| `calib_cap.py`, `calib_halflife.py` | the live (hidden) impact cap and the impact decay, fitted to the fill prices |
| `bt_decomp.py` | the same decomposition on our real-time backtester sessions (`summary_bt_e12.md`) |

```
docker run --rm -v $PWD:/work -v ~/imc_r8/live_sessions:/live -w /work imc-r8-sim python round8/analysis/live/extract.py \
    --round r7 --src /live/r7/unzipped/sessions --out /live/derived/r7 --jobs 10            # 3.5 min for 100 sessions
docker run ... python round8/analysis/live/aggregate.py --round r7 --derived /live/derived/r7 --out round8/analysis/live/summary_r7
```

## 0. Method, and how far to trust it

**PnL identity (exact).** Positions start at 0 and settle at S, so PnL = Σ sgn·q·(S − p) − fees − penalties over every fill.
The per-team check reproduces `final_pnl.csv` to the cent in every session. Each fill's S − p splits into three parts:

- **slip** = ref − p, where ref is the screen at the fill. For customers it is the edge given vs the screen; for exchange
  orders it is the walk-the-book cost (≤ 0).
- **prem** = F̂ − ref, where F̂ is the estimated fair (screen without anyone's impact). It is the outstanding impact paid
  (negative) or faded (positive).
- **alpha** = S − F̂: the fair move from the fill to settlement.
- Markouts **m_h** = fair move from the fill to h interval closes later. These are much less noisy than alpha, because
  alpha carries the whole rest of the session's random walk.

**Fair estimate F̂ = ref·e^(−X).** X is the outstanding log impact, rebuilt from every team's exchange fills as the engine
does it: each order adds ±q/k, decays with the product's half-life, and is clipped to the hidden cap. `calib_cap.py` fits the
cap to the fill prices: for each candidate cap, predict every exchange fill price by walking the book from the rebuilt X.

| | R7 live | R6 live | demo / our backtester |
| --- | --- | --- | --- |
| impact cap range (log, interpolated on log k, `kit/round_kit.py caps_for`) | **0.002 - 0.010** | **0.002 - 0.012** | 0.003 - 0.012 |
| fill-price error at the best fit | 0.06-0.07 bps | 0.09 bps | |

Without a cap the error is 0.57 bps and X averages 74 bps; with the fitted cap it is 14-16 bps. The cap binds all the time,
since lots beyond it fill at the capped price. Confidence: high. The fit is sharp, and three R7 sessions give the same range.

**Impact decay.** The best single-exponential fit gives live R7 a half-life of **0.65x the kit's mean (median per product)**.
The parent session asked for this measurement. The control is a backtester session run on the kit's engine with
**known** kit means and lognormal sigma 0.4. The same fit returns 0.65-0.8x there too (errors 0.079 / 0.080 bps), because
random per-trade half-lives make the sum decay faster at first. Live R7 has a little more mass below 0.65 (17 % of products
best at 0.5 vs 4 % in the control). So live decay is **about the kit's, at most ~15-20 % faster. "Half the kit's" is not
supported.** Kalp's session found 0.7-1.0x for R7 and 0.9-1.5x for R6 with another method (`hl_estimate.py`).
`calib_halflife.py`, `summary_r7/impact_halflife.csv`.

**Customer limits.** The winners' edges vs fair top out at about 25-27 bps (99.9th percentile). That fits the
backtester's `LIMIT_BPS` [3, 25].

Noise: per team, 100 sessions. Per-session PnL sd is 25-70k, so the se of a mean PnL is 2.5-7k. Customer markouts per team
and type rest on ~100k fills, so their se is ~1-2 bps. Alpha per type is noisier (~±5 bps).

## 1. R7: the table in components (per session; full table `summary_r7/tables.md` T1)

| team (points rank) | PnL | P(>0) | customer net | cust notional | **flow cost / notional** | exchange gross | fees | **exchange net** | ex notional | ex net / notional |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 7882 (1st) | 73.2k | 0.96 | −20.4k | 12.2M | **16.7 bps** | 108.0k | 13.0k | **95.0k** | 65M | **14.6 bps** |
| 7669 (2nd) | 71.1k | 0.84 | −18.7k | 8.6M | 21.7 | 116.9k | 26.9k | 90.0k | 134M | 6.7 |
| 5709 (3rd, 1st PnL) | 95.6k | 1.00 | −8.8k | 5.8M | 15.1 | 141.6k | 36.8k | **104.8k** | 184M | 5.7 |
| 2477 (4th) | 40.6k | 0.83 | −32.3k | 14.0M | 23.1 | 95.6k | 22.7k | 72.9k | 114M | 6.4 |
| **3089 (5th)** | **52.8k** | 0.98 | **−32.0k** | 11.6M | **27.5** | **126.8k** | **42.0k** | 84.9k | **210M** | 4.0 |
| 2792 (6th) | 29.2k | 0.71 | −35.5k | 17.6M | 20.2 | 97.8k | 33.1k | 64.7k | 165M | 3.9 |
| 9786 (7th) | 46.8k | 0.96 | −25.1k | 10.4M | 24.1 | 96.2k | 24.2k | 71.9k | 121M | 5.9 |
| 3962 (8th) | 72.7k | 0.88 | −7.4k | 5.6M | 13.3 | 93.3k | 13.2k | 80.1k | 66M | 12.1 |

1. **All customer flow loses money, for everyone.** Over all 23 teams the winners filled customers at −23 bps vs fair
   (smart −17.6, normal −23.3, dumb −30.1), about −370k a session in total. The fair move after the fill gives back only
   +10 bps on dumb flow and −6 on smart. Flow is bought for points, so the question is only its price.
2. **We paid the most per unit of flow among the flow leaders: 27.5 bps, against 16.7 for 7882.** Our fill count (3.9k) and
   notional (11.6M) are the same as 7882's (3.8k, 12.2M). Our cost was −32.0k against −20.4k. That −11.6k is most of the
   PnL gap (73.2k vs 52.8k). Confidence: high (se ~2k).
3. **Exchange: we had the most alpha and the most costs.** Gross alpha to settlement was 395k, the most of any team (7882
   196k). But we paid 107k walking the book (5.1 bps; largest orders in the field, mean 7.2 lots, p90 18), 161k of
   outstanding impact (−7.7 bps) and 42k fees (the most). Net 84.9k, against 95-105k for 7882 / 5709. 7882 made more with
   a third of our exchange notional.
4. What-ifs on the official R7 table (PS rule, others fixed): our row +14k (7882's fill selection) = 3,504, 3rd;
   +24k (also their exchange efficiency) = 4,086, **1st**.

### 1a. Customer selection: the 7882 edge (T2)

Markouts of customer fills over the 4-interval customer horizon (bps of notional, + = good for the dealer):

| | smart | normal | dumb | fills share |
|---|---:|---:|---:|---:|
| 7882 | **+3.6** | **+9.0** | **+16.5** | 7 % |
| 7669 | −3.8 | +4.9 | +12.2 | 8.5 % |
| 3962 | +4.4 | +6.0 | +14.1 | 1.6 % |
| **3089** | **−8.5** | **−3.1** | **+4.4** | 7 % |
| 2792 | −7.3 | −1.7 | +5.2 | 13 % |
| 9786 | −12.4 | −7.4 | +0.3 | 9 % |
| 2477 | −7.1 | −1.6 | +6.0 | 15 % |

- 7882's fills beat ours by ~+12 bps in **every** customer type, normal customers included. Normal customers carry no
  information, so this is the dealer's own selection: 7882 wins the RFQs whose side agrees with its own view of the move
  (it buys from sellers on products it expects to rise). It also gives slightly less edge (−29 bps vs −28 for us, the same).
  Confidence: high; the pattern repeats in R6 (7882 normal +7.3, dumb +15.8; us +0.6 / +12.0).
- **5709 (1st on PnL) refused smart customers outright:** 3 smart fills a session out of 13.5k smart RFQs, while filling
  normal / dumb at shallow edges (−15 / −18 bps). Flow cost −8.8k for 5.8M. On our R7 row, dropping smart fills would have
  been points-neutral (+9.3k PnL, −26 % flow: 2,980 vs 3,008).
- Winning edges get deeper for small RFQs: the median winner gives −57 bps on a size-2 dumb RFQ, −33 on a size 10 (T3).
  Fill rate is 93-99 %; 16 dealers quote each RFQ on average. Orders (count) points come cheapest from size 10.

### 1b. Exchange: timing, size, crowding (T4)

- **Speed.** In R7 nobody was reliably first. The share of intervals with the first exchange trade: 7882 6.4 %, 7669 7.0 %,
  us 4.5 %. Everyone's first trade lands 0.23-0.45 s after the open (us 0.275 s). In R6 we were the fastest (11.3 %,
  0.09 s). By arrival rank, the outstanding impact paid grows from −6.4 bps (1st) to −10.5 (rank 16-23), but alpha grows
  too (13.6 → 19.8). Being late costs ~4 bps and is not where the PnL is decided.
- **Size.** Our orders were the largest (q mean 7.2, walk 3.5 bps per order); 7882 4.9 lots / 1.6 bps; 5709 1.6 lots, 1,000
  orders an interval, 1.3 bps.
- **Time in the interval** (net = slip + prem + alpha − fee, per session):

| seconds after open | 0-0.1 | 0.1-0.25 | 0.25-0.5 | 0.5-1 | 1-2 | 2-3.5 | 3.5+ |
|---|---:|---:|---:|---:|---:|---:|---:|
| 3089 net | +3.1k | +34.1k | +38.0k | +14.7k | +3.5k | **−7.9k** | −0.7k |
| 7882 net | −0.4k | +7.3k | +30.5k | +19.1k | +26.1k | +8.2k | +4.3k |
| 5709 net | +4.2k | +18.4k | +9.7k | +21.2k | +22.4k | +21.4k | +7.5k |

  Our trades after 1 s were worth nothing (−5.1k a session). 7882's 0.25-0.5 s wave earned 48 bps of alpha per notional
  while paying −18.6 bps of outstanding impact: it trades **after** the first wave, in the crowd's direction, where the
  crowd's push predicts the move. 5709 earns in every bucket with tiny orders all interval long, and pays almost no
  outstanding impact (−1.3 bps vs our −7.7). Its later trades even fade it (+1.1 bps at 2-3.5 s): it trades toward a
  clean fair, not toward the screen.
- **R6 (T1 R6):** 8511 (1st on PnL, 144k) was a fade trader: **prem +160k** (+4.6 bps on 345M notional), slip −137k,
  alpha only 5.7 bps. 7882 also faded (+16k). We paid −227k of outstanding impact (−14.8 bps) for the largest alpha
  (413k). The rival-impact tracker and intra-interval fades in harsh_r8_v1 / raj_r8_v3 are aimed at this, and the live
  logs say it pays.

### 1c. Inventory, limits, the close (T5, T6)

- 5709 and 4389 ran the fullest books (76-77 % of products at ≥ 90 % of the settlement limit, gross 8.5-9.1k units).
  7882 41 %; we ran the emptiest of the top 12 (35 %, gross 4.7k units). No team was near max_risk (0.0 %). Groups were at
  their limit 31-57 % of the time.
- PnL accrues evenly over the session for every leader (T6). The last 5 intervals and the settlement gap are worth
  ±1-2k: nothing to gain at the close. One leader (4389) lost 2.3k in the last 5 intervals.
- Settlement gap (final positions × (S − last screen)) is +0.8-1.3k for everyone: positions point the right way into
  settlement, nothing more.

### 1d. Robustness (T7)

No timeouts and no stopped bots among the top 12 in R7 (`timeouts.csv` has no rows). Breaches are rare: 7882 40 over 100
sessions plus one halt, 5709 165, us 25. Penalties are noise for all leaders (≤ 1.4k a session). Eligibility: 18 of 23
teams positive. Our P(session > 0) was 0.98 and our sd the lowest among the leaders (27k). We were far from the cliff.

## 2. Our backtester vs the live field (E12, 30 sessions; `summary_bt_e12.md`)

The same decomposition on the E12 real-time sessions:

| | flow cost / notional | 6-interval markout: smart / normal / dumb | exchange net | ex net / notional |
|---|---:|---|---:|---:|
| harsh_v1 | 47 bps (−144k for 30.2M) | **−22 / −16 / −11** | +380k | 13.4 bps |
| raj_v3 | 41 bps | −25 / −17 / −14 | +359k | 19.0 |
| harsh (R7 family) | 38 bps | −8 / −0.3 / +7 | +158k | 6.3 |
| crowd5 (kalp core) | 30 bps | **+10 / +18 / +20** | +157k | 14.0 |

- The new bots' customer fills are **adversely selected**: −16 bps on normal customers, who carry no information. The
  likely mechanism: their book runs much fuller (exchange notional 283M vs 112M for the crowd). With the limit taken, the only
  fills left are the relief ones (selling to customers on products the book is long, and expects to rise), and the quote's
  inventory term pays up to 20 bps for that relief. Live, 7882 and the crowd bot have the opposite sign.
- On the exchange, harsh_v1's book at the open earns less than raj_v3's (net at 0-0.25 s: 196k vs 273k). Its intra-interval
  trades earn ~+200k, with positive prem at 0.25-1 s (it fades). The 2-3.5 s bucket is −3k.
- Tested in the fast simulator (E13, 40 paired seeds vs raj_v3 / harsh_v1 / bhavay + crowd): a lower inventory skew in the
  quotes (`skew_bps` 8, 0) does **not** raise PnL (−5.8k, t −0.7; −10.4k, t −1.0). The relief fills are a cost of the full
  book, not a separate loss. See §3 for the quote alpha weight.

## 3. What this means for the R8 bot

What is certain (confidence high):
1. PnL rank is decided by flow cost per notional and by exchange efficiency, not by speed or the close. In R7 we lost
   ~12k a session on flow price and ~10k on exchange efficiency to the 1st-place team, with the same flow.
2. Fading rivals' impact pays live (R6 8511 +160k, 7882 +16k; R7 5709 pays no impact at all). Bots that trade toward a
   clean fair intra-interval (harsh_v1) are right to do so.
3. Hidden settings to use in the backtester: impact cap **[0.002, 0.010]** (live R7) instead of [0.003, 0.012]. Half-lives
   as the kit's.

What is likely (medium):
4. Customer fills should agree with our own view of the move (7882). harsh_v1 already prices the expected move into
   quotes; weighing it twice (`q_alpha` 2.0, `round8/strategies/best_r8.py`) gives +13.5k (t +1.5) and +14.2k (t +1.3) on
   two synthetic seed sets and +6.1k (t +0.9) on the real holdout in the fast simulator, with +9 % fills / +16 % notional on
   the holdout. q_alpha 3.0 buys more flow (+24 % notional) for less PnL. E14 (100 real-time sessions) decides.
5. Exchange trades late in the interval (> 2 s) are worth ~0 (R7 us −7.9k; backtester harsh_v1 −3k): low priority.

What we cannot tell from the logs: rivals' quotes that lost (only winners are logged), and the live R8 field. 7882's
0.25-0.5 s "follow the first wave" pattern is suggestive but not tested.
