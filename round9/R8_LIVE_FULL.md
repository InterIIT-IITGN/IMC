# How the R8 leaders made their money: all 100 live sessions (2026-12-04)

Source: the organisers' `r8/sessions.zip` (100 sessions x 400 intervals, 23 teams), read straight from the zip.
Scripts: `round9/analysis/live8_full.py` (per-session extraction) and `live8_full_report.py` (tables). Every number below
is per session and comes from `round9/results/live8_full.txt`.

## Method, in brief

- **Fair price at every fill**: the screen price with every team's outstanding exchange impact removed (kit half-lives,
  impact cap 0.2–1.0 % by liquidity), as in the earlier 12-session work.
- **Edge**: price against that fair at the fill. **Markouts**: the fair 0.5–5 s later, at the close of the interval
  +0/1/2/5/10/25/50 intervals, and at settlement.
- **Signal**: our R8 bot's ex-ante RFQ signal, in the trade's direction.
- **PnL split** (sums exactly to each team's official PnL): trading (each fill against its interval's closing fair) +
  holding (positions from one interval close to the next) + settlement − fees − penalties.
- **Holding time**: every unit matched first-in-first-out from opening to closing, or to settlement.
- **Speed**: the 10 clean price ticks per interval (updates that move 250+ products) are found in
  `exchange_prices.csv`, and each team's first fill after a tick is timed against anyone's first fill.

## 1. The answer in one table

| team | PnL | exchange net | customer net | exch notional | exch edge at fill | exch net bps | cust fills | cust net bps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 7882 | 220.5k | 250.6k | −23.8k | 222M | −6.9 | 11.3 | 3,273 | −16.7 |
| 5709 | 191.3k | 267.2k | −74.3k | 205M | −12.4 | 13.0 | 5,456 | −38.4 |
| 4389 | 182.0k | 191.0k | −9.0k | 196M | −15.3 | 9.8 | 633 | −22.6 |
| 5624 | 174.1k | 232.8k | −57.9k | 128M | −19.2 | 18.2 | 4,393 | −37.4 |
| 2152 | 172.6k | 200.5k | −27.7k | 312M | −2.6 | 6.4 | 2,351 | −19.6 |
| 8511 | 170.1k | 189.3k | −18.8k | 125M | **+5.7** | 15.2 | 992 | −23.9 |
| **3089 (us)** | 135.8k | 204.7k | −68.9k | 155M | **−21.9** | 13.3 | 2,895 | −42.0 |

Exchange net = edge + move to settlement − fees; customer net = edge + move to settlement. Penalties are the small rest
(7882 pays 6.3k a session, everyone else under 2k).

- **Everyone earns on the exchange and loses on customers.** No team made money on its customer fills.
- **Our exchange PnL per unit traded (13.3 bps) is as good as the leaders'.** We lose because we trade less, pay more to get
  in, and give away more on customers.
- Against 7882 we lose 46k on the exchange and 45k on customers. Against 5709, 62k on the exchange; our customer side is
  about equal.

## 2. Short term vs long term: everyone is a 1–25-interval signal trader

The trading-vs-holding split shows the same shape for every team:

| team | trading (at fill, vs interval close) | holding (close to close) | fees |
| --- | ---: | ---: | ---: |
| 7882 | −119k | +400k | −56k |
| 5709 | −300k | +544k | −51k |
| 8511 | **+75k** | +126k | −31k |
| 2152 | −82k | +332k | −78k |
| 3089 | −316k | +490k | −39k |

- **The money is made by holding positions across interval closes**: 400–600k a session for most teams, earned evenly
  through the session (`1b`).
- **What decides the ranking is the cost of getting in.** We give back 316k at the fill; 7882 gives back only 119k for a
  similar holding gain. 8511 even earns at the fill (+75k), because it buys from the racers.

**Holding times (FIFO units):** the top teams hold 39–61 % of units for 25–125 s (5–25 intervals) and 3–17 % for
125–500 s. Nothing is held long term: position autocorrelation is ~0.5–0.7 five intervals apart and ~0.13–0.27 twenty apart.
The book turns over on the customers' 6-interval horizon. Positions do not predict moves 50 intervals out
(correlation ~0.02), so there is no drift or trend profit.

The difference is in the short holds (5–25 s, i.e. opened and closed within a few intervals):

| team | units held 5–25 s | PnL on them |
| --- | ---: | ---: |
| 7882 | 37.5 % | **+81.7k** |
| 2152 | 40.7 % | +79.6k |
| 8511 | 19.7 % | +39.9k |
| 5709 | 28.6 % | +22.3k |
| 3089 | 27.6 % | **−47.2k** |

The leaders make money on quick round trips; ours lose. Ours are mostly reversals at the next interval's open, entered at
a high price and closed at a high price.

Nearly all PnL is exchange-opened, exchange-closed units (7882: 295k of them; us: 215k). Units opened by a customer fill
lose for everyone (7882 −9k, 5709 −31k, us −37k).

## 3. Exchange execution: where 7882 / 5709 / 2152 / 8511 beat us

### 3a. When in the interval they trade (share of exchange notional, seconds after the interval's first fill)

| team | < 0.5 s | 0.5–1 s | 1–2 s | 2–3 s | 3–5 s |
| --- | ---: | ---: | ---: | ---: | ---: |
| 7882 | 25 % | 19 % | 16 % | 12 % | 28 % |
| 5709 | 23 % | 21 % | 25 % | 15 % | 16 % |
| 2152 | 8 % | 15 % | 28 % | 21 % | 28 % |
| 8511 | 6 % | 16 % | 34 % | 21 % | 23 % |
| 5624 | 47 % | 22 % | 16 % | 7 % | 8 % |
| **3089** | **55 %** | **35 %** | **10 %** | **0 %** | **0 %** |

We do everything in the first second and nothing after 2 s. The leaders trade through all 5 seconds.

### 3b. How they send orders

| team | order batches / interval | fills / session | lots / fill | 1-lot orders / session | reaction lag (median) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 7882 | 15.1 | 173.9k | 3.9 | 54.6k | 125 ms |
| 5709 | 15.7 | 165.4k | 3.6 | 25.5k | 107 ms |
| 2152 | 18.6 | 156.3k | 6.1 | 25.4k | 105 ms |
| 8511 | 18.2 | 90.0k | 4.4 | 30.3k | 107 ms |
| **3089** | **1.0** | 46.1k | **10.2** | 6.8k | **215 ms** |

Reaction lag is a team's first fill after each clean price tick, behind the first fill of anyone. The leaders react to
~3,500 of the ~4,000 ticks a session; **we react to 397**, one per interval. We were the third-slowest team.

### 3c. What it costs: chasing vs fading the push

"imp" is the dealer impact already on the screen in the trade's direction (+ = buying after others pushed the price up).

| team | exch edge | of which impact paid | imp at the fill | our signal at the fill |
| --- | ---: | ---: | ---: | ---: |
| 7882 | −6.9 | −4.0 | +4.0 | 22.8 |
| 5709 | −12.4 | −10.1 | +10.1 | 31.0 |
| 2152 | −2.6 | +1.7 | −1.7 | 12.6 |
| 8511 | +5.7 | +9.6 | −9.6 | 16.6 |
| **3089** | **−21.9** | **−16.8** | **+16.8** | 45.4 |

- **We buy after the faster teams have pushed the price** (16.8 bps of their impact on the screen when we fill), then pay
  our own 5 bps walk on top with 10-lot fills.
- 7882 fills first in 11.7k product-intervals a session at an edge of −2.7 bps (signal 34.5). Its first fills earn 42k.
- **Fading pays.** Trades into a push of more than 30 bps (buying after others sold it down) earn +44 bps at the fill and
  are still +39 bps at the interval close. Net of the continuing signal at settlement: 5709 +38k a session (23.7M notional,
  +16 bps), 7882 +16k, 8511 +16k, us +12k. This contradicts the earlier 12-session note that fading is not tradable:
  measured fill by fill, it is.
- 8511's whole style: trade 1–5 s into the interval against the racers' impact (edge +5.7), still in the signal's
  direction on average (signal 16.6), 15.2 bps net.

### 3d. Entering on signal, exiting when it is spent (limit recycling)

The leaders run at or beyond the session limit much of the time (interval limits are 2x): mean |position| is
1.0–1.6x the session limit, and 51–81 % of interval closes are at or above it. **Limit room is the binding resource.**

| team | adds: signal / net bps / k | cuts: signal / net bps / k |
| --- | --- | --- |
| 7882 | 47.9 / +22.5 / +235k | **0.5** / +1.3 / +15k |
| 5709 | 36.9 / +14.1 / +134k | 25.9 / +12.1 / +133k |
| 8511 | 15.8 / +15.6 / +84k | 17.1 / +14.9 / +106k |
| 3089 | 49.0 / +14.3 / +75k | 43.6 / +12.7 / +129k |

- **7882 exits positions once the signal is spent** (cut trades at signal ≈ 0, costing 3.7 bps), so room is free for the
  next interval's fresh signal. Its adds then earn 22.5 bps net.
- **We cut only when a new signal reverses the old position** (cut signal 43.6, 11.6 lots a fill), so our room stays
  locked in old positions.
- 7882 also sells a lot 3–5 s into the interval against a still-strong signal (25.6M notional with signal below −30). That
  costs it 79k a session against holding to settlement, but the price is above fair then (edge +6.8, still +3.8 bps at the
  interval close). Our reading is that it sells the open's overshoot and recycles the room. This is inferred, not
  proven.

## 4. Customers: avoid fills against your own signal

| team | fills | notional | edge | signal at fill | net bps | share of notional with signal < −30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 7882 | 3,273 | 14.3M | −28.9 | **+25.5** | −16.7 | 5 % |
| 5709 | 5,456 | 19.4M | −50.7 | +17.2 | −38.4 | 12 % |
| 5624 | 4,393 | 15.5M | −23.4 | −23.2 | −37.4 | |
| **3089** | 2,895 | 16.4M | −31.0 | **−19.5** | −42.0 | **36 %** |

- Fills where our signal says the customer is right by more than 30 bps lose ~50–70 bps for everyone. 36 % of our customer
  notional was there (−30.6k a session); 7882 had 5 % (−5k).
- **Why we were there:** three quarters of our customer notional (12.4M) cut an existing position, and those fills have signal
  −22.6. Our position follows our signal (correlation 0.47), so a fill that relieves it is a customer trading with the
  signal. The inventory-relief term outbid the alpha.
- **7882's flow mix:** 1,265 tiny orders (< 400 notional; 11.5 % of all of them) that cost only 4.6k in total, and
  large orders (> 6k, 11.3M notional) at −7 bps net. It pays a lot per bps on tiny orders and very little on large ones.
- **5709 buys points:** 2,917 mid-size orders (400–1.6k, 12.7 % share) at −78 bps (−23k), and the most notional.
- **Customers (100 sessions, ex post):** smart EL5P / WL2X / HL4I agree with the fair move 54–55 % of the time, dumb
  FI8G / MH8G / WC5L 45–46 %, the other six exactly 50 %. Information peaks at **6 intervals** (the R8 horizon) and
  fades after. Small RFQs: 99.9 % filled with 17 dealers quoting; over 6k notional: 90 % filled, 11.6 quoting.

## 5. Things that do not matter

- **Price events**: |gain| below 0.04k a session for every team, and positions on the right side ~50 % of the time.
  Nobody predicts direction, and nobody gains by sitting out the window.
- **Settlement**: final positions are 0.6–0.9 of the session limit, but the settlement component is ~1k a session.
- **Penalties**: only 7882 pays any (6.3k a session); it runs a slightly looser limit guard.
- **Session phase**: holding gains are flat from interval 21 to 380 for everyone.

## 6. Team profiles

- **7882 (1st on PnL)**: fast (125 ms), ~15 small batches an interval through all 5 s. Enters at the open on strong signal
  (first in 11.7k product-intervals), sells the overshoot late in the interval, exits spent positions at near-zero cost.
  Customers: few, signal-aligned, tiny or large. Cheapest entry of the racers (−6.9 bps).
- **5709 (1st on points)**: the same exchange engine as 7882 (best exchange PnL, 267k), plus the biggest fading book.
  Buys customer flow hard (5.5k fills, 19.4M), paying 74k for it.
- **5624**: like us (early, strong-signal entries, pays impact) but more selective (18.2 bps net). Fills customers against
  its signal too.
- **2152**: volume at low cost: 312M notional, edge −2.6, weak-signal trades 1–5 s in, 78k of fees.
- **8511**: liquidity provider to the racers: trades after the open against their impact, positive edge, few customers.
- **4389**: exchange only (196M, 9.8 bps), almost no customer flow.
- **Us (R8 raj_v3 family)**: one 115-product batch per interval at the open, 10-lot fills, slow, so it chases others'
  impact. Never trades after 2 s, cuts positions only on reversal, and takes customer fills that relieve inventory
  against the signal.

## 7. What this means for R9 (same rules, horizon 5, fee 2 bps)

1. **The own_body family (own_base, harsh_r9, ob_*) is already built the way the leaders trade**: slices every 0.4 s
   through the interval, small lots, fast callbacks (30–60 ms in our backtests against ~210 ms for raj_v3). This is
   why those bots beat raj_v3 by 30–55k in fields bt9_all / bt9_ob. raj_v3 is the R8 style shown here to lose.
2. **Entry cost is the lever.** Worth testing on the own_body family: do not chase screens already pushed > 10–15 bps in
   our direction (wait a slice), and fade pushes > 30 bps that run against the signal (`x_fade` exists; its setting was
   never tuned against this).
3. **Recycle limit room**: exit positions whose remaining signal is ≈ 0 instead of holding to a reversal.
4. **Customers**: the alpha term must dominate inventory relief (`toxic_bps` on own_base, `hc_tox` on harsh_r9); look for
   7882's mix of cheap tiny orders and signal-aligned large ones.
5. Ignore event positioning and end-of-session tricks.

All of this needs the real-time backtester before it goes into a submission (`round8/TESTING.md`).

## Caveats

- The fair is a reconstruction: the impact model uses the kit's mean half-lives and an assumed cap. Fill-level edges are
  good to a few bps, not exactly.
- "Signal" is our R8 bot's estimate. Teams may use a different one; trades that look anti-signal to us may not be to them.
- These are associations in live data, not tests. Losing quotes are not in the files, so how teams quote can only be
  inferred from what they won.
