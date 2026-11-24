"""Write the R8 submission v3 = v2 (fast build, same decisions as Harsh's lineage) + the rival-impact tracker.

    python round8/freeze_r8_v3.py            # -> round8/final_submission/3089_round8.py (v2 stays in candidates/)

The code from `import math` on is round8/raj/raj_r8_v3_dev.py (the v2 fast build + the impact agent's tracker with the
review's ack fix + the signal agent's switches, each reproduced exactly) byte for byte, except the defaults in FINAL.
    python round8/freeze_r8_v3.py --bridge   # also bridge=True
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "round8" / "raj" / "raj_r8_v3_dev.py"   # v2 fast build + tracker (review-fixed) + signal switches
OUT = ROOT / "round8" / "final_submission" / "3089_round8.py"
FINAL = {"rival_track": "True", "gap_split": "True", "rival_margin": "0.15"}   # 0.15 s: review fix (clock lag)

DOC = '''"""Round 8 dealer, team 3089 (v3).

A customer's side is a noisy forecast of its product's fair move over the next 6 intervals (customer accuracy
estimated live, starting from the training half of the R8 history). Every RFQ, won or not, is evidence about the 50
independent legs all 300 products settle on.

    1. FAIR      robust fit of the 50 leg prices to all 300 screens, with the impact that is not the fair removed first:
                 OUR impact (from our acks) and the RIVALS' impact, tracked: between two clock moves fair prices stay
                 put, so a price update that comes without a clock move (enough independent prices exactly unchanged,
                 or, live, still inside the first 0.5 s tick slot of the interval, every dealer's book trades land
                 there) is exchange impact; what our own acks do not explain is the rivals'. Both decay with each
                 product's impact half-life. Screens that still disagree with the rest are down-weighted.
    2. SIGNAL    each RFQ adds (2x - 1) x side x typical move to its product, shared among its legs. The part of an
                 RFQ's move still to come is conditioned on its product's fair move since the RFQ (customers call the
                 sign of the whole 6-interval move: large where nothing has moved yet, ~0 where the move happened).
    3. GATE      the signal is scaled by the share of the predicted move still earned from the price we saw (posterior
                 mean, prior 1). Floor 0.5, itself scaled by how well the signal predicts the legs from before the RFQs
                 arrived (0 if customers carry no information).
    4. BOOK      at the start of each interval every product is traded by liquidity x (expected gain from the SCREEN
                 minus an inventory skew of up to 20 bps at the limit, minus the fee) / 2 lots, limit-priced at 80 % of
                 the net gain. The gain counts the impact we know (ours and the tracked rivals') at weight 1 and the
                 remaining gap to the fit at weight 1.5.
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
    import sys
    if "--bridge" in sys.argv:
        FINAL["bridge"] = "True"
    src = SRC.read_text(encoding="utf-8")
    code = src[src.index("\nimport math\n") + 1:]
    j = code.index("    def __init__(self, horizon=")
    k = code.index("):\n", j)
    sig = code[j:k]
    for name, val in FINAL.items():
        new, n = re.subn(rf"\b{name}=[^,\)]+", f"{name}={val}", sig)
        assert n == 1, (name, n)
        sig = new
    code = code[:j] + sig + code[k:]
    OUT.write_text(DOC + code, encoding="utf-8", newline="\n")
    print("wrote", OUT.relative_to(ROOT), len(DOC + code), "bytes; defaults", FINAL)


if __name__ == "__main__":
    main()
