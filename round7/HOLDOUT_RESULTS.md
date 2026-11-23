# R7 candidates: synthetic and holdout test (2026-11-15)

Script: `python round7/analysis/holdout.py --sessions 32 --intervals 400 --replay-seeds 12 --export 3` (output
`round7/results/holdout_report.txt`, `round7/results/holdout/results.csv`); follow-ups `round7/results/holdout/uninformed.txt`,
`mixed_crowd.txt`.

## Set-up

- The R7 history is split at interval 150. **Train** (1-150): the synthetic generator (vol, formula gaps, levels) and every
  customer's accuracy are fitted here only (`round6/sim/synth_r7train.json`). **Holdout** (151-300): replayed as a 139-interval
  session; nothing was fitted on it.
- Synthetic sessions use the same 12 customer ids with their train accuracies; customers do not foresee events.
- On the holdout the bots are given the **train** roster as their prior (honest). The submitted roster was estimated on all 300
  intervals, so it has seen the holdout. It is shown separately.
- Caveat: each replay half is one price path. Replay seeds only change hidden limits and engine randomness, so replay z
  measures engine noise, not path luck. Train vs holdout is the closest thing to a second path.
- 3 synthetic sessions in kit format (r7_data / r7_rfqs / r7_events csv) are in `round7/results/synth_data/` (git-ignored) for
  the organisers' demo engine.

## Customers are stable

Accuracy on the train half vs the holdout half: corr 0.973 over the 12 ids. Smart VE4H 0.568/0.554, XC0Y 0.553/0.535,
YW1W 0.536/0.540; dumb GN9K 0.457/0.452, VS9Y 0.444/0.451, GW3U 0.443/0.433; the rest 0.49-0.53 in both halves.

## Results (PnL per session; diff = paired vs final; z = diff / dse)

| candidate | synth solo 400 int | clone crowd 400 int | mixed rival crowd 100 int | holdout (train roster) | train half (in-sample) | uninformed 200 int |
|---|---:|---:|---:|---:|---:|---:|
| **final** | 244.5k | 33.9k (P(loss) 0.22) | 5.9k | **82.7k** | 70.5k | -1.5k (P(loss) 0.50) |
| ord3_vol10 | +6.8k (z 8.2) | **-11.5k (z -2.2)** | -2.2k (z -1.4, earlier X1) | +1.6k (z 2.0) | +1.4k (z 2.3) | n/a |
| ord4_vol8 | +5.3k (z 5.9) | -2.3k (z -0.6) | n/a | +1.2k (z 1.5) | +1.6k (z 2.1) | n/a |
| prior5000_a1.3 | +14.6k (z 9.6) | +16.2k (z 3.7) | -0.3k (z -0.2) | +4.8k (z 5.8) | -1.3k (z -1.4) | **-3.1k (z -1.4), P(loss) 0.62** |
| prior5000 | (X2: +6.2k z 4.1) | n/a | +0.9k (z 0.4) | n/a | n/a | -1.5k (z -0.7) |
| prior1500 | +7.1k (z 5.7) | +2.2k (z 0.5) | -2.3k (z -1.2) | +3.2k (z 3.2) | +1.3k (z 1.6) | -1.4k (z -0.9) |
| q10_0.5 | +5.8k (z 4.7) | -5.3k (z -1.3) | n/a | +0.8k (z 0.9) | +1.6k (z 1.5) | n/a |
| r6 final (unported) | -234.5k | n/a | n/a | -75.1k (7.6k) | -65.2k | n/a |
| starter | -237.3k | n/a | n/a | -80.1k (2.6k) | -67.9k | n/a |

Fills and notional: the lower bonuses give -6 to -8 % fills and -4 % notional; the stronger prior gives -2 % fills and +12 %
exchange impact paid.

## Conclusions

1. **The final generalises.** It makes more on the unseen holdout (82.7k) than on the train half (70.5k), with no losing
   session and no breach. The R7 port is worth ~75k per 139 intervals over the unported R6 bot.
2. **Order bonus 3 / vol 10 is rejected.** It wins every solo test and loses in every crowd (clone crowd -11.5k, z -2.2;
   mixed -2.2k). Live is a crowd. 4/8 is the same shape, smaller.
3. **Prior 5,000 + alpha 1.3 is the only candidate with crowd support** (clone crowd +16.2k, holdout +4.8k). But it loses on
   the train half (-1.3k) and in the uninformed case (-3.1k, losing sessions 50 % -> 62 %), and ties the mixed crowd. It is
   a bet that live customers keep their history accuracies.
4. **Decision: final unchanged.** Switch to prior 5,000 + alpha 1.3 only if the R6 live results show the live customers kept
   the accuracies of the demo history (the corr 0.97 between halves says they are fixed traits within a dataset, not across
   datasets). Prior 1,500 is a smaller version of the same bet and is not better on balance (mixed crowd -2.3k).
