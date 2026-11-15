"""Assemble single-file bots: header docstring + imports + embedded R6 constants + a strategy body, with the body's
constructor defaults replaced by each strategy's settings (submissions must carry their numbers as defaults).

    python round6/strategies/build.py
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONST = (HERE / "_constants_r6.txt").read_text(encoding="utf-8")


def _specs_const():
    """The round's PRODUCT_SPECS, columnar, so Dealer() can do the one-off setup inside the 10 s load budget
    instead of inside the first 1 s callback (live, ~23 bots share 6 vCPUs)."""
    import ast
    src = (HERE.parents[1] / "r6" / "r6_exchange.py").read_text(encoding="utf-8")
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
    return "SPECS_R6 = " + repr(cols) + "\n"


CONST = CONST + "\n" + _specs_const()
ROSTER = ('ROSTER_R6 = {"UU9Y": 0.560, "FR3J": 0.556, "CJ2K": 0.537, "AC8U": 0.510, "QH3B": 0.508, "VZ2N": 0.510,\n'
          '             "SV6O": 0.495, "WC8J": 0.498, "ZB2X": 0.497, "CE3M": 0.434, "TJ3G": 0.435, "TN8B": 0.452}\n')

# shared settings of the formula-book family (E6/E8 in experiments_log.md)
FB = {"book_formula": True, "book_vs_screen": False, "cap_frac": 0.97, "book_frac": 1.0, "hedge_frac": 0.99,
      "book_gamma": 1.5}
# hybrid fair + fade of other dealers' impact (E27 arenas: >= 0 in every crowd, +4k to +110k when rivals race)
HF = {"fair_mode": "hybrid", "fade": True, "fade_k": 0.5}
BAL = {**FB, "order_bonus": 6.0, "vol_bonus_bps": 6.0, "bonus_budget": 50.0}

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
    # ---- edge versions (round6/EDGES.md). Rule answers: "customers know events" yes -> *_ev, no/unknown -> plain hf
    "kalp_r6_balanced_hf.py": ("_body_core.py",
                               "R6 'balanced' + hybrid fair (formula-implied legs, robust to rivals' impact) + fade of other "
                               "dealers' impact overshoot. Customers' sides assumed NOT to include announced event jumps.",
                               {**BAL, **HF}),
    "kalp_r6_balanced_hf_ev.py": ("_body_core.py",
                                  "R6 'balanced_hf' for the rule 'smart customers know the event direction': the RFQ signal "
                                  "is scaled for the event variance and placed at the event's landing intervals.",
                                  {**BAL, **HF, "event_mode": "informed"}),
    "kalp_r6_final_v1.py": ("_body_core.py",
                            "R6 final of 2026-11-13 (superseded): balanced_hf + early book + flow-share controller, flow-loss "
                            "allowance 50 per interval, no signal gate.",
                            {**BAL, **HF, "share_target": 0.15, "loss_frac": 0.05, "gate_from": None}),
    "kalp_r6_final.py": ("_body_core.py",
                         "R6 FINAL (team 3089): balanced_hf (alpha-priced customer quotes with order/volume bonuses, hybrid "
                         "fair, fade of rivals' impact) + the row-0 alpha book sent from on_market() (first callback after a "
                         "match), exact ack reconciliation, worst-case limit sizing, a flow-share controller (bonuses grow "
                         "while our share of RFQs is below 15 %, inside a flow-loss budget of 8 % of the positive running "
                         "PnL), and a signal gate (the expected move is switched off when realised returns show no alpha).",
                         {**BAL, **HF, "share_target": 0.15, "loss_frac": 0.08, "bonus_budget": 5.0, "budget_band": 100.0,
                          "profile_prior": 30.0, "bk_from": 40, "bk_w": 1.0, "bk_floor": 0.4}),
    "kalp_r6_final_nogate.py": ("_body_core.py", "R6 final without the signal gate (experiment).",
                                {**BAL, **HF, "share_target": 0.15, "loss_frac": 0.08, "bonus_budget": 5.0, "budget_band": 100.0,
                                 "profile_prior": 30.0, "gate_from": None, "bk_from": None}),
    "kalp_r6_final_nobk.py": ("_body_core.py", "R6 final without the book controller (experiment).",
                              {**BAL, **HF, "share_target": 0.15, "loss_frac": 0.08, "bonus_budget": 5.0, "budget_band": 100.0,
                               "profile_prior": 30.0, "bk_from": None}),
    "kalp_r6_alpha_hf.py": ("_body_core.py", "R6 'alpha' + hybrid fair + fade.",
                            {**FB, "order_bonus": 3.0, "bonus_budget": 30.0, **HF}),
    "kalp_r6_volume_hf.py": ("_body_core.py", "R6 'volume' + hybrid fair + fade.",
                             {**FB, "order_bonus": 15.0, "vol_bonus_bps": 10.0, "bonus_budget": 100.0, **HF}),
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
    body = (HERE / body_file).read_text(encoding="utf-8")
    if overrides:
        body = set_defaults(body, overrides)
    text = (f'"""{doc}\n\nBuilt by round6/strategies/build.py from {body_file}'
            + (f" with defaults {overrides}" if overrides else "") + '; edit the body or build.py, not this file."""\n'
            "import math\nimport time\n\nimport numpy as np\n\n" + CONST + "\n" + ROSTER + body)
    (HERE / out).write_text(text, encoding="utf-8")
    print("built", out, len(text), "bytes")
