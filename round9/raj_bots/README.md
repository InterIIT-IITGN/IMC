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

Pooled J2 + J3 block 1 (6 sessions): raj_v8 +8.1k vs raj_v3 (t +1.1, ahead 5/6), flow equal. raj_v10 vs raj_v8 (J3
only): +5.6k (t +0.4), +98 orders, +1.6M notional. For reference, Hem's hem_v2 (raj_v3 + the same add-ons) vs raj_v3:
+7.6k / +15.7k / +11.7k / -9.4k in the four team fields.

J3 block 2 (seeds 979009-979011, same field) is running. Live-like = grid-mean points vs raj_v3 on the live-like table
(`round8/harsh/live_points.py`).

Details: `round9/TEAM_BOTS.md` (team field, fields J / J2 / J3), `round9/SMALL_ORDERS.md` (raj_v5-raj_v9, fields E-I),
`round9/NEW_METHOD.md` (raj_v4). Not numbered: settings that were tested and clearly lost (sz_c2, sz_dyn, sz_c3s, sz_c6s,
the wider / last / q4 caps, c4s_lf20, c4s_lean); they stay as parameters of the source files.

To change a bot, edit its source or generator (`round9/strategies/make_small.py`, `make_fade.py`, `make_hem.py`) and run
`python3 round9/raj_bots/make_raj_bots.py --check` (needs numpy and the kit).
