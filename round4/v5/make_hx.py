"""Write round4/strategies/raj_r4_hx.py = Harsh v1 (round4/strategies/harsh_r4_v1.py, r4_harsh 3075d13) with three
defaults changed by the V5 findings, and a docstring that says so. No other line of Harsh's code changes.

    exchange_weight .5 -> 1.0   quote reference = exchange price (a fill is traded back there; customers' limits are
                                measured from it)
    risk 1e-4 -> 1e-5           bigger gap book (the PnL rank is contested by near pure books)
    flow_weight 0 -> .005       smart / dumb customer-impact drift (~0.046 of an interval sd per RFQ, the training
                                estimate at 30 ticks; Harsh's own flow model, previously switched off)
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "round4/strategies/harsh_r4_v1.py"
OUT = ROOT / "round4/strategies/raj_r4_hx.py"

OLD_SIG = "    def __init__(self, risk=0.0001, horizon=12., shock_weight=.05, sweeps=3,"
NEW_SIG = "    def __init__(self, risk=0.00001, horizon=12., shock_weight=.05, sweeps=3,"
OLD_EW = "                 seed_budget=0., band=1., learn=True, exchange_weight=.5,"
NEW_EW = "                 seed_budget=0., band=1., learn=True, exchange_weight=1.,"
OLD_FW = "                 capacity=1., flow_weight=0., closing_risk=10., rank_target=1.10,"
NEW_FW = "                 capacity=1., flow_weight=.005, closing_risk=10., rank_target=1.10,"
OLD_DOC = '"""Round 4: transaction-cost aware basis book and rank-aware funded RFQ pricing.'
NEW_DOC = ('"""Round 4: transaction-cost aware basis book and rank-aware funded RFQ pricing.\n\n'
           'This file is Harsh v1 (team code, r4_harsh 3075d13) with three defaults changed after the R4 V5 research\n'
           '(round4/v5/ANALYSIS.md): exchange_weight 1.0 (quotes referenced to the exchange price), risk 1e-5 (larger\n'
           'gap book), flow_weight .005 (smart / dumb customer-impact drift). No other line differs.')


def main():
    s = SRC.read_text()
    for old, new in ((OLD_SIG, NEW_SIG), (OLD_EW, NEW_EW), (OLD_FW, NEW_FW), (OLD_DOC, NEW_DOC)):
        if s.count(old) != 1:
            raise SystemExit(f"anchor not found exactly once: {old!r}")
        s = s.replace(old, new)
    OUT.write_text(s)
    print(OUT)


if __name__ == "__main__":
    main()
