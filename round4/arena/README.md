# Round 4 arena

`arena.py` plays every candidate bot in the **same** sessions (they compete with each other and with rivals for the RFQs), fills the remaining
teams of N = 23 with rivals from a `round4/sim/points.py` population, scores each simulated round with the competition formula (CLAUDE.md,
P = 1,000, r = 0 for 1st, PnL ranking only for positive average PnL, volume and orders only among those with >= 1 customer trade) and prints a
leaderboard. Engine, prices, customers and rivals: `round4/sim/README.md`.

```bash
python round4/arena/arena.py BOT [BOT ...]                                   # default: competitive+volwar x synth+replay x abs limits
python round4/arena/arena.py 'round4/strategies/x.py:{"edge":0.05}' round4/strategies/y.py --pop all --limits abs,vol --rounds 3 --sessions 40
python round4/arena/arena.py BOT --customers strong --intervals 20 --income 400 --dump out/arena.json
```

| Option | Default | |
| --- | --- | --- |
| `--pop` | `competitive,volwar` | `naive`, `competitive`, `volwar`, `sleepy`, `hogwar` or `all` |
| `--source` | `synth,replay` | synthetic random-walk legs + typed customers, and/or windows of `r4_data.csv` with the real RFQs |
| `--limits` | `abs` | customers' hidden limit: `abs` (0.05-0.25 price units from the exchange price, as `r4_exchange.py`), `vol` (same fraction of the product's per-interval vol) |
| `--customers` | `default` | smart/dumb price impact: `clean`, `default`, `strong` (synth only) |
| `--rounds` x `--sessions` | 2 x 30 | each round is scored once; sessions of a round are averaged / summed like a real round |
| `--intervals` | 10 | intervals per session |
| `--income` | 200 | scale of the rivals' unsimulated side books (PnL ranking only) |
| `--seed0`, `--jobs`, `--dump` | 1, all cores, - | |

Bot specs are `path` or `path:{json}`; the bot file must define `Dealer` (organisers' API: `quote(orders, market, portfolio)`, `hedge(market,
portfolio)`, optional `on_market`, `on_fill`, `on_customer_result`). Labels must be unique. With several candidates, the field has 23 - k rivals, and
candidates split the flow among themselves, so compare variants in a single-candidate run when you want an absolute number.

Per cell (population x source x limit mode): POINTS (mean over rounds, max 2000) with sd and min over rounds, the pnl/vol/ord components, mean
per-session PnL, filled RFQs and customer notional per session, places 1-23 in the three rankings, eligibility % of rounds, and the number of sessions
in which the bot raised or timed out (`stop`). Then the leaderboard: mean points over cells, worst cell, mean PnL, mean volume / orders place,
eligibility. Cost: ~0.1 s per session plus the bot's own time (4 cores).
