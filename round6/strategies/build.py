"""Assemble single-file bots: header docstring + imports + embedded R6 constants + a strategy body, with the body's
constructor defaults replaced by each strategy's settings (submissions must carry their numbers as defaults).

    python round6/strategies/build.py
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONST = (HERE / "_constants_r6.txt").read_text()
ROSTER = ('ROSTER_R6 = {"UU9Y": 0.560, "FR3J": 0.556, "CJ2K": 0.537, "AC8U": 0.510, "QH3B": 0.508, "VZ2N": 0.510,\n'
          '             "SV6O": 0.495, "WC8J": 0.498, "ZB2X": 0.497, "CE3M": 0.434, "TJ3G": 0.435, "TN8B": 0.452}\n')

# shared settings of the formula-book family (E6/E8 in experiments_log.md)
FB = {"book_formula": True, "book_vs_screen": False, "cap_frac": 0.97, "book_frac": 1.0, "hedge_frac": 0.99,
      "book_gamma": 1.5}

BOTS = {
    "kalp_r6_v1.py": ("_body_v1.py", "Alpha-priced dealer (R6 v1, superseded): expected move from every RFQ, fixed margin.", None),
    "kalp_r6_core.py": ("_body_core.py", "R6 core dealer with the body's own defaults (for experiments).", {}),
    "kalp_r6_alpha.py": ("_body_core.py",
                         "R6 'alpha': PnL first. Alpha-priced customer quotes with a competitive margin learner, exchange alpha "
                         "book on every product (limit-priced, row 0), small order bonus.", {**FB, "order_bonus": 3.0, "bonus_budget": 30.0}),
    "kalp_r6_balanced.py": ("_body_core.py",
                            "R6 'balanced': the alpha strategy buying extra customer orders and notional for the points "
                            "(order bonus 6, volume bonus 6 bps), bonuses fade if realised flow PnL falls below -50 per interval.", {**FB, "order_bonus": 6.0, "vol_bonus_bps": 6.0, "bonus_budget": 50.0}),
    "kalp_r6_volume.py": ("_body_core.py",
                          "R6 'volume': the alpha strategy pushed toward customer volume and orders (order bonus 15, volume "
                          "bonus 10 bps), bonuses fade if realised flow PnL falls below -100 per interval.", {**FB, "order_bonus": 15.0, "vol_bonus_bps": 10.0, "bonus_budget": 100.0}),
    "kalp_r6_flow.py": ("_body_core.py",
                        "R6 'flow': customer flow only (no exchange alpha book): alpha-priced quotes, margin learner, order "
                        "and volume bonuses. Fallback if the exchange is too crowded.",
                        {"book": False, "order_bonus": 3.0, "vol_bonus_bps": 5.0}),
}


def set_defaults(body, overrides):
    i = body.index("    def __init__(self,")
    j = body.index("):", i)
    sig = body[i:j]
    for key, val in overrides.items():
        pat = rf"(\b{key}=)([^,\n]+)"
        if not re.search(pat, sig):
            raise KeyError(f"{key} is not a constructor parameter")
        sig = re.sub(pat, lambda m: m.group(1) + repr(val), sig, count=1)
    return body[:i] + sig + body[j:]


for out, (body_file, doc, overrides) in BOTS.items():
    body = (HERE / body_file).read_text()
    if overrides:
        body = set_defaults(body, overrides)
    text = (f'"""{doc}\n\nBuilt by round6/strategies/build.py from {body_file}'
            + (f" with defaults {overrides}" if overrides else "") + '; edit the body or build.py, not this file."""\n'
            "import math\n\nimport numpy as np\n\n" + CONST + "\n" + ROSTER + body)
    (HERE / out).write_text(text)
    print("built", out, len(text), "bytes")
