# Our R9 bots, numbered (raj_v3 ... raj_v11)

Every file here is a standalone bot: drop it into a field or the kit with no parameters. Each is a copy of its source
in `round9/strategies/` with the tested settings written into the constructor defaults, generated and verified by
`make_raj_bots.py --check`. The check confirms that the code is the same apart from those defaults, and that the bot's
state on construction equals the source's built with the settings. Every file passes the kit pre-flight
(`r9/r9_demo.py --check-only`) with the same 226 warnings as the submission (quotes through the market, by design).

raj_v3 keeps its name. It is the submission (byte-identical to `round9/final_submission/3089_round9.py`), and every
results table, Kalp's included, uses that name for it. The new bots continue the numbering from raj_v4.

| bot | what it is | source + settings | seat name in earlier results |
| --- | --- | --- | --- |
| **raj_v3** | the submission: R8 raj_r8_v3 ported to R9 | `raj_r9_v3.py` | raj_v3 |
| raj_v4 | raj_v3 + post-batch overshoot fade (`round9/NEW_METHOD.md`) | `raj_r9_fade.py` | fade, raj_fade |
| raj_v5 | raj_v3 + per-size rival learner (no cost cap) | `raj_r9_small.py`, cost_cap 0 | sz_learn, raj_learn |
| raj_v6 | raj_v5 + small-order cost cap 4 with its own budget; adaptive flow budget | `raj_r9_small_c4s.py` | c4s, sz_c4s, raj_c4s |
| raj_v7 | raj_v6 with the flow budget fixed at 35 % of PnL | `raj_r9_small_c4s.py`, flow_adapt False | c4s_fix35 |
| raj_v8 | raj_v6 + `sep_all`: a small fill's whole cost goes to the small budget (12 % of PnL + 15 an interval) | `raj_r9_small_c4s.py`, sep_all True, small_frac 0.12, small_per_k 15 | c4s_sa |
| raj_v9 | raj_v8 with the flow budget fixed at 35 % of PnL | as raj_v8, flow_adapt False | c4s_fix35_sa |
| raj_v10 | raj_v8 + Hem's group relief and mid-order tilt (hem_r9_v2's add-ons) | `raj_r9_c4s_hem.py` (`make_hem.py`), as raj_v8 | raj_v10 |
| raj_v11 | raj_v8 + Hem's group relief only | as raj_v10, mid_order_tilt 0 | raj_v11 |

## Results so far (real-time backtester, per session, paired vs raj_v3 on the same seeds)

| bot | Kalp's team field (12 sessions) | field J block 1 (3, Kalp's rivals) | field J2 (3, Kalp's rivals) | field J3 block 1 (3, Kalp's rivals) | solo field I (3, R8-style rivals) |
| --- | --- | --- | --- | --- | --- |
| raj_v4 | +4.8k PnL (t +0.7) | +4.6k; live-like +37 | -0.7k, -817 orders; -273 | +2.9k, -411 orders; -208 | |
| raj_v5 | +6.6k (t +1.2) | | | | |
| raj_v6 | +10.5k (t +2.1); live-like +493 | +27.3k (t +1.2), +939 orders; **+508** | +3.6k (t +1.0), flow equal; -17 | +8.5k (t +0.8), +349 orders; +159 | -14.1k (t -2.9), +5,633 orders; +50 |
| raj_v7 | | +49.6k (t +2.2), +402 orders; +491 | +19.9k, -1,165 orders (t -9.0); -303 | | |
| raj_v8 | | | **+11.9k (t +2.4, 3/3), flow equal; +167**; field points 1st | +4.2k (t +0.3), +359 orders; +79; field points 4th | +0.5k, +5,438 orders (t +11.9); +276 |
| raj_v9 | | | +16.1k, -953 orders; -226 | | |
| raj_v10 | | | | **+9.9k (t +1.2), +456 orders (t +4.9), +1.5M notional; +319; field points 1st** | |
| raj_v11 | | | | +2.0k, +83 orders; +37 | |

J3 block 2 (seeds 979009-979011) reversed block 1's PnL order (raj_v10 -7.9k, raj_v8 -7.9k, raj_v6 +6.3k vs raj_v3);
the order gains held. Pooled, paired vs raj_v3:

| bot | J3, 6 sessions | every team-field session we ran (J, J2, J3) | with Kalp's 12 sessions |
| --- | --- | --- | --- |
| raj_v6 | +7.4k (t +1.1), +643 orders (t +2.4); live-like +176; field points 1st | 12: +11.4k (t +1.8), +567 orders (t +3.2) | **24: +10.9k (t +2.8)** |
| raj_v8 | -1.8k (t -0.2), +714 orders (t +2.5); +139; 9th | 9: +2.7k (t +0.5), +477 orders (t +2.1) | |
| raj_v10 | +1.0k (t +0.1), +576 orders (t +3.2); +113; 2nd | 6: same | |
| raj_v11 | -4.1k (t -0.4), +656 orders; +117; 6th | 6: same | |
| raj_v4 | -6.4k (t -0.7), -276 orders; -234; 12th | 12: -2.2k (t -0.5), -328 orders (t -2.3) | 24: +0.0k |

The small-order code adds ~500-700 orders a session at the same notional and does not cost PnL; raj_v6 is the
best-supported bot. sep_all (raj_v8) and Hem's add-ons (raj_v10 / raj_v11) cannot be told apart from raj_v6 in the team
field yet; sep_all's case is the solo field I (raj_v6 -14.1k there, raj_v8 +0.5k). J3 block 3 (seeds 979012-979014) is
running. Live-like = grid-mean points vs raj_v3 on the live-like table (`round8/harsh/live_points.py`).

Details: `round9/TEAM_BOTS.md` (team field, fields J / J2 / J3), `round9/SMALL_ORDERS.md` (raj_v5-raj_v9, fields E-I),
`round9/NEW_METHOD.md` (raj_v4). Not numbered: settings that were tested and clearly lost (sz_c2, sz_dyn, sz_c3s, sz_c6s,
the wider / last / q4 caps, c4s_lf20, c4s_lean); they stay as parameters of the source files.

To change a bot, edit its source or generator (`round9/strategies/make_small.py`, `make_fade.py`, `make_hem.py`) and run
`python3 round9/raj_bots/make_raj_bots.py --check` (needs numpy and the kit).
