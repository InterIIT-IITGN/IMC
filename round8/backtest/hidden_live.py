"""Our best estimates of the hidden settings of Rounds 8 and 9 (`settings(rn=...)`) (the live ones are not published).

Every value can be overridden per run: backtest.py --hidden '{"LIMIT_BPS": [1, 10]}'.

Estimated from the history (round8/EDA.md):
  ROSTER, HORIZON_INTERVALS   accuracy at the 6-interval move (60 rows, the peak), n ~ 4,150 per customer
  EVENT_RULES                 7 events in 300 intervals -> 9 in 400; window 10 intervals; announced means 0.53-1.48 %
  HALF_LIFE_MULT              1.0 = the kit's PRODUCT_SPECS half-lives. A claim that live half-lives are half the kit's (harsh_r8 README) is UNVERIFIED;
                              PRODUCT_SPECS values (published in market["products"] and used by the exchange alike)
Not observable from the kit, so the demo stand-ins (r8/hidden_demo_config_r8.py) are kept:
  LIMIT_BPS, DAMPING, IMPACT_CAP, HALF_LIFE_SIGMA. Test the bot across a range of these too.
"""
import copy

DEFAULTS_R8 = {
    "ROSTER": {"EL5P": 0.568, "WL2X": 0.567, "HL4I": 0.556,
               "XA9V": 0.510, "KY0S": 0.509, "VC9Y": 0.507, "MF4H": 0.498, "QN1N": 0.496, "MM8M": 0.490,
               "WC5L": 0.454, "FI8G": 0.441, "MH8G": 0.441},
    "HORIZON_INTERVALS": 6,
    "LIMIT_BPS": [3.0, 25.0],
    "DAMPING": 0.01,
    "IMPACT_CAP": [0.003, 0.012],
    "HALF_LIFE_SIGMA": 0.4,
    "HALF_LIFE_MULT": 1.0,
    "EVENT_RULES": [{"products": "independent", "count": 9, "earliest": 2, "latest": 400, "window": 10,
                     "min_mean_pct": 0.5, "max_mean_pct": 1.5}],
}

DEFAULTS = DEFAULTS_R8

# Round 9 (round9/EDA.md): accuracy at the 5-interval move (50 rows, the peak, both halves), whole history, n ~ 3,600 per
# customer; 6 events in 300 intervals -> 8 in 400, announced means 0.56-1.49 %. IMPACT_CAP: the live R7 fit (E13,
# round8/analysis/live), the value every R8 decision run used.
DEFAULTS_R9 = {**copy.deepcopy(DEFAULTS_R8),
    "ROSTER": {"ZM0R": 0.557, "CC8V": 0.544, "VR9J": 0.542,
               "PB8O": 0.508, "OA1C": 0.505, "LZ1V": 0.502, "DO1T": 0.500, "FF1G": 0.498, "KW2X": 0.497,
               "MP8M": 0.448, "RF9R": 0.444, "GB1O": 0.436},
    "HORIZON_INTERVALS": 5,
    "IMPACT_CAP": [0.002, 0.010],
    "EVENT_RULES": [{"products": "independent", "count": 8, "earliest": 2, "latest": 400, "window": 10,
                     "min_mean_pct": 0.5, "max_mean_pct": 1.5}],
}
BY_ROUND = {"r8": DEFAULTS_R8, "r9": DEFAULTS_R9}


def settings(overrides=None, rn="r8"):
    s = copy.deepcopy(BY_ROUND[rn])
    for k, v in (overrides or {}).items():
        if k not in s:
            raise KeyError(f"unknown hidden setting {k!r}; known: {sorted(s)}")
        s[k] = v
    return s


class AsModule:
    """The settings as the attribute bag kit/round_kit.build() expects (like hidden_demo_config_rN)."""
    def __init__(self, s):
        self.ROSTER = s["ROSTER"]
        self.HORIZON_INTERVALS = s["HORIZON_INTERVALS"]
        self.LIMIT_BPS = tuple(s["LIMIT_BPS"])
        self.DAMPING = s["DAMPING"]
        self.IMPACT_CAP = tuple(s["IMPACT_CAP"])
        self.HALF_LIFE_SIGMA = s["HALF_LIFE_SIGMA"]
        self.HALF_LIFE_MULT = s["HALF_LIFE_MULT"]
        self.EVENT_RULES = s["EVENT_RULES"]
