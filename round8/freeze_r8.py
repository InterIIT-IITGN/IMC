"""Write the R8 submission from the development fast build: chosen defaults, a neutral docstring, code unchanged.

    python round8/freeze_r8.py            # -> round8/final_submission/3089_round8.py

The code from `import math` on is round8/raj/raj_r8.py byte for byte except the constructor defaults listed in
FINAL (each replaced exactly once in the `def __init__` signature; the script fails otherwise).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "round8" / "raj" / "raj_r8.py"   # Harsh's lineage: 111 lines from the R7 final that ran live
OUT = ROOT / "round8" / "final_submission" / "3089_round8.py"

# chosen settings (round8/raj/README.md); every other default is the fast build's (= the R7 final with claude_r7_v2's
# book settings ported to R8)
FINAL = {"skew_bps": "20.0", "end_intervals": "3", "book_stop": "1", "book_gamma": "2.0", "gate_floor": "0.5",
         "floor_info": "True", "rebook": "None"}
# = v2: gate_mode "ratio", gap_w 1.5, book_skew_bps 20, book_lim 0.8, cap_frac 0.99 are raj_r8.py defaults already;
# rebook None: no hedge-time re-booking (never ran live; +0.7k / +2.3k, noise). Same decisions as the fast build's v2.

DOC = '''"""Round 8 dealer, team 3089.

A customer's side is a noisy forecast of its product's fair move over the next 6 intervals (customer accuracy
estimated live, starting from the training half of the R8 history). Every RFQ, won or not, is evidence about the 50
independent legs all 300 products settle on.

    1. FAIR      robust fit of the 50 leg prices to all 300 screens (our own impact removed, screens that disagree with
                 the rest down-weighted: they carry some dealer's impact).
    2. SIGNAL    each RFQ adds (2x - 1) x side x typical move to its product, shared among its legs.
    3. GATE      the signal is scaled by the share of the predicted move still earned from the price we saw (posterior
                 mean, prior 1): behind faster dealers that already traded it, the share falls. Floor 0.5, itself scaled
                 by how well the signal predicts the legs from before the RFQs arrived (0 if customers carry no
                 information, so the floor never keeps an empty signal alive).
    4. BOOK      at the start of each interval every product is traded by liquidity x (expected gain from the SCREEN,
                 gap to fair weighted 1.5, minus an inventory skew of up to 20 bps at the limit, minus the fee) / gamma
                 lots (gamma 2: half the size a lone trader would take; impact lasts long in R8), limit-priced at
                 80 % of the net gain.
    5. QUOTES    a fill is worth edge + the move we expect in our favour + inventory relief + a points bonus, scaled by a
                 controller that keeps the cost of flow within a share of the profit made so far, following the
                 rivals' flow (every customer result names its winner).
    6. SAFETY    every quote of an interval may fill at once and book orders may be in flight: both are counted against
                 99 % of the interval / session limits of products and groups. hedge() trades back anything beyond an
                 interval limit; the last 3 intervals move positions inside the session limits.
Constants (settlement rules, leg volatilities, customer roster) are embedded; the estimates come from the training half
of the R8 history only. Bots may not read files.
"""
'''


def main():
    src = SRC.read_text(encoding="utf-8")
    i = src.index("\nimport math\n")
    code = src[i + 1:]
    j = code.index("    def __init__(self, horizon=")
    k = code.index("):\n", j)
    sig = code[j:k]
    for name, val in FINAL.items():
        new, n = re.subn(rf"\b{name}=[^,\)]+", f"{name}={val}", sig)
        assert n == 1, (name, n)
        sig = new
    code = code[:j] + sig + code[k:]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(DOC + code, encoding="utf-8", newline="\n")
    print("wrote", OUT.relative_to(ROOT), len(DOC + code), "bytes; defaults", FINAL)


if __name__ == "__main__":
    main()
