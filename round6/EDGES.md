# Round 6: open rule questions, extra edges and the code versions for each

Started 2026-11-08 from two Discord questions (below). Every unclear rule gets a code switch, so each answer maps to a
build. Experiments are in `experiments_log.md` (E23 onwards).

## 1. Questions raised on Discord

### Q1. Do smart customers know about the price events?

- `note.md` says a customer's side agrees with "where the product's **fair value** goes over the next few intervals". An
  event multiplies the fair value for good, so a literal reading says the jump is part of what smart customers predict.
- It is just as plausible that the organisers draw sides from the diffusion only and add the event on top.
- **The history cannot settle it.** `r6_data.csv` has no events: two |z| > 4.5 row moves against one expected by chance,
  kurtosis 0.01, and interval-start rows are no more volatile than the other rows (`analysis/eda_edges.py`, E1).
- Versions (`event_mode` switch in the bot, `event_informed` in the sim):

  | Answer | Bot setting | What it does |
  | --- | --- | --- |
  | yes, customers see the jump | `event_mode="informed"` | adds each window's jump variance to the RFQ's expected move, so the RFQ's move is bigger and lands on the event leg, spread over the landing intervals |
  | no, the jump is a coin flip nobody knows | `event_mode="off"` (default) | treats the signal as diffusion only. Risk-neutral, so no position change. `event_scale < 1` can shrink capacity in the window if the team wants less variance |

### Q2. Ten bots each buy 100 lots of the same asset at P. Is the price P·e^(100/k) or P·e^(1000/k)? In what order?

- **The note answers the first part:** the impact adds up. Every order "moves the price to P·e^(±n/k) at once". The
  outstanding impact on a product is the sum over all dealers, capped at a hidden cap; lots beyond the cap fill at the
  capped price. So the end price is P·e^(1000/k) (or the cap), and each bot gets a different average fill.
- **The order is not stated.** Most likely it is arrival order at the server, so speed matters. Our sim shuffles the order
  randomly; `order_mode="fixed"` (new) makes the order follow the bot list, so we can test "we are always last".

## 2. Other ambiguous rules and their switches

| Question | Versions in the code |
| --- | --- |
| Does `price_version` move on impact updates? (the note says impact updates "don't count towards staleness") | bot: version-rate clock (already handles both). New `fair_mode="hybrid"` anchors fair on the formula-implied legs, so the bot no longer depends on telling impact from fair moves. Sim: `version_on_trade` |
| Are simultaneous trades processed in arrival order? | sim `order_mode` random / fixed; bot: `fade`, `book_rows` retries, limit prices |
| Customer limit band (hidden, "a few bps") | sim `limit_bps`; bot `limit_hi_bps` / `lim_lo_bps` |
| Customer horizon ("the next few intervals"; history says exactly 5) | bot learns the horizon profile online (`profile_learn`) |
| Cross-impact fraction of a leg trade on formula products ("slightly") | sim `damping`; `hybrid` fair is robust to it |

## 3. What the extra EDA found (`analysis/eda_edges.py`, `analysis/eda_formula_fair.py`)

| Check | Result | Edge? |
| --- | --- | --- |
| E1 jumps / events in the history | none (Gaussian) | no; Q1 cannot be tested |
| E2 are correctness draws independent across RFQs? | yes: P(same correctness) 0.492 vs 0.500 expected for different customers, 0.498 vs 0.503 for the same customer; residual correlation -0.002 | confirms summing the signals |
| E3 accuracy by position in the interval, RFQ count, session time, depth, size | flat within noise | no |
| E3 accuracy by side | BUYs agree less than SELLs for every type (neutral 0.482 vs 0.525) | no: the history drifted down. It is the sample's path, not a rule |
| E4 calibration of the aggregated signal | slope 1.07, corr 0.126; cubic term ~0; top-decile hit rate 64% | linear model is right |
| E5 do sides follow the past move? | no (0.50-0.51) | no |
| E6 composition | uniform customers, products, sizes; RFQ count uniform 0..300 (mean 159, sd 85) | no |
| E7 tick | 1.0 bps on independent, 0.4 bps on formula products, max 3.5 bps | quotes are rounded to the tick: small |
| **Formula-implied fair of the legs** | 7-36 formula products per leg, full rank. A weighted LS of the 250 formula screens on the legs gives each leg's price within **1.8 bps**; with 20 formula products impacted by 50 bps, a Huber fit stays within **3.3 bps** | **yes**: a fair estimate that does not depend on spotting impact |

The data holds no further statistical edge: the signal model is already right. The remaining edges come from the market's
structure.

## 4. Structural edges (new code)

1. **Fade the crowd (`fade=True`).**
   - Customers and settlement use the fair price, impact decays, and the impact is capped.
   - So when other dealers push a product's screen beyond what the signal is worth (screen above fair·e^(m + fee + margin)),
     selling into it is profit, even when the signal says up. Buying works the same way when the screen is pushed down.
   - Size: q = k·(I − m − fee − margin), so every lot is profitable. A limit price stops us if another fader got there first.
   - The fade position is bought back cheaply by the alpha book once the impact has decayed.
   - The more crowded the field, the more this earns. Against no crowd it never triggers.
2. **Hybrid fair (`fair_mode="hybrid"`).**
   - Anchor every product's fair on the robust formula-implied legs. The tracked fair (screen less estimated impact) may
     deviate from the anchor by at most `hyb_clip_bps`.
   - This protects customer quotes and the fade from mistaking crowd impact for a fair move, whatever `price_version` does.
3. **Book retries (`book_rows`). Dropped.** If the crowd got there first at row 0, the limit-priced book chunks are
   rejected. Retrying on later rows was meant to buy after the crowd's impact decayed, but it pays the crowd's impact
   instead: −4.0k (se 1.4k) in arena A1.
4. **Event-informed signal (`event_mode="informed"`):** see Q1.

### Verdict: hybrid + fade in six crowded arenas (E25, E27; 12 sessions x 60 intervals, paired, same seeds)

PnL difference vs `kalp_r6_balanced` (se in brackets). `hf` = hybrid + fade (margin 5 bps, k 1); `hf_k05` = half size.

| Arena (crowd, order) | balanced PnL | hf | margin 2 | margin 10 | **hf_k05** |
| --- | ---: | ---: | ---: | ---: | ---: |
| A1 6 leg racers, random order | 28.1k | +12.1k (1.4k) | | | |
| A2 6 leg racers, **we are always last** | 28.3k | +5.5k (1.2k) | +5.3k (1.2k) | +6.4k (1.1k) | **+6.5k (1.2k)** |
| A3 3 racers + 3 balanced-like, random | 12.1k | +4.3k (2.0k) | +4.1k (2.9k) | +5.9k (2.2k) | **+4.4k (2.7k)** |
| A4 6 flow-only hedgers (no crowd impact) | 32.4k | +0.1k (0.6k) | −1.9k (0.8k) | −0.0k (0.6k) | **+0.0k (0.6k)** |
| A5 6 leg racers, price_version moves on trades | 24.2k | +12.2k (1.3k) | +15.1k (1.7k) | +10.9k (1.9k) | **+11.2k (1.5k)** |
| A6 6 racers on **every** product | 12.8k | +102.4k (3.6k) | +100.0k (4.1k) | +102.9k (3.5k) | **+110.0k (3.4k)** |

- The fade never loses: neutral when nobody races (A4), large when rivals race (A6: their impact cost turns into our
  income, impact cost −138k = we are paid).
- Margin 2 bps over-trades when there is nothing to fade (A4, −1.9k). Margin 5-10 and half size are equally good; **the
  builds use margin 5, k 0.5** (best or tied in 4 of 5 arenas, smallest exchange volume).
- Fees rise (A6: 1.3k → 11k) and the fade adds a few penalty units, no breaches, no errors.

## 5. Ideas noted, not built (low value or no lever)

- **Learn the customer limit band** from expired RFQs. Only useful when nobody else quotes; with ~20 teams that is rare.
- **Predict rivals' hedge flow** from the customer results (we see every fill price and side): a dealer that hedges every
  fill trades predictably at the next row. There are no resting orders, so the only lever is to fade the impact after it
  happens, which the fade already does.
- **Pre-position before RFQs:** there is no information before the interval starts.
