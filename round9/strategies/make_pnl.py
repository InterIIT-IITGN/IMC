"""Build round9/strategies/kalp_pnl_r9.py: kalp_r9_v1 (pnl1's file) + two opt-in options for the PnL-only candidate.

    python3 round9/strategies/make_pnl.py

  fade_k      post-batch overshoot fade, the module of make_fade.py (round9/NEW_METHOD.md) applied to kalp_r9_v1;
              DEFAULT 0 here (off). raj_r9_fade's settings: fade_k 0.5, fade_min_bps 40, fade_margin_bps 6.
  roster_set  "half" (default): the embedded train-half roster, as kalp_r9_v1. "full": the whole-history roster of
              kalp_own_r9 (make_own.py: informed customers shrunk, customers within 0.02 of 0.5 exactly 0.5).
With the defaults the bot behaves exactly as kalp_r9_v1. pnl1 = kalp_r9_v1 with {"loss_frac": 0.1, "flow_adapt": false,
"book_gamma": 2.5}. Built file: edit this generator, not the output.
"""
import re
from pathlib import Path

from make_fade import PATCHES as FADE

HERE = Path(__file__).resolve().parent
SRC = HERE / "kalp_r9_v1.py"
OWN = HERE / "kalp_own_r9.py"
OUT = HERE / "kalp_pnl_r9.py"


def main():
    src = SRC.read_text(encoding="utf-8")
    m = re.search(r"^ROSTER = (\{.*\})$", OWN.read_text(encoding="utf-8"), re.M)
    assert m, "ROSTER not found in kalp_own_r9.py"
    patches = []
    for old, new in FADE:
        if "fade_k=0.5," in new:
            new = new.replace("fade_k=0.5,", "fade_k=0.0,").replace("fade_ttl=2.0):", 'fade_ttl=2.0, roster_set="half"):')
        if old.startswith("# R9 port"):
            new = new.replace("# raj_r9_fade: + post-batch overshoot fade (round9/strategies/make_fade.py, round9/NEW_METHOD.md). Built file: edit the generator.",
                              "# kalp_pnl_r9: kalp_r9_v1 + opt-in fade (default off) and roster_set (round9/strategies/make_pnl.py). Built file: edit the generator.")
        patches.append((old, new))
    patches += [
        ("GRID = np.arange(-40.0, 26.0)",
         f"ROSTER_FULL = {m.group(1)}   # whole-history roster (kalp_own_r9 / make_own.py)\n\nGRID = np.arange(-40.0, 26.0)"),
        ("for c, x in ROSTER.items()}",
         'for c, x in (ROSTER_FULL if roster_set == "full" else ROSTER).items()}'),
    ]
    for old, new in patches:
        n = src.count(old)
        assert n == 1, (n, old[:80])
        src = src.replace(old, new)
    assert src.count("roster_set") == 3 and "fade_k=0.0," in src       # header, signature, roster line
    OUT.write_text(src, encoding="utf-8", newline="\n")
    print("wrote", OUT, len(src), "bytes")


if __name__ == "__main__":
    main()
