# sayeed_r1_v2 (Round 1 dealer, v2)

**v2 = v1 + one change:** a per-match variance budget. v1 is `strategies/sayeed_r1_v1.py`, identical to `iitcode_round1.py`.
v1's full evaluation is in `RESULTS.md`. This file covers only what changed and the evidence for it.

## Why

In v1, all 23 losing sessions out of 288 lost money in the same way. The bot quotes several RFQs before a match without
knowing which will fill, so after the match it holds exposure it could not pre-hedge. Everything else (markups + pair
trades − fees) was positive in all 288 sessions, so this "match risk" was the only source of losses.

## The change

At each match, the residual unhedged fill variance, Σᵢ σ²·exposureᵢ²·Pᵢ(1−Pᵢ), is held to `match_std_budget²` by a
shadow price on variance, found by bisection over the whole batch of quotes.

- The default `match_std_budget` is **3.5 PnL** for a 3-RFQ match. It grows with √(#RFQs/3), so busy rounds are not
  choked: an unscaled budget cut 100-RFQ holdout PnL from 94.7 to 51.9.
- In effect, the bot stops taking coin-flip bets on large B orders. It either quotes them confidently or wide.
- Every other parameter equals v1. Setting `match_std_budget=None` reproduces v1 exactly; this was verified on identical sessions.

## Tested and rejected

Both of these are left in the file switched off. Each was screened on training, then tested on holdout and synthetic paths.

| Idea | Training (screen) | Holdout / synthetic | Decision |
|---|---|---|---|
| Tie-targeted subsidy (`tie_jump=0.15`): price below break-even only where one tick buys ≥ 15 pts of P(win) | +1.2 PnL, −0.6 fills | +0.1 PnL; lost local points (13.6 vs 15.0) | **rejected**: overfit to training |
| Faster learner shrinkage (`prior_weight 4, group_shrink 6`) | +0.25 PnL | inconsistent sign | rejected |
| Shorter learner memory (`sample_cap 60`) | no effect | — | no effect: the cap never binds in 12-interval sessions |
| Tie weight 0.35 instead of ½ | +0.05 | — | no effect |
| Budget 1.0 / 1.5 / 2.5 | worst-case floor up, but notional −10% to −33% | 2.5: notional −8% | too costly in volume points |
| Budget 3.5 + λ_notional 0.8 | ≈ budget 3.5 | ≈ budget 3.5 | not needed |

## Evidence: v1 vs v2, identical sessions

Fields: demo, tight, champion, mixed, two v1 copies, clone, crowded (6 dealers) and very tight. Holdout and training
use 9 windows × 4 seeds per field. Synthetic uses 40 fresh fitted-model paths per field (tight, champion, v1 copies,
crowded, very tight). "Worst case" is the worst field's bootstrapped 5th percentile of a 10-session round average.

| Data | Bot | Avg PnL | Avg fills | Avg notional | Worst case | Match-risk std |
|---|---|---:|---:|---:|---:|---:|
| holdout | v1 | 5.97 | 19.9 | 14,829 | 1.01 | 6.44 |
| holdout | **v2** | **6.46** | **20.0** | 14,745 | **2.08** | **6.04** |
| synthetic | v1 | 8.06 | 18.7 | 14,629 | 0.85 | 7.92 |
| synthetic | **v2** | 7.95 | 18.5 | 14,372 | **1.41** | **7.72** |
| training | v1 | 11.05 | 21.7 | 18,299 | 4.75 | 7.81 |
| training | **v2** | **11.08** | 21.6 | 17,774 | **5.60** | **7.50** |

- **The worst-case floor improves in all three sets**: holdout +1.07, synthetic +0.56, training +0.85.
- **Mean PnL is the same or better**: +0.49 / −0.11 / +0.03. **Fills are unchanged** (±1%).
- **Notional is −0.6% / −1.8% / −2.9%.**
- **100 RFQs per interval:** v2 is identical to v1. The scaled budget does not bind there, and capacity-aware quoting already
  controls risk (demo holdout +94.7, tight holdout +27.0, all 10-session worst-case floors positive).
- **Official 5-second runs** (`runs/v2_official_*`) are identical to v1's: seed 42 +6.45 (34 orders, rank 1),
  holdout seed 7 +11.84 (34 orders, rank 1), 100 RFQs +72.04 (396 orders, ✓ line). All had 0 rejections, 0 penalties and 0 late messages.
- **Speed:** at 1,000 products × 100 RFQs, `quote()` is p50 104 ms, p99 146 ms (v1: 14 / 33 ms). That is inside the bot's 0.3 s time
  budget and well under the 1 s limit, but it is the cost of the batch bisection.

## Caveats

- **The gain is small.** It is consistent across three independent data sets, but none of them is large: 288–400 sessions,
  with reused price windows on holdout and training.
- **Holdout was looked at twice.** The budget level (3.5) was chosen after a second holdout round, so the holdout numbers
  are no longer fully out of sample. The synthetic paths are the cleaner confirmation, and they agree on direction (tail up, PnL flat).
- **The 3-RFQ warning still fires.** The default session still prints the kit's "fees > markup" warning instead of the ✓
  line, for the same pair-trading reason as v1.

## Reproduce

```bash
python eval/v2_screen.py --out eval/out/v2_screen.json                       # single-feature screen, training
python eval/v2_screen.py --data demo/demo_data_holdout.csv --fields "demo;tight;champion;mixed;rival:{};clone;crowded;verytight" \
    --configs "$(cat eval/out/v2_candidates.json)" --out eval/out/v2_holdout.json
python eval/harness.py --bot strategies/sayeed_r1_v2.py --field tight --data demo/demo_data_holdout.csv --rfqs 100 --seeds 1-2 --starts 0-992:124
python eval/scale_test.py --bot strategies/sayeed_r1_v2.py
python demo/run_demo.py --bot strategies/sayeed_r1_v2.py
```
