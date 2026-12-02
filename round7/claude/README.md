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
