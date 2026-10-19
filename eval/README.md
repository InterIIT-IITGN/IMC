# eval/: testing bots the way a round is scored

Every tool here uses the kit's own engine (`rfq/`) and scores with the problem statement's formula:
- **A:** average-PnL rank, worth P;
- **B:** summed customer notional rank, worth P/2;
- **C:** summed customer orders rank, worth P/2.

Each rank scores ((N − r)/N)². Ties share points, and a bot with average PnL ≤ 0 scores nothing.

| Command | What it answers |
|---|---|
| `python eval/robust.py demo --bots auto --suite check --loads 3,36` | Each bot alone vs the kit's 2 example dealers (as in `run_demo.py`), on identical sessions, ranked against each other |
| `python eval/robust.py arena --bots auto --suite check --loads 3,36` | Every bot in the same sessions (the real event puts all teams in one session), seats rotated |
| `python eval/robust.py arena --suite quick --loads 3` | ~5-minute version |
| `python eval/round_eval.py --bots "me=strategies/round1/x.py" --field eval/team_field.txt --data data/synth_check1.csv,data/synth_check2.csv,data/synth_check3.csv --repeats 1 --loads 3,36` | One candidate at a time vs a fixed crowded field (use this to compare versions of the same bot: twins in one session undercut each other) |
| `python eval/final_compare.py a b --prefix eval/out/check_` | Paired comparison of candidates run with `round_eval.py` |
| `python eval/web_arena.py --bots "a=...,b=..." --interval 5 --rfqs 36 ...` | The dashboard arena run headless on the live exchange (real 5 s clock), seats rotated |
| `python eval/offline_twin.py eval/out/X.json --bots-file F --data D --rfqs R` | Re-run live sessions offline to check live vs offline agree |

What makes the results robust:
- **Bots:** `--bots auto` finds every `strategies/**/*.py` with a `Dealer` class and counts identical files once.
- **Price paths:**
  - fresh synthetic windows from the fitted demo model (`data/synth_*.csv`, written by `analysis/make_synthetic.py`) that no bot was tuned on;
  - stress paths (fat tails, 2× volatility, slow/fast gap reversion);
  - both demo files.
  - Each source is scored separately as well as pooled, and every window gets its own customer seed.
- **Failure rules:** the kit's rule, where an exception, a call over 1 s or a bad return value shuts the bot down for the session.
- **Uncertainty:** a block bootstrap over price windows gives expected points, P(1st), and P(round average ≤ 0) for 10- and 20-session rounds.

Results and method: `ROBUST_RANKING.md`, `ROUND_EVAL.md`, `reports/`. Don't tune on the `check` files; make new ones with `make_synthetic.make(name, VARIANTS["base"], 40, seed)` when you need a fresh verdict.
