"""Assemble single-file bots: header docstring + imports + embedded R6 constants + a strategy body.
    python round6/strategies/build.py  (rebuilds every bot listed in BOTS)"""
from pathlib import Path
HERE = Path(__file__).resolve().parent
CONST = (HERE / "_constants_r6.txt").read_text()
ROSTER = ('ROSTER_R6 = {"UU9Y": 0.560, "FR3J": 0.556, "CJ2K": 0.537, "AC8U": 0.510, "QH3B": 0.508, "VZ2N": 0.510,\n'
          '             "SV6O": 0.495, "WC8J": 0.498, "ZB2X": 0.497, "CE3M": 0.434, "TJ3G": 0.435, "TN8B": 0.452}\n')
BOTS = {"kalp_r6_v1.py": ("_body_v1.py", "Alpha-priced dealer (R6): expected move from every RFQ, inventory skew, limits; optional exchange alpha book."),
        "kalp_r6_core.py": ("_body_core.py", "R6 core dealer: alpha reservation + competitive margin learner (Kaplan-Meier on rival quotes) + limits + exchange alpha book.")}
for out, (body, doc) in BOTS.items():
    text = (f'"""{doc}\n\nBuilt by round6/strategies/build.py from {body}; edit the body, not this file."""\n'
            "import math\n\nimport numpy as np\n\n" + CONST + "\n" + ROSTER + (HERE / body).read_text())
    (HERE / out).write_text(text)
    print("built", out, len(text), "bytes")
