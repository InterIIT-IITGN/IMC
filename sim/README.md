# Round simulator (`sim/`)

The simulator lets us test bots on the conditions the later rounds will bring, before those rounds' data exists. It plugs
into the **kit's own matching engine** (`rfq.engine.Engine`), so matching, limits, penalties, fees and settlement are the
organisers' code. Bots use the unchanged `quote()` / `hedge()` API.

The presets are informed guesses taken from the problem statement (`IMC_TRADING.pdf`) and from the IMC Prosperity style.
They are meant to be **re-calibrated to each real release** with `sim/calibrate.py`.

## Quick start (from the kit folder)

```bash
python -m sim.runner --bot strategies/sayeed_r1_v2.py --preset beginner  --sessions 1-8
python -m sim.runner --bot strategies/sayeed_r1_v2.py --preset moderate  --sessions 1-6 --field pro:10
python -m sim.runner --bot strategies/sayeed_r1_v2.py --preset difficult --sessions 1-4 --intervals 6
python -m sim.runner ... --override '{"cc.mix_informed": 0.3, "sc.impact_vol_per_limit": 0}'   # any knob
python -m sim.release --preset moderate --world-seed 1 --rows 2401        # write an organiser-style release
python -m sim.calibrate --data data_round_2.csv --rules settlement_rules_round_2.csv   # fit a preset to real data
python -m unittest tests.test_sim -v
```

Seeds work as follows:
- `--world-seed` fixes the round's structure: which products exist, how they relate, and every parameter.
- `--sessions` are path seeds. They give "same model, different random path", as in the statement.
- Releases use path seed 0, and evaluation sessions use 1, 2, …, so tuning on a release and testing on sessions never share a path.

## What is modelled, and where it comes from

| Feature | Source | Module |
|---|---|---|
| Published exact relationships: multiples `k*A + c` and baskets `Σ wᵢXᵢ + c`, optionally nested; exchange price = formula + AR(1) gap, with an optional nonzero premium | PDF beginner tier; demo `B = 2*A`; Prosperity basket premia | `world.py` |
| Several independent groups (sector factors + a market factor) and changing correlations (random-walk factor shares) | PDF beginner and moderate tiers | `world.py` |
| Unpublished relationships: cointegration `P = a + b·leader + OU`, lead–lag (returns follow a leader L updates later) | PDF moderate tier | `world.py` |
| Nonlinear relationships: FX-cross `c·A/B` and power `c·A^γ`, with OU noise | PDF difficult tier ("cash securities, no options", so no option payoffs) | `world.py` |
| Mean-reverting "stable" products, jumpy products | Prosperity-style guess (resin / squid-ink) | `world.py` |
| Regimes (calm / volatile / crisis): volatility ×1 / 1.8 / 3, correlation up, liquidity ×1 / 0.6 / 0.25 | PDF "regime changes, stressed liquidity" | `world.py`, `market.py` |
| Relationship breaks: a cointegration level and slope jump, lead–lag dies, a basket gap stops reverting, a cross or power drifts away | PDF "relationship breaks" | `world.py` |
| Market impact: half-spread, linear depth (cost grows with size), permanent + decaying temporary price impact that propagates through published formulas | PDF "your trading can move prices", "order book with finite liquidity and transaction costs" | `market.py` (`ImpactEngine`) |
| Customers of three types: liquidity, **informed** (sees the price 10–40 updates ahead, trades only on big moves, larger size, wider limits), momentum | PDF "liquidity-driven and information-driven customers" | `customers.py` |
| Hidden limits as absolute (demo), relative to price (the PDF's "0.158·X" example) or vol-scaled; sizes as fixed sets or notional-scaled | PDF + demo | `customers.py` |
| Customer ids: by index (demo), persistent (informed ids learnable), random | Prosperity "informed trader" idea | `customers.py` |
| Product specs: ticks, lots (big lots only on cheap products), multipliers ≠ 1, limits ≈ notional / price, penalties and fees ∝ price | PDF spec list; demo values | `world.py` |
| Rival dealers: `ProDealer` with random edge (vol units), inventory skew, formula-aware or naive hedging, random declines | competent-team stand-in | `opponents.py` |

## Presets (`sim/presets.py`)

| Preset | Products | RFQs per interval | Customers | Exchange |
|---|---|---|---|---|
| `demo` | 2 (A, B = 2A) | 3 | liquidity, absolute limits 0.03–0.30 | fill at the price |
| `beginner` (Round 2 guess) | ~28: 12 sector random walks + MR + jumpy + 6 multiples + 8 baskets (30% nested), small premia | Poisson 15 | liquidity, notional sizes, price-relative limits | fill at the price |
| `moderate` (Rounds 3–5) | 150: 60 factor walks, 8 MR, 6 jumpy, 20 cointegrated, 20 lead–lag, 10 multiples, 26 baskets; drifting correlations | Poisson 50 | 10% informed, 10% momentum, persistent ids, vol-scaled limits | half-spread 0.1σ |
| `difficult` (Rounds 6–9) | 600: + 40 crosses, 40 power, regimes, 15% relationship breaks, lots up to 100, multipliers 0.1–10 | Poisson 80 | 20% informed, 10% momentum | half-spread 0.3σ, full-limit impact 3σ, 40% permanent, book published in `market["book"]` |

**Calibration check:** the `demo` preset reproduces the real demo files (verified in `tests/test_sim.py`):

| | Simulated | Real demo |
|---|---|---|
| A relative move std per update | 0.0032 | 0.0031–0.0033 |
| B − 2A gap std | 0.107 | 0.103–0.105 |
| Gap AR(1) φ | 0.95 | 0.936–0.941 |

On the same preset, v1 makes +9.2 per session with 34.5 fills, consistent with the harness on the real files.

## Calibrating to a real release (`sim/calibrate.py`)

**What it estimates:**
- the volatility range and starting-price range;
- market-factor share;
- for published formulas: gap AR(1) φ, gap sd and premium, multiples vs baskets, basket size;
- structure hints: strongly tied pairs, lead–lag links, mean-reverting and jumpy candidates.

It prints `--override` JSON for `sim.runner` and `sim.release`.

**Validation:**
- On the real demo it returns rel vol 0.00319, gap φ 0.936 and gap sd/value 0.00048, matching the analysis.
- On a simulated moderate release with known truth, it counts the multiples and baskets exactly (10 / 26) and finds the lead–lag
  structure.
- **Known gaps:** it misses slow mean reversion (0 of 8 products with half-lives of 30–200 updates; return autocorrelation is too weak to
  see) and some jumps (2 of 6).

## First findings: v2 on the simulated tiers

Each row is a few sessions against parametric rival fields: 8 on beginner, 6 on moderate, 4 on difficult. These are indications, not tuned results.

| Tier | v2 PnL per session | v2 fills | Best rival fills | What happened |
|---|---:|---:|---:|---|
| beginner | **+160** (100% positive) | 234 | 28 | Formula fair value and basket pair trading carry over to 28 products |
| moderate | **+684** (100% positive) | 225 | 406 | Profitable, but **informed flow**: 16 fills lose −267 within 10 updates, cancelling the entire markout of 189 liquidity fills (+261). The **spread costs 694 per session** of hedging and pair-trading turnover |
| difficult | **−3.9 million** | 22 | 727 | **Self-induced gap chasing**: pair-trading thresholds are absolute (0.07), so on a 2,000-priced, 5-unit-limit product v2's own impact flips the gap every update. That gives 10,417 exchange trades in 3 intervals at about 1% each |
| difficult, pair trading off | −281 (6 intervals) | 22 | 244 | Exit values ignore spread and impact, so effective markups on liquidity flow are negative; informed flow; the pre-hedge pays impact on fills that never come |

What the next bot (v3) needs, in order:
1. **Scale-free thresholds**: gaps in units of each product's own gap std, and edges in volatility units, not absolute prices.
2. **Cost-aware execution**: include the spread and expected impact in exit values, pair entry and pre-hedge size (use `market["book"]` when present), with hysteresis so the bot never trades against its own impact.
3. **Informed-flow defence**: markouts by customer id, size and product, and wider quotes or declines where flow is toxic.
4. **Estimated relationships**: cointegration and lead–lag fair values from the release, with break detection.

## Known limitations

- **These are guesses.** The organisers' generator, customer behaviour, impact model and order-book interface are unknown. The book
  published here (`half_spread`, `impact_per_unit`) is a placeholder; the real API change will come with that round's data release.
- **Impact.** It is linear in size, applies only to exchange trades, and clears instantly when a trade pushes a price.
- **Speed.** A 20-interval difficult-tier session takes about 10–160 s, depending on how much the bot trades. Use `--intervals 6` for quick iteration.
- **No real-time effects.** There are no skipped updates or latency (same as `eval/harness.py`). Use `demo/run_demo.py` for those on the real kit.
