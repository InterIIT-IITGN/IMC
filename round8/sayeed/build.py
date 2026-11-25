"""Write round8/sayeed/sayeed_r8.py = the team's v3 submission + a paced mid-interval fade.

    python round8/sayeed/build.py

The code is round8/final_submission/3089_round8.py byte for byte, except: the PATCHES below (the fade's pacing: at most
one batch per 0.5 s tick, only in the ticks `gap_ticks`), the constructor defaults in CHANGE and one paragraph added to
the header.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "round8" / "final_submission" / "3089_round8.py"
OUT = ROOT / "round8" / "sayeed" / "sayeed_r8.py"
CHANGE = {"gap_k": "0.25"}

NOTE = '''    7. FADE      between books, a screen that dealers have pushed past where the signal says the product is going is
                 traded back: a quarter of liquidity x (expected gain from the screen - fee - 1 bp), at least 2 lots,
                 limit-priced, inside the same worst-case limits as the book. It relies on (1): with the rivals' impact
                 removed from the fair, a push is told apart from a real move. Paced: at most one batch per 0.5 s
                 tick and only in the ticks `gap_ticks`, so nothing of ours is in flight when the next interval opens.
'''

PATCHES = [
    # constructor: two new switches
    ("mix_mode=\"center\", trace=False):",
     "mix_mode=\"center\", trace=False,\n                 gap_ticks=(1, 3), gap_n=99):"),
    ("        self.gap_min = gap_min ",
     "        self.gap_ticks = gap_ticks             # fade only in these 0.5 s ticks of the interval (lo, hi), once per tick\n"
     "        self.gap_n = gap_n                     # ... and at most this many batches per interval\n"
     "        self._gap_t = -1; self._gap_cnt = 0; self._gap_c0 = 0\n"
     "        self.gap_min = gap_min "),
    # a new interval's book resets the fade's pacing
    ("        self.book_k = k\n        infl_up = self.infl_up",
     "        self.book_k = k\n        self._gap_t = -1; self._gap_cnt = 0; self._gap_c0 = self.rv_n[1]\n        infl_up = self.infl_up"),
    ("            if self.gap_k > 0 and self.book_k == self.k:\n                return self._gap(market, portfolio)\n",
     "            if self.gap_k > 0 and self.book_k == self.k:\n"
     "                if self.gap_ticks is not None:\n"
     "                    # which 0.5 s tick of the interval: live from the clock, in the simulator from the clock moves\n"
     "                    # the tracker has counted since the interval's market\n"
     "                    ca = market.get(\"closes_at\")\n"
     "                    if ca is not None:\n"
     "                        isec = float(market.get(\"interval_seconds\") or 5.0)\n"
     "                        t = int(math.floor((time.time() - (float(ca) - isec)) / (isec / 10.0)))\n"
     "                    else:\n"
     "                        t = self.rv_n[1] - self._gap_c0\n"
     "                    if (t < self.gap_ticks[0] or t > self.gap_ticks[1] or t == self._gap_t\n"
     "                            or self._gap_cnt >= self.gap_n):\n"
     "                        return []\n"
     "                    self._gap_t = t\n"
     "                    out = self._gap(market, portfolio)\n"
     "                    if out:\n"
     "                        self._gap_cnt += 1\n"
     "                    return out\n"
     "                return self._gap(market, portfolio)\n"),
]


def main():
    src = SRC.read_text(encoding="utf-8")
    anchor = "Constants (settlement rules"
    assert src.count(anchor) == 1
    src = src.replace(anchor, NOTE + anchor)
    for old, new in PATCHES:
        assert src.count(old) == 1, old
        src = src.replace(old, new)
    j = src.index("    def __init__(self, horizon=")
    k = src.index("):\n", j)
    sig = src[j:k]
    for name, val in CHANGE.items():
        sig, n = re.subn(rf"\b{name}=[^,\)]+", f"{name}={val}", sig)
        assert n == 1, (name, n)
    OUT.write_text(src[:j] + sig + src[k:], encoding="utf-8", newline="\n")
    print("wrote", OUT.relative_to(ROOT), "defaults", CHANGE)


if __name__ == "__main__":
    main()
