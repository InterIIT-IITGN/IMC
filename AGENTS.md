# AGENTS.md: guide for coding agents and teammates (team 3089, IMC dealer-bot competition)

Read this first, then `CLAUDE.md` (long project notes; the scoring section is the authoritative summary) and `round4/DATA_POLICY.md`.
Any tool can use this file (Antigravity, Codex, Cursor, Claude Code, ...). Shell commands are run from the repo root.

## What we are building
A `Dealer` class (one file, `<team>_roundN.py`) that quotes prices on customer RFQs and trades on a simulated exchange.
The organisers run it against rival dealers over many sessions. Rounds 1-3 are done; **Round 4 is the current round**
(200 products P001..P200, 50 RFQs per interval, 100 intervals per session, 100 sessions, round points P = 1,000).

## Scoring: the objective is points, not PnL
Three rankings, each worth `((N - r) / N)^2 x weight`, N = 23 teams, dense ranking, r = 0 for 1st:

| Ranking | Weight | Who is ranked |
| --- | ---: | --- |
| Net PnL | P | teams with a positive average PnL over the sessions |
| Customer volume | P/2 | those teams, by customer notional (quantity x price) summed over sessions |
| Customer orders | P/2 | those teams, by RFQs filled summed over sessions |

Zero or negative average PnL = no points at all. So: keep average PnL clearly positive, then win customer volume and orders.
Exchange trades (hedges, arb) earn no volume or orders credit; they only count in PnL.

## Bot rules (a submission that breaks them is disqualified or fails)
- Python 3.11 syntax. Imports: standard library, `numpy`, `rfq.sdk` only. No file, network or subprocess access at runtime;
  constants are compiled into the file. Every parameter has a default.
- Every method returns within 1 second and never raises (wrap in try/except). State is per session.
- API: `quote(orders, market, portfolio) -> {order_id: price or None}`, `hedge(market, portfolio) -> [(product, "BUY"|"SELL", qty)]`,
  optional `on_customer_result(result)`. Read limits, lots, ticks and fees from `market["products"]`; never hard-code them.
- Submission file name: `3089_round4.py` plus a short `3089.md` strategy note. In both: write the team as `iit_3089` only, no names of
  people, no mention of earlier rounds' strategies or other teams' bots. The note is a plain, basic explanation of the strategy.
- Fit constants on **training rows 0-1800** of `r4/r4_data.csv` only (see `round4/DATA_POLICY.md`). Rows 1900-2400 are development,
  rows 2401-3000 are the reserved holdout: never fit on them.

## Layout
| Path | What |
| --- | --- |
| `r4/` | organisers' Round 4 kit: `r4_data.csv`, `r4_rfqs.csv`, `r4_settlement_rules.csv`, `r4_exchange.py`, `r4_participant.py`, `r4_demo.py`. Do not edit. |
| `rfq/`, `kit/`, `r1/`..`r3/`, `demo/` | organisers' engine and earlier kits. Do not edit. |
| `round4/sim/` | our Round 4 simulator (`r4sim.py`, `points.py`, `synth_gen.py` price generator, `splits.py`, `test_sim.py`) |
| `round4/arena/` | arena CLI (`arena.py`), parameter search (`grid.py`), `solo.sh`, saved results in `results/` |
| `round4/strategies/` | our bots (`kalp_r4_v1/v2.py`, `embed.py` writes the resolved settlement rules into a bot file) |
| `round4/rivals_team/` | teammates' bots imported for comparison (`raj_r4_v3/v4/v5.py`, `harsh_r4_v1.py`) |
| `round4/final_submission/` | the current submission files (`3089_round4.py`, `3089.md`) |
| `round4/analysis/` | price / settlement-rule analysis scripts and `resolved_rules.json` |
| `out/` | scratch outputs, git-ignored |

## Facts about Round 4
- P001-P030 settle at their last price. They are independent driftless random walks (tick sd 0.2-0.5%), no usable trend.
- P031-P200 settle as linear formulas of other products (chained down to P001-P030; many have a constant and/or a `rand(lo, hi)` term
  drawn once per session, valued at its mean for fair value). Their exchange price tracks the formula plus a small mean-reverting gap
  (AR(1) phi ~0.93 per tick); that gap is the main exchange PnL source.
- Position limits are two-tier (during session = 2x end of session); breaching costs a per-unit penalty at each interval boundary and at
  settlement. Formula products have small limits (5-25) and penalties up to ~199 per unit.
- Customer types are given in `r4/r4_participant.py` (`CUSTOMER_TYPES`): smart, dumb, normal. The effect on prices is small.
- The local `rfq/settlement.py` cannot parse `rand()`, so `r4/r4_demo.py` fails on the kit's rules file. Use a copy of the rules
  with each `rand(lo, hi)` replaced by its mean (`--rules FILE`), e.g. for the pre-flight check:
  `python r4/r4_demo.py --bot round4/final_submission/3089_round4.py --rules RULES_NORAND.csv --check-only`.

## Commands
```bash
python round4/sim/test_sim.py                                   # simulator tests (~2 s); run after touching round4/sim
python round4/sim/synth_gen.py validate                         # synthetic generator vs train vs holdout statistics
# 23-bot arena: all listed bots play the SAME sessions against (23 - len(bots)) rivals
python round4/arena/arena.py BOT[:{"param":1}] [BOT ...] --mode synthetic --intervals 100 --sessions 24 --pop competitive,volwar,hogwar
python round4/arena/arena.py BOT --mode holdout --sessions 12      # reserved rows 2401-3000, sessions capped at 59 intervals
python round4/arena/arena.py BOT --mode synthetic,holdout --limits abs,vol --pop all
python round4/arena/grid.py BOT --stage oat                     # one-at-a-time parameter sweep; --stage random / eval; --objective volume
```
Arena output per cell: POINTS (max 2,000), PnL / volume / orders components, average PnL per session, orders, notional, ranks, eligibility.
Rival populations (`competitive`, `volwar`, `hogwar`, `naive`, `sleepy`) and the hidden-customer-limit models (`--limits abs|vol`)
are our assumptions, not facts. Candidates in one run split the customer flow, so compare them head to head, or run one bot per run
for absolute numbers. A 100-interval session of a heavy bot takes 5-25 s of CPU; keep runs in the background and poll their output.

## How to work here
- Measure with paired comparisons on identical sessions (same seeds). One session is noisy. Tune on one seed range, validate on another.
- Never tune and report on the same data. Synthetic data for tuning, holdout and fresh seeds for confirmation.
- Log every idea tried (good or bad) with numbers in `round4/experiments_log.md`; put raw arena outputs in `round4/arena/results/`.
- Do not edit the organisers' folders. Do not commit `out/` or large scratch files.
- Work on a feature branch, commit with clear messages, and open a pull request to `main`. Never force-push shared branches.
- Be honest in reports: say what was and was not tested, and which assumptions the simulator makes.
