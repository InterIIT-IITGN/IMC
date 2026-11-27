"""Our best estimates of Round 8's hidden settings (the live ones are not published).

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

DEFAULTS = {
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


def settings(overrides=None):
    s = copy.deepcopy(DEFAULTS)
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
