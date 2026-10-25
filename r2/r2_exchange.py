"""Round 2 exchange: replays r2_data.csv, settles with r2_settlement_rules.csv, products A-E.

Participants normally start it through r2/r2_demo.py. It is an ordinary exchange config, so this also
works from the kit folder:

    python -m rfq.exchange --config r2.r2_exchange --rounds 12

Products and settlement (r2_settlement_rules.csv):
    A, B   LAST_PRICE (independent)
    C      2*A        (trades near 2A)
    D      2*B        (trades near 2B)
    E      C + D      (trades near C + D)

Position limits come in two tiers:
    end of session   max_long / max_short: checked once, at settlement
    during session   interval_max_long / interval_max_short = 2x the end-of-session limits: checked at
                     every interval boundary (before matching), and exchange trades that would take a
                     position further beyond them are rejected
The same penalty per unit beyond a limit applies at both. Customer fills may take a position past
either limit; the penalty applies at the next checkpoint unless it is reduced first.

The environment variables of kit/replay_exchange.py apply (RFQ_DEMO_DATA, RFQ_DEMO_RULES,
RFQ_DEMO_START, RFQ_DEMO_SEED, RFQ_DEMO_PRODUCTS, RFQ_DEMO_RFQS).
"""
import os
from pathlib import Path

from kit.replay_exchange import build as build_replay

HERE = Path(__file__).resolve().parent
DATA = os.environ.get("RFQ_DEMO_DATA", str(HERE / "r2_data.csv"))
RULES = os.environ.get("RFQ_DEMO_RULES", str(HERE / "r2_settlement_rules.csv"))

# End-of-session limits (units, long and short). C = 2A, D = 2B and E = C + D = 2A + 2B, so the
# limits leave room to hedge a full E position with C and D, or with A and B.
SESSION_END_LIMITS = {"A": 50, "B": 50, "C": 25, "D": 25, "E": 20}
INTERVAL_LIMIT_MULTIPLE = 2
# Penalty per unit beyond a limit and exchange fee per unit, roughly in proportion to price.
PENALTY_PER_UNIT = {"A": 1.0, "B": 0.5, "C": 2.0, "D": 1.0, "E": 3.0}
FEE_PER_UNIT = {"A": 0.01, "B": 0.01, "C": 0.02, "D": 0.02, "E": 0.03}

PRODUCT_SPECS = {
    key: {"tick_size": 0.01, "lot_size": 1,
          "max_long": limit, "max_short": limit,
          "interval_max_long": INTERVAL_LIMIT_MULTIPLE * limit,
          "interval_max_short": INTERVAL_LIMIT_MULTIPLE * limit,
          "breach_penalty_per_unit": PENALTY_PER_UNIT[key], "fee_per_unit": FEE_PER_UNIT[key]}
    for key, limit in SESSION_END_LIMITS.items()
}


def build():
    missing = set(PRODUCT_SPECS)
    config = build_replay(DATA, RULES, PRODUCT_SPECS, default_spec={})
    missing -= {p.product_id for p in config.products}
    extra = {p.product_id for p in config.products} - set(PRODUCT_SPECS)
    if missing or extra:
        raise ValueError(f"{Path(DATA).name} must have exactly the products {sorted(PRODUCT_SPECS)}; "
                         f"missing {sorted(missing)}, unexpected {sorted(extra)}")
    return config
