# R4 live-session analysis (organisers' session logs)

Data: the organisers' R4 session folders from `IMC-20261106T085914Z-1-002.zip` (part 2 of the download). It has 51 sessions with `final_pnl.csv`,
21 with `trades.csv`, 53 with `settlement_value.csv` and 30 with `exchange_prices.csv`. 7 sessions have all of trades + settlement + final PnL.
The zip is not in the repo (1.9 GB). Unzip it anywhere and pass the `.../IMC/r4` folder as `R4`.

| Script | Usage | What it shows |
| --- | --- | --- |
| `final_positions.py` | `python -I final_positions.py R4` | mean PnL per team over 51 sessions; end positions (everyone at ±limit) |
| `pnl_decomposition.py` | `python -I pnl_decomposition.py R4 out.csv` | PnL = exchange (base / formula) + customer − fees, per team; reconciles to `final_pnl` exactly |
| `arb_vs_terminal.py` | `python -I arb_vs_terminal.py R4` | gap trading (vs last exchange price) vs settlement terminal term; units and edge per unit |
| `arb_per_product.py` | `python -I arb_per_product.py R4 r4/r4_settlement_rules.csv` | 7669 vs 3089 per product and per fee tier |
| `customer_fills.py` | `python -I customer_fills.py R4 cust.csv` | every customer fill vs the exchange price at fill time (bps), per team / size / customer type |
| `clearing_costs.py` | run in the folder holding `cust.csv` | cost per order and per notional by product price and size; who wins what; interval profile |
| `gap_process.py` | `python -I gap_process.py REPO R4` | gap = exchange − resolved formula: sd, AR(1), predictability; R4 history vs live vs R5 history |
| `customer_markouts.py` | `python -I customer_markouts.py REPO` | customer side vs later price move, per id (R4 and R5 history) |

Findings are in `round5/PLAN.md` §1-§2.
