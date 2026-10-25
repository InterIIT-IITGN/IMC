"""Round 1 exchange: replays r1_data.csv, settles with r1_settlement_rules.csv, products A and B.

Participants normally start it through r1/r1_demo.py. It is an ordinary exchange config, so this also
works from the kit folder:

    python -m rfq.exchange --config r1.r1_exchange --rounds 12

Products and settlement (r1_settlement_rules.csv):
    A   LAST_PRICE
    B   2*A        (trades near 2A)

Position limits are end of session only (max_long / max_short), checked at every interval boundary
(before matching) and at settlement; exchange trades that would take a position further beyond them
are rejected. Customer fills may take a position past a limit; the penalty applies at the next
checkpoint unless it is reduced first.

The environment variables of kit/replay_exchange.py apply (RFQ_DEMO_DATA, RFQ_DEMO_RULES,
RFQ_DEMO_START, RFQ_DEMO_SEED, RFQ_DEMO_PRODUCTS, RFQ_DEMO_RFQS).
"""
import os
from pathlib import Path

from kit.replay_exchange import build as build_replay

HERE = Path(__file__).resolve().parent
DATA = os.environ.get("RFQ_DEMO_DATA", str(HERE / "r1_data.csv"))
RULES = os.environ.get("RFQ_DEMO_RULES", str(HERE / "r1_settlement_rules.csv"))

# Round 1 specifications; any other product (e.g. in your own --data file) gets DEFAULT_SPEC.
PRODUCT_SPECS = {
    "A": {"tick_size": 0.01, "lot_size": 1, "max_long": 50, "max_short": 50,
          "breach_penalty_per_unit": 1.0, "fee_per_unit": 0.01},
    "B": {"tick_size": 0.01, "lot_size": 1, "max_long": 25, "max_short": 25,
          "breach_penalty_per_unit": 2.0, "fee_per_unit": 0.02},
}


def build():
    return build_replay(DATA, RULES, PRODUCT_SPECS)
