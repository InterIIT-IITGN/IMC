# Round 2

Data from the organisers (received 2026-10-22): [`data/r2_data.csv`](data/r2_data.csv) (1201 rows, 0.5 s steps) and
[`data/r2_settlement_rules.csv`](data/r2_settlement_rules.csv).

Products and settlement rules (new in round 2: five products, with a product that settles on two others):

| Product | Settles at |
| --- | --- |
| A | LAST_PRICE |
| B | LAST_PRICE |
| C | 2*A |
| D | 2*B |
| E | C + D (so 2*A + 2*B) |

The rest of the kit (`rfq/`, `demo/`, `examples/`, `PARTICIPANTS.md`) is byte-identical to the round 1 kit; only the data
and rules are new. Our `demo/run_demo.py` and `README.md` are our extended versions and were left alone.

Products C, D and E get the default demo settings (tick 0.01, lot 1, limits +-50, fee 0.01) unless you pass `--products`.
Read the real limits and fees from `market["products"]` in the bot.

## Commands

```bash
python demo/run_demo.py --bot strategies/round2/<file>.py --data round2/data/r2_data.csv --rules round2/data/r2_settlement_rules.csv --check-only
python tools/backtest.py strategies/round2/<file>.py --data round2/data/r2_data.csv --rules round2/data/r2_settlement_rules.csv --seeds 1-8
```

Bots go in `strategies/round2/`, write-ups in `strategy_explanations/round2/`.
