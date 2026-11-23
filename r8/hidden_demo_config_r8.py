"""Round 8 demo stand-ins for the hidden settings (participant kit).

The demo exchange (r8_exchange.py, through kit/round_kit.py) needs every hidden setting the live
sessions have. These values are MADE UP: they have the live structure, not the live numbers, so don't
fit a bot to them. Estimate the real ones from the history (r8_data.csv, r8_rfqs.csv).
"""
ROSTER = {"DEMO": 0.5}        # unused: the demo replays the history's RFQs
HORIZON_INTERVALS = 3           # unused by the replay
LIMIT_BPS = (3.0, 25.0)
DAMPING = 0.01
IMPACT_CAP = (0.003, 0.012)
HALF_LIFE_SIGMA = 0.4
EVENT_RULES = [
    {"products": "independent", "count": 3, "earliest": 3, "latest": 12, "window": 3,
     "min_mean_pct": 0.5, "max_mean_pct": 1.5},
]
