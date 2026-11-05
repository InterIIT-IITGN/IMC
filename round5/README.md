# Round 5 (300 products, 50 base + 250 formula, 12 new customer ids) - bhavay_r5_v1

Deadline 6 Nov 2026 23:59 IST, P = 1,000. Bot: `strategies/bhavay_r5_v1.py` (built from `strategies/bhavay_r5_v1.template.py` by
`analysis/build_bot.py`; constants from `analysis/build_constants.py`, train rows 0-1800 only). Submission copy: `final_submission/3089_round5.py`.

## Why this design (evidence from the official R4 session files, `r4/sessions/`)

1. **Official R3/R4 tables use the quadratic rule with a positive-PnL gate** (see root memory note). R4: we were 8th, 901.7.
2. **PnL is the formula-gap arb.** Everybody sits at 100% of the during-session limit on every formula product. The top four teams made
   ~237-240k/session with 2-16 customer fills. We made 164k before subsidies and gave away 48k for flow (PnL rank 18, volume and orders rank 3).
3. **Threshold arb replay** (R4 live prices): hold the limit in the direction of the gap beyond ~0.25-0.5 gap-sd + fees; ~150-160k/session, 2.5x fewer
   units than our R4 bot. Proportional sizing and exit-at-zero were worse. On R5 train windows the optimum sits at ~0.6-1.2 sd, (R4 live replay peaks near 0.5), so the default is `th = 0.6`.
4. **The leaders' base-product positions are a flow signal, not a hedge.** Their base positions (98% of the time at the limit) correlate ~0.3 with the
   decayed (smart - dumb) signed RFQ flow mapped through the formulas (not with gap pressure) and have positive forward returns (+5.6 bps/10 ticks).
   Replay of that rule alone: +7-8k/session, t ~ 7 over 30 R4 sessions. Customer types in R5 are not given; they are inferred from training markouts
   (smart TC8R BL2Y PG1H UD5M, dumb VN9G YK3S MW1V, t 2-4) and re-learned online from 30-tick markouts.
5. **Flow is bought, not given away.** In R4 every RFQ was filled by someone, so the winner's price is observable for all 5,000 RFQs per session.
   Cost per order scales with price^0.39 and size^0.34 (R^2 0.45). The bot learns this online (RLS), ranks RFQs by (1/O + notional/V) / cost, bids a self-tuned
   fraction of the predicted winning cost (target win rate 0.3), and caps total giveaway at 30% of the profit made so far.
   Offline against the real R4 winning prices (`analysis/offline_flow.py`, optimistic: rivals do not react): ~930-990 fills and 9-10M notional per session for
   ~33-35k, versus our actual R4 816 fills / 7.96M for 48k.

## Known gaps and risks

- Leaders' formula book earned ~60-80k/session more than our replay of the same family; unexplained (not the draw of rand(), not gap innovations, not
  a running-mean centre). Expect PnL below the very top.
- Flow-cost model prior comes from R4; R5 prices and rivals may differ (the learner adapts, the win-rate loop corrects the level).
- Customer types are inferred, t-stats 2-4.
- Local `rfq/settlement.py` cannot parse `rand()`: run the organisers' demo with `analysis/make_rand_mean_rules.py` output as `--rules`.

## Commands

```
python round5/analysis/build_constants.py && python round5/analysis/build_bot.py
python round5/analysis/make_rand_mean_rules.py /tmp/r5_rules_mean.csv
PYTHONIOENCODING=utf-8 python r5/r5_demo.py --bot round5/strategies/bhavay_r5_v1.py --rules /tmp/r5_rules_mean.csv --intervals 20 --opponents 2
python round5/analysis/tune_arb.py      # threshold sweep, train rows only
python round5/analysis/offline_flow.py  # needs round5/analysis/tmp/bot_r4flavour.py (see file header)
```

## Integrated backtest (`analysis/integrated.py`)

Real bot code on the real R4 live sessions: real prices, real winning RFQ prices (win = strictly better than the field's winner; rivals do
not react), positions, limits, fees, true settlement; points scored against the actual R4 table. Two disjoint session sets (10 and 8 sessions):

| Setting | PnL/session | orders | notional | points vs R4 field |
| --- | ---: | ---: | ---: | ---: |
| first defaults (th .8, spend .3) | 116k / 108k | 899 / 638 | 8.9M / 6.2M | 985 / 824 |
| base flow book off | 109k | 847 | 8.4M | 902 (vs 985: the flow book is worth ~+8k and ~80 pts) |
| **final (th .6, spend .45)** | **115k / 109k** | **1126 / 865** | **11.2M / 8.4M** | **1068 / 902** |

Other findings: th 1.2 clearly worse on R4 (842); target win rate 0.2 and 0.45 both worse than 0.3; flow half-life 4/16 equal to 8.
Gap centring on a fast EMA (spans 3-100) was tested as an arb signal and is strictly worse than the plain gap.
The real R4 field's top teams earned ~240k; this bot's formula book is ~145k before giveaway. That gap is the main open weakness.

## Round-2 research (tested, not adopted unless stated)

- **Where the formula-book PnL sits:** 116k of ~156k (per-product replay) comes from the top quarter of products by gap sd (big prices, limits 5-10).
  A threshold of 0.3 sd there (0.6 elsewhere) gave +7-9k on 30 R4 live sessions (`th_hi` parameter), but R5's own training history prefers a *higher*
  threshold in that bucket (0.9 > 0.6 > 0.3, -5% at 0.3). Conflicting evidence, so the default stays one threshold, `th_hi = th = 0.6`.
- **Leaders' formula positions follow gap AND flow.** Their formula-product positions agree with the gap sign only 70% of the time and with the flow-implied
  drift sign 62%. Regressing future formula-price moves on the gap and on the flow projection gives a large flow coefficient. A clean replay with true
  customer types: gap + flow tilt = +14k (158k -> 172k), and normal customers deserve a *positive* weight (~0.2-0.6 of smart): +22k at weight 0.6.
  But the integrated backtest, which has to learn customer weights online like the live bot must, was worse: 105.8k vs 115.6k PnL on 30 sessions (sd 33k vs 23k).
  The experimental version is kept in `analysis/experimental_flow_alpha_template.py` (params `flow_mult`, `fcoef`, `gcoef`). Worth revisiting only if R5 customer
  types become known (then flow_mult ~0.5 and normal weight ~0.3 are the settings to try).
- **Not the explanation of the leaders' extra ~70k:** fast-EMA gap centring (strictly worse), innovation-following, rand-draw leakage into early prices,
  direct-parent fair instead of resolved fair (resolved predicts better), per-session running-mean centring.
- 30-session integrated baseline for the submitted settings: PnL 115.6k, 1,038 orders, 10.2M notional per session, giveaway 34.5k, 0 penalties.

## Comparison with the earlier bots (same integrated R4-live backtest, 10 sessions, `BOT=<file> python round5/analysis/integrated.py`)

| Bot | PnL/session | orders | notional | giveaway | fees | points vs R4 field |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **bhavay_r5_v1 (this)** | 115k | 1126 | 11.2M | 36k | 6.8k | **1068** |
| bhavay_r4_v3 (Harsh engine + Raj hx settings) | 129k | 665 | 8.5M | 33k | 16.5k | 955 |
| Raj hx | 121k | 741 | 9.1M | 40k | 16.6k | 926 |
| Raj V6 | 106k | 860 | 10.2M | 48k | 17.0k | 942 |
| Harsh v1 | 93k | 732 | 9.4M | 34k | 17.7k | 851 |
| `3089_round4.py` as submitted (= `raj_r4_v4.py`, identical numbers) | 65k | 327 | 6.1M | 5k | 13.6k | 701 |
| Kalp v2 | 55k | 236 | 4.7M | 0.6k | 6.1k | 628 |

(Correction to earlier notes: the R4 submission was Raj's v4, not a Kalp-lineage bot. Caveat: the harness quotes at the first tick of each interval only, rivals
do not react, so absolute numbers are optimistic and favour bots built for per-tick re-quoting less.)

What the comparison says:
- **Flow engine:** this bot buys the most orders and notional per giveaway dollar (31 orders per k$ vs 14-18 for the others). The old bots spend 33-48k for 660-860 orders.
- **Gap book:** gross arb (PnL + giveaway + fees) is ~178k for bhavay_r4_v3 / Raj hx versus ~158k here: their optimiser book is ~12% better gross, but pays 2.5x the
  fees (16.5k vs 6.8k) because it trades far more units. Net the difference is smaller, and on R4 live a lower threshold (0.2-0.3) recovers most of it here too (127k).
  The R5 training history does not support a low threshold, so the default stays 0.6.
- Their other ideas (flow-impact drift, online phi, regime guard, demeaning residuals): flow drift is the same signal as our flow tilt (not robust in the integrated test);
  demeaning has no basis (per-product mean gap is not persistent across live sessions, only 5 of 170 products have |t| > 3); direct-parent residual propagation is
  equivalent to the resolved gap (and predicts slightly worse in regression).
