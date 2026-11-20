"""Build Raj's R7 bots (two directions) with Kalp's R7 build pieces (constants, roster, header, defaults stamping).

    python round7/raj/build_raj.py

Direction A (improve Kalp's final): Kalp's body `round7/strategies/_body_core.py` unchanged, FINAL7 + changed defaults.
Direction B (new bot): `round7/raj/_body_raj.py` = Kalp's body + customer-aware flow bonuses (bonus scaled by the
customer's LEARNED accuracy: none for customers learned smart, optionally more for dumb ones), on FINAL7 defaults.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "round7" / "strategies"))
import build as K  # noqa: E402  (Kalp's round7/strategies/build.py)

KBODY = ROOT / "round7" / "strategies" / "_body_core.py"
RBODY = HERE / "_body_raj.py"

BOTS = {
    # direction A: Kalp's final with different settings
    "raj_r7_kA_gamma12.py": (KBODY, "Kalp final, bigger exchange book (book_gamma 1.2).", {**K.FINAL7, "book_gamma": 1.2}),
    "raj_r7_kA_orders.py": (KBODY, "Kalp final, flow bonus moved to orders (order_bonus 12, vol_bonus_bps 3).",
                            {**K.FINAL7, "order_bonus": 12.0, "vol_bonus_bps": 3.0}),
    "raj_r7_kA_cap99.py": (KBODY, "Kalp final, risk caps closer to the limits (cap_frac 0.99).", {**K.FINAL7, "cap_frac": 0.99}),
    "raj_r7_kA_end.py": (KBODY, "Kalp final + end of session closer to the limits: end_frac 1.0, end_intervals 3 "
                         "(+0.6k/session in the live-calibrated arena, seeds 8800; Kalp's C2 synthetic +0.3k, t 4.2).",
                         {**K.FINAL7, "end_frac": 1.0, "end_intervals": 3}),
    # direction B: the new body
    "raj_r7_v1.py": (RBODY, "Raj R7 v1: Kalp's R7 engine + customer-aware flow bonuses (no bonus for customers learned "
                            "smart, x >= 0.53; 1.5x for customers learned dumb, x <= 0.47).",
                     {**K.FINAL7, "smart_cut": 0.53, "smart_mult": 0.0, "dumb_cut": 0.47, "dumb_mult": 1.5}),
    "raj_r7_v1_nosmart.py": (RBODY, "Raj R7 v1 variant: only removes the bonus for customers learned smart.",
                             {**K.FINAL7, "smart_cut": 0.53, "smart_mult": 0.0}),
}


def main():
    const = K.CONST + "\n" + K._specs_const()
    for out, (bodyfile, doc, overrides) in BOTS.items():
        body = K.set_defaults(bodyfile.read_text(encoding="utf-8"), overrides)
        text = (f'"""{doc}\n\nBuilt by round7/raj/build_raj.py from {bodyfile.relative_to(ROOT)} with defaults {overrides}."""\n'
                + K.HEADER + "\n" + const + "\n" + K.ROSTER + body)
        (HERE / out).write_text(text, encoding="utf-8")
        print("built", out, len(text))


if __name__ == "__main__":
    main()
