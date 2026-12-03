# Our R9 bots, numbered (raj_v3 ... raj_v13)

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
| raj_v12 | raj_v6 + Hem's group relief and mid-order tilt (raj_v10 without sep_all) | `raj_r9_c4s_hem.py` (its defaults) | raj_v12 |
| raj_v13 | raj_v6 with the notional bonus doubled (flow_bonus_bps 12) | `raj_r9_small_c4s.py`, flow_bonus_bps 12 | raj_v13 |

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

Pooled, paired vs raj_v3:

| bot | J3, 11 sessions (one disturbed run excluded, seed re-run) | every team-field session we ran (J, J2, J3, J4) |
| --- | --- | --- |
| raj_v6 | +4.9k (t +1.0, 6/11), +585 orders (t +3.3); live-like +79; field points 2nd | **27: +8.3k (t +2.0, 17/27), +614 orders (t +4.5)** |
| raj_v10 | +3.3k (t +0.6, 7/11), +884 orders (t +2.7); **+193; field points 1st** | 21: -2.8k (t -0.6), +669 orders (t +3.6) |
| raj_v8 | -2.5k (t -0.3), +534 orders (t +2.3); +41; 6th | 24: -0.0k, +541 orders (t +3.0); vs raj_v6 -6.0k (t -1.5) |
| raj_v11 | -7.2k (t -0.9), +406 orders; -20; 12th | 11: same |
| raj_v12 | (not in J3) | 10 (J4): -4.0k (t -0.6, 4/10), +514 orders (t +2.6); vs raj_v6 -11.8k (t -1.6): dropped |
| raj_v4 | -3.2k (t -0.6), -396 orders (t -2.1); -190; 14th | 27: -1.0k (t -0.4), -305 orders (t -2.6) |

The small-order code adds ~550-900 orders a session at the same notional and does not cost PnL. **sep_all costs PnL in
the crowded team field**: raj_v8 - raj_v6 is -7.4k (t -1.8) over J3's 11 sessions at equal flow, so it is dropped.
**Hem's add-ons add orders**: raj_v10 - raj_v8 is +5.8k (t +1.2) and +350 orders. raj_v12 (raj_v6 + those add-ons) is
in field J4 (`round9/fields/bt9_j4.json` = J3 with raj_v12 in raj_v11's seat).

J4 block 1 (seeds 979017-979019): raj_v6 +5.3k / +868 orders vs raj_v3 (live-like +193, field points 2nd); raj_v12
-6.6k / +909 orders (+152, 4th); raj_v10 -21.1k; raj_v8 -22.2k. Over J3 + J4 (14 sessions), raj_v8 - raj_v6 = -11.7k
(t -2.7). Over 20 team-field sessions, raj_v6 - raj_v3 = +8.1k (t +1.8), +599 orders (t +3.6). 
J4 at 10 sessions (979022 excluded twice and re-run): **raj_v6 +7.8k / +718 orders vs raj_v3 (live-like +190, field
points 1st, P(1st) 0.61)**; raj_v12 -11.8k vs raj_v6 (t -1.6): dropped; raj_v8 -8.7k vs raj_v6. Over 27 team-field
sessions, **raj_v6 - raj_v3 = +8.3k (t +2.0, 17/27), +614 orders (t +4.5)**; raj_v8 - raj_v6 = -6.0k (t -1.5, 24).
In the solo field I, raj_v8 beat raj_v6 instead (3 seeds). Field K (one seat of ours against J4's rivals: raj_v3 /
raj_v6 / raj_v8 on the same seeds) settles which one to submit. After 3 seeds: **raj_v6 -2.2k (t -0.9), +1,156 orders
(t +2.2), -1.37M notional (t -3.4) vs raj_v3, live-like +90**; raj_v8 -24.4k (t -1.5), live-like -257, and -22.1k vs
raj_v6: **raj_v8 dropped**. raj_v6 moves 6-7k a session of flow spending from orders above 12k notional to small ones
(same in J4). Field K continues with raj_v3 and raj_v6 only.
After 4 seeds: raj_v6 -1.7k (t -1.0, 1/4), +1,175 orders (t +3.2, 4/4), -1.24M notional (t -3.9) vs raj_v3,
**live-like +104**.
After 6 seeds: **raj_v6 -6.5k (t -2.0, 1/6), +1,019 orders (t +3.6, 6/6), -1.44M notional (t -2.6), live-like +55**;
field points 2nd in its field (raj_v3 1st in its own). The PnL difference is noise-sized (the decomposition swings
between the customer and the exchange side from field to field); the orders gain and the notional loss are stable.
raj_v13 (raj_v6 with flow_bonus_bps 12) is the attempt to keep the orders and win back the notional (field K_d).
After 3 seeds raj_v13 wins the orders above 12k notional back (+1.0M a session on them vs raj_v3) at -11.0k PnL
(t -11.1, 0/3) vs raj_v3 and -8.8k vs raj_v6; live-like +103 (raj_v6 +90 on the same seeds).
**After 6 seeds: raj_v13 -5.0k (t -1.4), +1,020 orders (t +3.2), +0.87M notional vs raj_v3, live-like +158** (raj_v6
+55); vs raj_v6 +1.6k (t +0.2), orders equal, +2.32M notional (t +2.1). Best of the three in field K; next the team
field J5 (J4 with raj_v13 in raj_v12's seat).
In team field J5 (3 seeds, next to raj_v6 and raj_v8) raj_v13 fills only 87 small orders a session (alone in K:
1,065): its larger notional bonus lowers its budget multiplier, so its siblings take the small orders. J5 understates it
(live we have one seat), but raj_v13 is weaker than raj_v6 against a raj_v6-like small-order rival. Every team-field
session pooled (30): raj_v6 - raj_v3 +4.9k (t +1.1), +559 orders (t +4.4). Next: more one-seat field K seeds.
**Field K at 9 seeds: raj_v13 - raj_v3 -6.0k (t -1.8, 3/9), +645 orders (t +2.3), notional +0.13M (t +0.1); live-like
+62, field points 3,294 vs raj_v3's 3,355.** The edge over raj_v3 is small and not clearly positive. Next: raj_v6 on the same
seeds (K_b 980006-980008).
**All three at 9 seeds in field K:** raj_v6 -4.5k (t -1.1), +816 orders (t +2.9), -1.60M notional (t -2.0), live-like +35;
field points raj_v3 3,355 (2nd), raj_v13 3,294 (2nd), raj_v6 3,027 (5th). **In the one-seat field neither beats raj_v3: keep
raj_v3 (the submission).**
Live-like = grid-mean points vs raj_v3 on the live-like table (`round8/harsh/live_points.py`).

Details: `round9/TEAM_BOTS.md` (team field, fields J / J2 / J3 / J4), `round9/SMALL_ORDERS.md` (raj_v5-raj_v9, fields E-I),
`round9/NEW_METHOD.md` (raj_v4). Not numbered: settings that were tested and clearly lost (sz_c2, sz_dyn, sz_c3s, sz_c6s,
the wider / last / q4 caps, c4s_lf20, c4s_lean); they stay as parameters of the source files.

To change a bot, edit its source or generator (`round9/strategies/make_small.py`, `make_fade.py`, `make_hem.py`) and run
`python3 round9/raj_bots/make_raj_bots.py --check` (needs numpy and the kit).
