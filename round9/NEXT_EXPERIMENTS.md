# R9: experiments to run next (noted 2026-12-04, after field bt9_ob, 40 sessions)

Candidates the user is weighing: `harsh_r9`, `ob_cheap`, `own_base` (PnL, orders and notional all count).

bt9_ob results (per session, 40 sessions, seeds 970000-970039; `round9/results/bt9_ob_*`):

| bot | PnL | orders | notional | field points | R8-table estimate (others x1.0 / 1.15 / 1.3) |
| --- | ---: | ---: | ---: | ---: | --- |
| ob_cheap (own_base, lam_max 2) | 125.3k | 3,349 | 24.6M | 2,845 | 3,221 / 2,547 / 2,077 |
| own_base | 116.1k | 4,292 | 17.3M | 2,221 | 2,682 / 2,212 / 1,593 |
| harsh_r9 | 162.5k | 2,657 | 9.9M | 2,283 | 2,311 / 2,115 / 2,020 |

ob_cheap vs own_base: +9.2k PnL (t +2.7), -943 orders, +7.4M notional. It pays less for small and mid orders
(400-1.6k: 866 fills at -84 bps vs 1,783 at -123) and wins more large ones (>6k: 938 vs 575).

## To test (one field, same seeds, real-time backtester, PAR 4)

1. **lam_max sweep on own_base**: 1.5, 2.5, 3.0 (2.0 = ob_cheap, 4.0 = own_base). Is 2 near the best?
2. **ob_cheap + toxic filter**: lam_max 2 + `toxic_bps 25` (and optionally `ack_fix`). More PnL without losing notional?
3. **harsh_r9 buying more flow**: `pts_per_k` 18 and 22 (default 30), file `round9/strategies/harsh_comb_r9.py`.
4. Controls in the same field: harsh_r9, ob_cheap, own_base.

Files: own_base variants via `round9/strategies/kalp_obh_r9.py` (built by `make_obcomb.py`); harsh variants via
`harsh_comb_r9.py` (built by `make_comb.py`). Fallback submission (harsh_r9, pre-flight passed):
`/home/workstation/imc_r8/submission_r9/IIT_3089_round9.zip`.
