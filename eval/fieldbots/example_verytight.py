"""Stand-in for another team: the kit's example dealer with markups U(0.0, 0.03), flattening every position."""
import os

from examples.dealer import Dealer as _Example


class Dealer(_Example):
    def __init__(self, **_ignored):
        super().__init__(edge_range=(0.0, 0.03), seed=int(os.environ.get("RFQ_DEMO_SEED", "0")) * 10 + 5)
