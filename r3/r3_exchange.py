"""Round 3 exchange: replays r3_data.csv AND r3_rfqs.csv, settles with r3_settlement_rules.csv, products A-C.

Participants normally start it through r3/r3_demo.py. It is an ordinary exchange config, so this also
works from the kit folder:

    python -m rfq.exchange --config r3.r3_exchange --rounds 12

Products and settlement (r3_settlement_rules.csv):
    A, B   LAST_PRICE (independent)
    C      A + B      (trades near A + B)

Customers: 20 RFQs per interval from a fixed roster of customers, named by customer_id. The demo
replays the RFQs of r3_rfqs.csv in step with the prices of r3_data.csv (session interval 1 is the
history interval of --start-row), so the customers and the prices they saw are the history's.
Hidden customer limits are drawn at random; they are not in the history.

Position limits come in two tiers, as in Round 2 (see r2/r2_exchange.py): max_long / max_short at
settlement, interval_max_long / interval_max_short = 2x those at every interval boundary.

The environment variables of kit/replay_exchange.py apply (RFQ_DEMO_DATA, RFQ_DEMO_RULES,
RFQ_DEMO_START, RFQ_DEMO_SEED, RFQ_DEMO_PRODUCTS), plus RFQ_DEMO_RFQ_HISTORY (the RFQ file);
RFQ_DEMO_RFQS is ignored.
"""
import os
from pathlib import Path

from kit.replay_exchange import build as build_replay
from rfq.models import ReplayCustomers

HERE = Path(__file__).resolve().parent
DATA = os.environ.get("RFQ_DEMO_DATA", str(HERE / "r3_data.csv"))
RULES = os.environ.get("RFQ_DEMO_RULES", str(HERE / "r3_settlement_rules.csv"))
RFQ_HISTORY = os.environ.get("RFQ_DEMO_RFQ_HISTORY", str(HERE / "r3_rfqs.csv"))
TICKS_PER_INTERVAL = 10

SESSION_END_LIMITS = {"A": 50, "B": 50, "C": 25}
INTERVAL_LIMIT_MULTIPLE = 2
PENALTY_PER_UNIT = {"A": 1.0, "B": 0.5, "C": 1.5}
FEE_PER_UNIT = {"A": 0.01, "B": 0.01, "C": 0.02}

PRODUCT_SPECS = {
    key: {"tick_size": 0.01, "lot_size": 1,
          "max_long": limit, "max_short": limit,
          "interval_max_long": INTERVAL_LIMIT_MULTIPLE * limit,
          "interval_max_short": INTERVAL_LIMIT_MULTIPLE * limit,
          "breach_penalty_per_unit": PENALTY_PER_UNIT[key], "fee_per_unit": FEE_PER_UNIT[key]}
    for key, limit in SESSION_END_LIMITS.items()
}


def build():
    start = int(os.environ.get("RFQ_DEMO_START", "0"))
    customers = ReplayCustomers.from_csv(RFQ_HISTORY, start_interval=start // TICKS_PER_INTERVAL,
                                         limit_offset=(0.05, 0.25))
    config = build_replay(DATA, RULES, PRODUCT_SPECS, default_spec={}, customers=customers)
    ids = {p.product_id for p in config.products}
    if ids != set(PRODUCT_SPECS):
        raise ValueError(f"{Path(DATA).name} must have exactly the products {sorted(PRODUCT_SPECS)}; "
                         f"missing {sorted(set(PRODUCT_SPECS) - ids)}, unexpected {sorted(ids - set(PRODUCT_SPECS))}")
    return config
