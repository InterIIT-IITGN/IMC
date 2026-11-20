# claude_r7: harsh_r7_v1 with four settings changed (branch `claude_r7`, 2026-11-19)

**Bot:** `round7/claude/claude_r7.py` (single file, class `Dealer`, all parameters defaulted). Organisers' pre-flight passes
(249 quote-through-fair warnings, by design, the same as harsh_r7_v1).

It is Harsh's `round7/harsh/harsh_r7_v1.py` (Sayeed's architecture) with these defaults changed:

| Setting | harsh_r7_v1 | claude_r7 | What it does |
| --- | ---: | ---: | --- |
| `book_skew_bps` | 5 | **20** | Book inventory skew: near a limit the book buys less in that direction and frees room sooner |
| `gap_w` (new) | 1.0 | **1.5** | Weight of the fair-vs-screen gap in the book's edge: chases pushed prices less, fades them more |
| `book_lim` | 0.5 | **0.8** | Share of the net gain the book's limit price may pay away |
| `cap_frac` | 0.95 | **0.99** | Share of each limit the worst case may use |

Two more switches exist in the file and are off: `skew_pow` (skew shape) and `calib_tau` (online signal calibration, untested).

## Method

- Tool: `round7/claude/bench.py`. Each variant takes the `harsh` seat in Harsh's 23-team arena (`round7/harsh/arena23.py`)
  and plays the same sessions against the same 22 others (Kalp's final, Raj's, Sayeed's bots and the 19 R6-modelled rivals).
  Points by the PS rule.
- Tuning: `--gen r7train` (generator and roster from history intervals 1-150), seeds 61000-61015, 16 x 400 intervals
  (`results/e1.txt`, `e2.txt`).
- Final test: data and seeds not used for tuning (`final_test.sh`, `results/f*.txt`).

## Tuning (16 x 400, paired difference to harsh_r7_v1, se in brackets)

| Variant | PnL / session | Diff | Fills | Impact paid |
| --- | ---: | ---: | ---: | ---: |
| harsh_r7_v1 | 50.4k | | 4,534 | 241k |
| skew 10 / 20 | 63.1k / 67.1k | +12.7k (2.8k) / +16.7k (3.8k) | 5,220 / 5,933 | 236k / 211k |
| gap_w 0.5 / 1.5 | 23.7k / 68.6k | −26.7k (2.8k) / +18.2k (2.6k) | 3,584 / 5,679 | 318k / 180k |
| book_lim 0.3 / 0.8 | 13.0k / 57.3k | −37.4k (4.0k) / +6.9k (3.0k) | 3,702 / 5,181 | 169k / 241k |
| cap_frac 0.99 | 57.1k | +6.7k (2.8k) | 4,769 | 244k |
| **skew 20 + gap 1.5 + lim 0.8 + cap 0.99** | **72.3k** | **+21.9k (4.4k)** | **6,627** | 161k |
| skew 30 + gap 2 + lim 0.8 + cap 0.99 | 56.3k | +5.9k (4.3k) | 6,304 | 127k |
| skew 40 + **gap 3** + lim 0.8 + cap 0.99 | **−694k** | | 5,615 | 670k |

Within noise or worse: skew 2.5, skew 10 cubic, end_intervals 8, alpha_scale 1.3, quote skew 12. `flow_adapt` off: +13.1k PnL,
−746 fills, same points.

**gap_w must stay near 1.5.** At 2 the gain is mostly gone and at 3 the bot loses 694k a session (it trades against the
screen harder than the impact it then causes). 1.5 was the only value between 1 and 2 that was run.

## Final test (never-seen data; harsh_r7_v1 and claude_r7 in the same seat, same sessions)

| Test | harsh_r7_v1 | claude_r7 | Paired diff (se) |
| --- | --- | --- | ---: |
| R6-like field, full-history generator, 20 x 400, seeds 95000 | 36.7k, 4,459 fills, 12.9M, worst −8.4k | **59.4k, 6,219 fills, 16.7M, worst +20.7k** | +22.7k (2.7k) |
| Real held-out history (intervals 151-289), 8 seeds | −6.3k, 1,001 fills: ineligible | **+3.5k, 1,988 fills**: eligible | +9.8k (2.4k) |
| `crowded` field (12 alpha-book rivals), 10 x 400, seeds 97000 | 34.5k, 3,715 fills | **58.8k, 4,924 fills** | +24.3k (6.6k) |
| Customers half as informed (`acc_mult` 0.5), 10 x 400, seeds 98000 | −11.7k: ineligible | **+0.4k (se 4.7k)**: about zero | +12.1k (4.0k) |

No penalties and no breaches in any run. In the first and third tests both bots score 5,000 points in this arena (1st in all
three rankings), so the gain there is margin, not rank: claude_r7 leads the best rival's PnL by 24k instead of 0.3k.

## Limits of this evidence

- Same simulator and rival models as Harsh's arena; live crowding is unknown.
- The held-out history is one 139-interval path; its 8 seeds vary only customer limits and call order.
- With customers half as informed the bot is at the eligibility cliff (+0.4k, P(eligible) about one half).
- No real-time run through the organisers' runner was made for this file. The code paths are Harsh's; only numbers changed
  (plus two inert switches).

## Commands

```bash
python -m round7.claude.bench --name NAME --variants '{"harsh": ["round7/harsh/harsh_r7_v1.py", {}], "claude": ["round7/claude/claude_r7.py", {}]}' \
    --field r6like --gen r7 --sessions 20 --intervals 400 --seed 95000        # writes round7/claude/results/NAME.{json,txt}
round7/claude/final_test.sh                                                    # the four final tests
PYTHONIOENCODING=utf-8 python r7/r7_demo.py --bot round7/claude/claude_r7.py --check-only
```

## v2 (2026-11-20): `claude_r7_v2.py`, the stable build

Question from the team: the bots "assume they are first at the exchange"; behind a faster dealer they go negative.

**Bot.** `claude_r7_v2.py` = `round7/strategies/kalp_harsh_r7_fast.py` (the fastest build) with four constructor values
changed: `book_skew_bps` 15, `gap_w` 1.25 (new parameter), `book_lim` 0.8, `cap_frac` 0.99. The signal gate stays ON
(Harsh's values). With Kalp's four values it reproduces kalp_harsh_r7_fast exactly (same session results, md5 of the result
file). Pre-flight passed (233 warnings, as Kalp's).

**New tools.** `seats.py`: the same bots in one session called in a FIXED order (first = fastest), `rotate` or `pair` mode,
paired differences. `bench.py --opts '{"order_mode":"fixed"}'` (and `"seat":"first"`): the 23-team arena with our seat always
last / always first (`arena23.py` now passes `order_mode` through; default unchanged). `rt_race.sh`: two bots through the
organisers' real-time runner in both connection orders.

**Results (PnL per session; 400 intervals unless said; d = paired difference to v2, se in brackets).**

| test | v2 | kalp_harsh_r7_fast | Bhavay_r7_v2 | claude_r7 settings on the fast build |
| --- | ---: | ---: | ---: | ---: |
| 23-team arena, our seat always LAST (g3, 8 sessions) | 22.7k, worst +9.9k | 23.2k, worst +11.8k | 7.7k, worst −33.8k, P(eligible) 0.85 | 18.9k |
| 23-team arena, our seat always FIRST (g3, 6 sessions) | 208.1k | 203.0k | 191.9k | 195.0k |
| 23-team arena, random order, fresh seeds (h1, 10 sessions) | 43.4k | 17.3k, worst −55.7k | 63.9k | 46.2k (claude_r7 itself) |
| same, real held-out history, 10 x 139 (h2) | −3.0k | −11.3k | +12.4k | +2.4k |
| held-out history, our seat always last, 10 x 139 (g4) | +6.9k | +4.0k | | |
| seat race, first of 3 (2 rivals = Kalp's bot; s5, 12 sessions) | 238.8k | | 226.0k | 228.6k |
| seat race, behind 2 of Kalp's bots (s5) | 14.2k | | 7.1k, worst −56.3k | 13.0k |

**What decides stability: the signal gate.** With the gate off (Bhavay_r7_v2's change) or half open (`gate_t0` 0 or 0.5), on v2:

| gate | random order (g2) | held-out, random order (g2) | always last (g3 / g4) | behind 2 rivals (s5) |
| --- | ---: | ---: | ---: | ---: |
| off | +11.8k (6.0k) | +10.7k (1.4k) | −15.2k (6.5k), worst −31.9k | −9.4k (4.7k), worst −62.7k |
| t0 0, w 1.5 | +3.9k (3.8k) | +8.1k (1.8k) | −4.5k (3.8k); −9.1k (1.9k) | −8.2k (3.8k) |
| t0 0.5, w 1.0 | +5.5k (4.0k) | +5.6k (0.9k) | −8.8k (2.2k) | |

An open gate earns more when the bot sometimes reaches the exchange first and loses when it never does. Kept ON: the
choice that cannot go badly wrong. If the team believes we will often be first, Bhavay_r7_v2 has the higher mean.

**Book settings.** In the seat race (s3, s4: 14 + 16 sessions, paired vs skew 20 / gap 1.5): skew 15 + gap 1.25 +18.6k (2.8k)
first, −0.5k (1.3k) behind; skew 10 + gap 1.25 +21.8k (3.7k) first, +1.0k behind, but −6.6k (4.7k) in the 23-team
arena (g1); skew 15 + gap 1.25 −3.0k (3.7k) there. `book_lim` 0.5 vs 0.8: no difference in the seat race.

**Real time** (organisers' runner, 100 intervals of 2 s, two bots, both connection orders, two data windows; 8 runs, four
at a time on one laptop, so the race winner was partly luck): the winner of the race made 42-62k and the other −8k to
+12k, whichever bot it was. No errors, penalties or late messages. Too few runs to rank the settings.

**Limits.** Same simulator and rival models as before. Always-last and always-first are the two extremes; live is somewhere
between and depends on connection order and speed, which nobody can test from here. Kalp's `rt_race.py` was not in the repo, so his exact
test was not rerun. In random order v2 is below the eligibility line on the held-out history (−3.0k), as is Kalp's.
