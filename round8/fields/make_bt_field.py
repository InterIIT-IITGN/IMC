"""Write a 23-bot backtester field: our candidates first, then the arena crowd (kalp_r8_core with the mixed6 settings) and
kit impact_dealers as the weak part of the field.

    python round8/fields/make_bt_field.py OUT.json NAME=FILE[:JSON] ...      (candidates; the rest of the 23 is filled)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# The crowd: kalp_r8_core.py with these settings (3 fast "racers" + 3 balanced bots)
RACER = {"book_lambda": None, "book_gamma": 0.75, "book_formula": False, "book_vs_screen": False, "book_frac": 1.0,
         "cap_frac": 0.97, "order_bonus": 3.0}
BAL = {"book_formula": True, "book_vs_screen": False, "cap_frac": 0.97, "book_frac": 1.0, "hedge_frac": 0.99,
       "book_gamma": 1.5, "order_bonus": 6.0, "vol_bonus_bps": 6.0, "bonus_budget": 50.0}
CROWDS = {"mixed6": [RACER] * 3 + [BAL] * 3}


def main():
    out, specs = sys.argv[1], sys.argv[2:]
    field = []
    for s in specs:
        name, rest = s.split("=", 1)
        path, _, prm = rest.partition(":")
        field.append({"name": name, "file": path, "params": json.loads(prm) if prm else {}})
    for j, prm in enumerate(CROWDS["mixed6"]):
        field.append({"name": f"crowd{j}", "file": "round8/strategies/kalp_r8_core.py", "params": prm})
    k = 0
    while len(field) < 23:
        k += 1
        field.append({"name": f"impact{k:02d}", "file": "examples/impact_dealer.py", "params": {}})
    assert len(field) == 23, len(field)
    Path(out).write_text(json.dumps(field, indent=1))
    print(f"{out}: {len(specs)} candidates + 6 crowd + {k} impact_dealer")


if __name__ == "__main__":
    main()
