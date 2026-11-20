# sayeed_r7: a Round 7 dealer built from first principles

`sayeed_r7.py` is one readable file (about 500 lines of logic) written from scratch on 2026-11-19. It is not derived
from the team's final (`round7/final_submission/3089_round7.py`); it reaches a similar design by a separate route, and
in the team simulator it beats the final on both PnL and customer flow. All numbers below are per session.

**Status: candidate, not submitted.** The evidence is the team simulator plus one real-time session. See "What this
does not prove" before using it.

## The thesis

1. **The only edge is the customers.** Prices are random walks (about 109 bps per interval, no momentum). In the kit
   history a customer's side predicts the next 4 intervals: the three smart customers are right 54-56 % of the time
   (the price then moves about +13 bps their way), the three dumb ones 44-46 % (about -14 bps), the other six are
   noise. The move arrives as a straight ramp over 4 intervals and then stops.
2. **One RFQ is almost nothing; many are a signal.** A single RFQ carries about 13 bps of information against 161 bps
   of noise. But every formula product settles on the 50 independent products ("legs"), so an RFQ on any of the 300
   products is evidence about its legs: each leg gets about 12 pieces of evidence per interval. This uses every RFQ we
   see, not only the ones we win.
3. **RFQs are information; the exchange is where it becomes PnL.** In a live-like rival field, quoting alone earns
   about zero (2.5k, se 3.7k), because rivals quote through fair to buy flow. Adding the exchange book takes the same
   bot to about 264k solo.
4. **Customer flow is bought for points, out of the book's profit.** Half of a round's points come from customer
   notional and customer orders, so the bot pays for fills under a hard budget.

## How the bot works

| Step | What it does | Why |
| --- | --- | --- |
| Fair value (`_fair`) | Fits the 50 leg prices to all 300 screen prices, in 3 rounds of "fit, then give little weight to the screens that disagree". Our own impact is subtracted first. | A screen price contains dealers' impact. Each leg is priced about 25 times over (its own screen and every formula product containing it) and a rival's trade moves only the product it traded. Our own impact we know exactly. Nothing depends on `price_version`. |
| Signal (`_new_interval`) | Each RFQ adds `(2x - 1) x side x typical move` to its product, shared among the legs by how much each leg drives the product. `x` is the customer's accuracy: the roster prior, updated live. | Turns thousands of weak hints into an expected move per leg. |
| Signal gate | Compares what the RFQs of 4 intervals ago predicted with what the legs then did, as a running t-statistic. Below about 1 the signal is switched off. | If live customers are uninformed, the book only pays fees and impact. |
| Exchange book (`_book`, sent from `on_market`) | For each product, expected gain = move still to come + gap between fair and screen. Buys or sells `liquidity x (gain - fee) / book_gamma` lots, with a limit price half-way to break-even. | Lot n costs n/k more than the first, so the n-th lot stops paying at n = k x (gain - fee). All 300 products have their own book. Because the gain is measured from the screen, the bot does not chase a price a rival has already pushed, and trades against an overshoot. |
| Quotes (`_quote`) | Value of a fill = expected move in our favour after the match + inventory relief + flow bonus. Picks the edge that maximises `(edge + value) x P(beat rivals) x P(customer accepts)`. | `P(beat rivals)` is a survival curve of the best rival quote, learned per customer from every result (won, lost or expired). |
| Flow budget | The bonus is scaled up 15 % per interval while the expected cost of our fills is below `bonus_budget x interval + loss_frac x profit so far`, and cut 30 % when above. | The book earns; flow is paid for out of that and can never spend more than a set share. |
| Limits | Quotes are accepted best-first assuming every one fills, together with book orders in flight. The book assumes all of last interval's quotes filled, because `on_market` runs before the fills are known. | A unit over a limit costs about 100 bps; a fill is worth a few. |
| End of session | New positions must fit the session limits in the last 4 intervals; `hedge()` trades any excess down, spread over several updates. | Session limits are half the interval limits. |

Other safety: silent on the first `quote()` of each interval (the portfolio does not include the last fills yet; only
the last quote before the match counts), stops quoting and trading two max-risk breaches short of a halt, every
callback wrapped.

## Results

Team simulator (`round6/sim`, `--round r7`), rival field `war` with `field_scale 4` (the field calibrated to our R6
live result).

**Building it up (solo, 12 x 400 intervals):**

| Version | PnL | Fills |
| --- | ---: | ---: |
| Quotes only | 2.5k (se 3.7k) | 2,516 |
| + exchange book | 264k | 1,682 |
| Team final, same sessions | 205k | 13,553 |

**Against the final in a crowd** (crowd `mixed6`, `version_on_trade` on, 16 x 400 intervals, seeds 9900):

| Bot | PnL | Paired diff (se) | Fills | Notional | Points on the R6 table |
| --- | ---: | ---: | ---: | ---: | ---: |
| Team final | 83k | | 2,179 | 6.6M | 3,781 |
| Ours, `loss_frac 0.35` (default) | 116k | +33k (6.7k) | 5,312 | 13.0M | 4,275 |
| Ours, `loss_frac 0.6`, `boost_max 40` | 102k | +19k (6.0k) | 6,499 | 17.2M | 4,584 |

**Stress tests (ours at `loss_frac 0.35` unless stated, against the final):**

| Test | Ours | Final |
| --- | ---: | ---: |
| Six flow-buying clones of the final as the crowd, 10 x 400 | 119k, 7,011 fills | 32k, 2,069 fills |
| Customers half as informed, solo, `loss_frac 0.6` | 42k | 29k |
| Customers uninformed, solo, `loss_frac 0.6` | -9.5k (se 14k) | -18k (se 9k) |
| Uninformed, without the signal gate | -46k | |
| 280 RFQs every interval, quotes on every row | longest call 5 ms, no penalties | |

No penalties and no breaches in any run. The organisers' pre-flight passes (249 warnings about quoting through fair,
which is the flow buying). One real-time session through the organisers' runner, head to head with the final, 60
intervals: ours 31.9k with 3,300 fills, the final 3.4k with 3,072 fills.

## Update 2026-11-19 (afternoon): the race to the exchange

Kalp's real-time test (round7 E54) showed this file about 0.5 s behind an identical-logic copy and losing because of
it. Compute time was never the cause (about 1 ms per call in both). At the start of an interval every signal bot wants
the same lots: the first order to arrive gets them and moves the price, and the others are rejected at their limit
price. The committed file sent one batch per interval and never tried again.

Changes:

| Change | Why |
| --- | --- |
| numpy pinned to one thread (top of the file) | as the team's other bots; threaded BLAS only adds waiting on 300 x 50 matrices |
| Retry mode (`rebook="retry"`): `hedge()` re-sends, at the current screen, only what the interval-start book wanted and did not get | recovers rejected orders without trading more than planned |
| Book inventory skew, 5 bps (Harsh's change) | near a limit the book buys less that way, so old positions make way for new signals |
| Limit repair in `hedge()` (per product) | a position beyond an interval limit is traded back at once |
| `hedge()` skips the fair-value fit when nothing is missing | CPU 61 s -> 38 s per arena session |

Real-time races through the organisers' runner, 30 intervals each, against the team's final (a copy of this bot's logic):

| This file | First to the exchange | PnL, this file / final |
| --- | ---: | ---: |
| committed (7bc3cc3) | 0 of 30 | -1.7k / +17.3k |
| updated | 24 of 30 | +14.5k / +0.7k |
| updated, seats swapped | 21 of 30 | +12.5k / +2.7k |

Single short runs; the thread pin and retry mode went in together, so which one flipped the race is not isolated.

Why retry and not a fresh book on every update (team arena, mixed6, 8 x 400):

| Version | Normal | We are the slowest bot (`--order last`, latency 0.6, stale 0.3) |
| --- | ---: | ---: |
| once per interval | 129.9k | 87.9k |
| fresh book every update (`rebook="full"`, gamma 3) | 118.2k | 91.9k |
| retry only | 127.4k | 92.2k |

A fresh book keeps topping up until the last lot only breaks even: 35 % more units, 39k more impact, 9k more fees.

Harsh's 23-team arena, his final-test settings (`r6like`, `--gen r7`, seeds 90000, 16 x 400; Kalp slot = the old F1):

| Bot | PnL | Worst session | Fills | Notional | Points |
| --- | ---: | ---: | ---: | ---: | ---: |
| committed (Harsh's own run) | 63.4k | -12.2k | 4,130 | 14.2M | 4,787 |
| updated | 67.2k | -9.8k | 4,185 | 13.1M | 4,787 |
| updated, `loss_frac 0.5`, `boost_max 30` | 61.5k | | 4,367 | 13.9M | 4,787 |
| harsh_r7_v1 (same sessions as "updated") | 59.0k | -18.1k | 5,332 | 16.3M | 4,787 |

Updated vs harsh, paired: +8.2k PnL (se 2.4k), -1,148 fills. The two tie on points in every resample (this bot first on
PnL, harsh first on volume and orders); either one alone is top of this field in every resample (`ptop.py`). A bigger
flow budget does not close the flow gap and gives up the PnL lead, so the default stays 0.35.

## Update 2026-11-19 (evening): more notional at the same PnL

Where the RFQ notional goes (3 solo sessions): 9 % not worth quoting, 37 % turned away by the limit check, 53 % quoted,
about 23 % of that won, at an average cost of 24 bps. Reserving limit room for customers did not help (`book_cap` 0.8 /
0.6: -9.9k / -20.7k PnL, notional flat): the flow budget binds, not the limits. Spending the same budget better did.

New defaults: `book_skew_bps` 5 -> 10, `skew_bps` 6 -> 12 (quotes value freed limit room more), `order_bonus` 6 -> 4 and
`flow_bonus_bps` 6 -> 8 (budget tilted from order count to notional), `loss_frac` 0.35 -> 0.45.

Team arena, mixed6, 12 x 400, fresh seeds 14100, vs the previous defaults (119.2k, 5,410 fills, 12.92M):

| Setting | PnL diff (se) | Fills | Notional |
| --- | ---: | ---: | ---: |
| book skew 10 + quote skew 12 | +9.6k (3.5k) | +9 % | +6 % |
| + tilt (order bonus 4, notional bonus 8) | +12.1k (2.7k) | +2 % | +5 % |
| + tilt + `loss_frac` 0.45 (new defaults) | -2.7k (3.4k) | +12 % | +18 % |

The skews and the tilt free about 12k of PnL; the larger budget spends it on flow.

Harsh's 23-team arena, same settings and seeds as above:

| This bot | PnL | Worst session | Fills | Notional | vs harsh_r7_v1, paired |
| --- | ---: | ---: | ---: | ---: | --- |
| previous defaults | 67.2k | -9.8k | 4,185 | 13.1M | +8.2k, -1,148 fills, -3.2M |
| new, `loss_frac` 0.35 | 73.9k | +12.1k | 3,662 | 11.3M | +16.5k, -1,709 fills, -5.1M |
| new defaults (`loss_frac` 0.45) | 74.2k | +11.4k | 4,218 | 13.2M | +19.6k (se 2.8k), -789 fills, -1.8M |

In this field the larger budget is free (same PnL as 0.35, +16 % notional). Against the previous defaults the gain is
mostly PnL and the worst session; notional is about level because harsh competes for the same RFQs. Points still tie
with harsh at 4,787 (he leads volume and orders).

**Harsh's rival-aware flow controller, ported (`flow_adapt`, off by default).** It tracks each rival's fills and
notional from the `winner` in every result and moves the budget share between 0.20 and `loss_frac` (0.45; above that
this bot loses PnL for no flow) and the orders / notional tilt. 12 x 400, seeds 90000, controller on minus off:

| Field | PnL (se) | Fills (se) | Notional (se) |
| --- | ---: | ---: | ---: |
| 22 teams, harsh removed (this bot: 97.5k, 6,822 fills, 20.2M, 5,000 points) | +0.3k (3.1k) | +311 (205) | -0.19M (0.37M) |
| 23 teams, harsh included | -3.8k (2.0k) | +242 (204) | +0.08M (0.46M) |

Nothing beyond noise, so it stays off. Without harsh in the field this bot leads every flow ranking by about 7x and the
budget is not what limits it; with harsh ahead the controller sits at its cap, which is the fixed setting.

## What this does not prove

- The crowd's rivals are built from the team's own engine and the field is calibrated to R6. Every earlier round's
  live field was tougher on flow than the simulated one.
- The points column scales our row of the R6 table and keeps the other 22 teams where they were.
- The real-time result is one short session: a plumbing check, not a measurement.
- With uninformed customers both bots lose a little, which would mean no flow points.
- The first version of the fair value read impact from `price_version` and lost 22k to the final once versions moved on
  trades, as they do in the organisers' engine (`rfq/engine.py`). Any new fair-value idea should be run with
  `--opts '{"version_on_trade": true}'`.

## Files and commands

| File | What |
| --- | --- |
| `sayeed_r7.py` | the bot |
| `embed.py` | writes `RULES`, `VOL_BPS` and `ROSTER` from the kit into the bot (bots may not read files) |
| `points.py` | scores an arena result on the R6 table (no pandas) |
| `ptop.py` | chance of finishing top, resampled from a saved 23-team arena (`round7/harsh/arena23.py --out`), ties counted as ties |

```bash
python round7/sayeed/embed.py                                   # after a kit update
python r7/r7_demo.py --bot round7/sayeed/sayeed_r7.py --check-only
python -m round6.sim.arena_pair --round r7 --crowd mixed6 --field war --sessions 16 --intervals 400 \
    --opts '{"field_scale": 4, "version_on_trade": true}' --out out/arena.json \
    --cands '{"final": ["round7/final_submission/3089_round7.py", {}], "ours": ["round7/sayeed/sayeed_r7.py", {}]}'
python round7/sayeed/points.py out/arena.json
python r7/r7_demo.py --bot round7/sayeed/sayeed_r7.py --opponent round7/final_submission/3089_round7.py --intervals 60
```

**Before submitting:** copy to `<team>_round7.py` and remove the internal paths from the file's docstring.

## Update 2026-11-19 (night): flow when PnL is thin

Each team bot was run alone against the same 21 rivals in Harsh's arena. In the field where four rivals copy this
design, PnL is about zero, the flow budget collapsed to the fixed allowance and the bot nearly stopped bidding
(1,597 fills against 2,677 for Harsh's bot). `bonus_budget` is therefore raised from 5 to 10 per interval.

Change against `bonus_budget=5`, same seeds (se in brackets):

| Field | PnL | Fills | Notional |
| --- | ---: | ---: | ---: |
| Design copied, 8 x 400 | +0.7k (4.1k) | +1,188 (190) | +3.40M (0.51M) |
| Normal (r6like), 16 x 400 | -2.3k (2.2k) | +1,047 (141) | +3.34M (0.37M) |
| Crowded, 8 x 400 | +1.0k (4.0k) | +1,059 (356) | +2.97M (0.88M) |

`flow_adapt=True` gives a similar gain in the normal field (+1,110 fills, -0.3k) but about half in the
design-copied field (+647), and combining the two is no better than either, so it stays off.
