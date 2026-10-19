"""Arena exchange: the demo exchange with N registered dealers (dealer_1..dealer_N, tokens local-1..local-N).

    RFQ_ARENA_DEALERS   number of dealers to register (default 3)
All other settings come from demo/demo_exchange.py.
"""
import os

from demo.demo_exchange import build as _build_demo


def build():
    config = _build_demo()
    n = int(os.environ.get("RFQ_ARENA_DEALERS", "3"))
    config.dealers = {f"dealer_{i}": f"local-{i}" for i in range(1, n + 1)}
    return config
