"""DIAGNOSTIC ONLY (reads the simulator's true fair; never a candidate): the ceiling of a better fair estimate.

Run through round8/agents/impact/bench_x.py (it publishes the true fair path and the current row). oracle:
    "gap"  the book's gap term uses the TRUE fair (edge = gate x beta.M + gap_w x log(true fair / screen)); everything
           else (signal scoring, gate, quotes) as the bot.
    "all"  every use of the fair is the true fair (the fit's output is replaced; legs too).
"""
import importlib.util
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("impact_bot_for_oracle", str(_HERE / "impact_bot.py"))
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)


def _truth():
    st = sys.modules.get("impact_oracle_state")
    if st is None or st.S is None:
        return None
    return st.S.fair[st.row]


class Dealer(_mod.Dealer):
    def __init__(self, oracle="gap", **kw):
        super().__init__(**kw)
        self.oracle = oracle
        self._in_book = False

    def _book(self, market, portfolio):
        self._in_book = True
        try:
            return super()._book(market, portfolio)
        finally:
            self._in_book = False

    def _tick(self, market, defer=False):
        fair = super()._tick(market, defer)
        if self.oracle == "gap" and self._in_book:
            ft = _truth()
            if ft is not None:
                return np.asarray(ft, dtype=float)
        return fair

    def _fair(self, market):
        fair = super()._fair(market)
        if self.oracle == "all":
            ft = _truth()
            if ft is not None:
                ft = np.asarray(ft, dtype=float)
                self.L = ft[self.leg_idx].copy()
                return self.W @ self.L
        return fair


_mod_globals = _mod.__dict__
for _name in ("round_quote", "RULES", "VOL_BPS", "ROSTER"):
    globals()[_name] = _mod_globals[_name]
