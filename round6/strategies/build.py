"""Assemble single-file bots: header docstring + imports + embedded R6 constants + a strategy body, with the body's
constructor defaults replaced by each strategy's settings (submissions must carry their numbers as defaults).

    python round6/strategies/build.py
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONST = (HERE / "_constants_r6.txt").read_text(encoding="utf-8")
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
    "kalp_r6_alpha_hf.py": ("_body_core.py", "R6 'alpha' + hybrid fair + fade.",
                            {**FB, "order_bonus": 3.0, "bonus_budget": 30.0, **HF}),
    "kalp_r6_volume_hf.py": ("_body_core.py", "R6 'volume' + hybrid fair + fade.",
                             {**FB, "order_bonus": 15.0, "vol_bonus_bps": 10.0, "bonus_budget": 100.0, **HF}),
    # ---- idea bots modelled on what the best R4 teams did (round6/IDEAS.md), all on the hybrid-fair + fade body
    "idea_flowbook.py": ("_body_core.py",
                         "R6 idea 'flow + big book' (R4 points winner): pays for customer flow and earns it back with a "
                         "larger exchange alpha book.",
                         {**FB, **HF, "order_bonus": 6.0, "vol_bonus_bps": 6.0, "bonus_budget": 50.0, "book_gamma": 0.75}),
    "idea_book.py": ("_body_core.py",
                     "R6 idea 'book first' (R4 PnL leaders): no customer bonuses (margin learner only), larger exchange "
                     "alpha book.",
                     {**FB, **HF, "order_bonus": 0.0, "vol_bonus_bps": 0.0, "book_gamma": 0.75}),
    "idea_notional.py": ("_body_core.py",
                         "R6 idea 'cheap notional' (R4 notional leader): bonus only per unit of notional, none per order, "
                         "so big expensive orders are bought and small ones are not.",
                         {**FB, **HF, "order_bonus": 0.0, "vol_bonus_bps": 8.0, "bonus_budget": 50.0}),
    # ---- combinations after the official-engine arenas (round6/results/demo_arena): the larger book wins PnL in a
    # crowd; bonuses lose there, so they are light and switched off by a tight flow budget
    "cand_book_light.py": ("_body_core.py",
                           "R6 candidate: larger exchange alpha book (gamma 0.75) + light customer bonuses (3 per order, "
                           "3 bps of notional) that switch off if realised flow PnL falls below -30 per interval.",
                           {**FB, **HF, "book_gamma": 0.75, "order_bonus": 3.0, "vol_bonus_bps": 3.0, "bonus_budget": 30.0}),
    "cand_book_light2.py": ("_body_core.py",
                            "R6 candidate: book_light with somewhat larger bonuses (4 per order, 5 bps) under the same tight "
                            "flow budget (-30 per interval).",
                            {**FB, **HF, "book_gamma": 0.75, "order_bonus": 4.0, "vol_bonus_bps": 5.0, "bonus_budget": 30.0}),
    "cand_light_up.py": ("_body_core.py",
                         "R6 candidate: book_light whose bonuses grow (up to 2.5x) while realised customer-flow PnL "
                         "per interval is positive, and switch off when it is negative.",
                         {**FB, **HF, "book_gamma": 0.75, "order_bonus": 3.0, "vol_bonus_bps": 3.0, "bonus_budget": 30.0,
                          "bonus_up": 2.5, "bonus_up_scale": 30.0}),
    "cand_book_big.py": ("_body_core.py",
                         "R6 candidate: largest exchange alpha book (gamma 0.5), no customer bonuses.",
                         {**FB, **HF, "book_gamma": 0.5, "order_bonus": 0.0, "vol_bonus_bps": 0.0}),
    "cand_book_mid.py": ("_body_core.py",
                         "R6 candidate: larger book (gamma 0.75) + moderate bonuses (6 per order, 6 bps) under a tight "
                         "flow budget (-30 per interval).",
                         {**FB, **HF, "book_gamma": 0.75, "order_bonus": 6.0, "vol_bonus_bps": 6.0, "bonus_budget": 30.0}),
    "idea_selective.py": ("_body_core.py",
                          "R6 idea 'selective' (winner's curse in the official demo): no bonuses and a quote only when its "
                          "expected value beats 3 bps of notional, never through fair by more than 10 bps.",
                          {**FB, **HF, "order_bonus": 0.0, "vol_bonus_bps": 0.0, "min_value_bps": 3.0,
                           "through_max_bps": 10.0}),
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
            "import math\n\nimport numpy as np\n\n" + CONST + "\n" + ROSTER + body)
    (HERE / out).write_text(text, encoding="utf-8")
    print("built", out, len(text), "bytes")

# ---- the submission: one file with a neutral header (no names, no internal paths); settings = the chosen candidate
SUBMISSION_DOC = (
    "Round 6 dealer. Every RFQ is a (noisy) signal of its product's fair move over the next intervals, projected onto "
    "the independent products through the settlement formulas. Customer quotes are priced off fair x (1 + expected "
    "move) with a margin learned from rivals' winning prices; an exchange alpha book (limit-priced, sized by liquidity "
    "and the expected move) holds positions toward the signal, scaled by its own realised markouts; fair = formula-"
    "implied legs (robust to other dealers' impact); other dealers' impact overshoot is faded. Every fill stays inside "
    "max_risk for products and groups; limits taper to the session limits at the end. Imports: math, time, numpy, "
    "rfq.sdk. No files, no network.")
SUBMISSION = {**FB, **HF, "book_gamma": 0.75, "order_bonus": 3.0, "vol_bonus_bps": 3.0, "bonus_budget": 30.0}   # = cand_book_light
_body = set_defaults((HERE / "_body_core.py").read_text(encoding="utf-8"), SUBMISSION)
_out = HERE.parent / "final_submission" / "3089_round6.py"
_out.parent.mkdir(exist_ok=True)
_out.write_text(f'"""{SUBMISSION_DOC}"""\nimport math\n\nimport numpy as np\n\n' + CONST + "\n" + ROSTER + _body,
                encoding="utf-8")
print("built submission", _out.relative_to(HERE.parent.parent), len(_out.read_text(encoding="utf-8")), "bytes")
