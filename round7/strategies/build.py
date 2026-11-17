"""Assemble single-file Round 7 bots: header docstring + imports + embedded R7 constants + the strategy body, with the
body's constructor defaults replaced by each strategy's settings (submissions must carry their numbers as defaults).

    python round7/strategies/make_constants.py      # once, after a kit update
    python round7/strategies/build.py

The body `_body_core.py` started as the Round 6 final body (round6/strategies/_body_core.py) with the R7 names
(RULES_R7, ROSTER_R7, SPECS_R7, GROUPS_R7, VOL_BPS_R7) and the R7 customer horizon (4 intervals). Since 2026-11-17 it also
carries the speed and memory work of round7 E48 (same outputs, verified by round7/perf/replay.py), which the R6 body does
not have: `--sync` (re-derive from R6) would drop it, so it now needs `--sync --force`.
"""
import ast
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CONST = (HERE / "_constants_r7.txt").read_text(encoding="utf-8")


def sync_body():
    """Derive _body_core.py from round6/strategies/_body_core.py: names and the horizon."""
    src = (ROOT / "round6" / "strategies" / "_body_core.py").read_text(encoding="utf-8")
    n6 = src.count("_R6")
    body = src.replace("_R6", "_R7")
    body, n = re.subn(r"(\n\s+horizon=)5(,)", r"\g<1>4\2", body, count=1)
    assert n == 1, "horizon default not found in the constructor"
    body = body.replace("r6/note.md", "r7/note.md").replace("Round 6", "Round 7").replace("R6 ", "R7 ")
    (HERE / "_body_core.py").write_text(body, encoding="utf-8")
    print(f"synced _body_core.py from round6 ({n6} name substitutions, horizon 5 -> 4)")


def _specs_const():
    """The round's PRODUCT_SPECS, columnar, so Dealer() can do the one-off setup inside the 10 s load budget."""
    src = (ROOT / "r7" / "r7_exchange.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    specs = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "PRODUCT_SPECS" for t in node.targets):
            specs = ast.literal_eval(node.value)
    ids = sorted(specs)
    fields = ["tick_size", "lot_size", "max_long", "max_short", "interval_max_long", "interval_max_short",
              "fee_per_unit", "fee_rate", "liquidity", "impact_half_life", "max_risk"]
    cols = {"ids": ids}
    for f in fields:
        cols[f] = [specs[q].get(f) for q in ids]
    return "SPECS_R7 = " + repr(cols) + "\n"


# R7 customer accuracies: agreement of the side with the 4-interval fair move in r7_rfqs.csv (round7/EDA.md)
ROSTER = ('ROSTER_R7 = {"VE4H": 0.561, "XC0Y": 0.541, "YW1W": 0.536, "UA9J": 0.519, "FO6W": 0.504, "OY0D": 0.501,\n'
          '             "TC6O": 0.494, "UK4Z": 0.494, "LG9T": 0.492, "GN9K": 0.457, "VS9Y": 0.446, "GW3U": 0.435}\n')

# the R6 final's settings (round6/strategies/build.py: FB + HF + BAL + the final's controller numbers)
FB = {"book_formula": True, "book_vs_screen": False, "cap_frac": 0.97, "book_frac": 1.0, "hedge_frac": 0.99,
      "book_gamma": 1.5}
HF = {"fair_mode": "hybrid", "fade": True, "fade_k": 0.5}
BAL = {**FB, "order_bonus": 6.0, "vol_bonus_bps": 6.0, "bonus_budget": 50.0}
FINAL6 = {**BAL, **HF, "share_target": 0.15, "loss_frac": 0.08, "bonus_budget": 5.0, "budget_band": 100.0,
          "profile_prior": 30.0, "bk_from": 40, "bk_w": 1.0, "bk_floor": 0.4}
# R7 final (2026-11-17, E46-E47): buy about twice the customer flow. In a live-calibrated field it costs ~16 % of PnL for
# x2 fills / x2.3 notional (+399 points on the R6 table); still positive and ahead on points when rivals buy flow too.
FINAL7 = {**FINAL6, "loss_frac": 0.35, "boost_max": 20.0}

BOTS = {
    "kalp_r7_core.py": ("R7 core dealer with the body's own defaults (for experiments and as arena rivals).", {}),
    "kalp_r7_port.py": ("R7 port of the R6 final (team 3089) with the R6 final's settings unchanged: alpha-priced customer "
                        "quotes with order/volume bonuses, hybrid fair, fade of rivals' impact, row-0 alpha book from "
                        "on_market(), flow-share controller, signal gate, book controller. R7 rules, roster, horizon 4.",
                        FINAL6),
    # E1-E8 (round7/experiments_log.md): the R6 final's settings are at the optimum on R7 too (book gamma / caps / fade /
    # bonuses re-checked); only the constants, the roster and the horizon change.
    "kalp_r7_final.py": ("R7 FINAL (team 3089): alpha-priced customer quotes (expected 4-interval move from every RFQ, "
                         "accuracies learned online from the R7 roster prior) with order/volume bonuses, hybrid fair, fade "
                         "of rivals' impact, row-0 alpha book on all 300 products from on_market(), ack reconciliation, "
                         "worst-case limit sizing, flow-share controller inside a flow-loss budget, signal gate, book "
                         "controller (flow budget loss_frac 0.35, boost cap 20). R7 rules (K001-K300), roster, horizon 4.",
                         FINAL7),
}


# numpy's BLAS on one thread, before numpy is imported: the bot's matrices are tiny (300 x 50, 50 x 50) and threaded
# OpenBLAS made every callback 10-14x slower (hedge 8.5 ms vs 0.6 ms; round7 E48). The runner's worker imports numpy
# first through the bot file, so the variables take effect. (The kit's pre-flight forbids ctypes, so a process that
# imported numpy before the bot cannot be fixed from inside it.)
HEADER = '''import math
import os
import time

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_v] = "1"           # numpy's BLAS on one thread (set before numpy is imported): round7 E48

import numpy as np
'''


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


def main():
    if "--sync" in sys.argv:
        if "--force" not in sys.argv:
            raise SystemExit("--sync would replace the R7 body (with the E48 speed work) by the R6 one; "
                             "add --force if that is what you want")
        sync_body()
    const = CONST + "\n" + _specs_const()
    for out, (doc, overrides) in BOTS.items():
        body = (HERE / "_body_core.py").read_text(encoding="utf-8")
        if overrides:
            body = set_defaults(body, overrides)
        text = (f'"""{doc}\n\nBuilt by round7/strategies/build.py from _body_core.py'
                + (f" with defaults {overrides}" if overrides else "") + '; edit the body or build.py, not this file."""\n'
                + HEADER + "\n" + const + "\n" + ROSTER + body)
        (HERE / out).write_text(text, encoding="utf-8")
        print("built", out, len(text), "bytes")


if __name__ == "__main__":
    main()
