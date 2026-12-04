"""Build the two R9 finals from the tested sources (text patches, every anchor asserted once).

    python3 round9/strategies/make_finals.py

kalp_final_r9.py  = kalp_obh_r9.py (own_base + options) with new defaults:
                    lam_max 2 (ob_cheap: +9.2k PnL t +2.7 vs own_base in bt9_ob, +7.4M notional),
                    toxic_bps 25 + ack_fix (own_tox: +1.5k bt9_ob, +7.7k t +2.3 bt9_all),
                    x_fade 0.9 and chase_max_bps 80 (below).
harsh_final_r9.py = harsh_comb_r9.py (harsh_r9_v1 + off-by-default options) with x_fade 0.9 and chase_max_bps 80.

Exchange changes (round9/R8_LIVE_FULL.md; round9/results/own_diag_bt9_ob.txt, 40 sessions, exact clean prices):
  x_fade 0.6 -> 0.9   fills into a push against us earn +44 to +119 bps net at 5 intervals (+40 to +100 at the fill), so the
                      bot's tracked impact in its favour is counted at 0.9 instead of 0.6.
  chase_max_bps 80    no exchange trade in the direction of a push already > 80 bps on the screen (the bot's own impact
                      estimate): fills past 90 bps lost 51 bps at 5 intervals (-12k a session per bot), 60-90 was mixed.
With x_fade 0.6 and chase_max_bps None the patched code makes the source's decisions.
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHASE_OLD = "        net = np.abs(edge) - self.fee - margin * 1e-4\n"
CHASE_NEW = (CHASE_OLD +
             "        if self.chase_max_bps is not None:     # do not follow a push already this large on the screen\n"
             "            net = np.where(np.sign(edge) * self.X * 1e4 > self.chase_max_bps, -1.0, net)\n")


def patch(s, reps):
    for old, new in reps:
        assert s.count(old) == 1, (s.count(old), old[:90])
        s = s.replace(old, new)
    return s


def main():
    k = (HERE / "kalp_obh_r9.py").read_text(encoding="utf-8")
    k = patch(k, [
        ("slice_until=4.7, x_fade=0.6, inv_bps=12.0, lim_frac=0.5, cap=0.985,",
         "slice_until=4.7, x_fade=0.9, inv_bps=12.0, lim_frac=0.5, cap=0.985,"),
        ("lam0=1.2, lam_max=4.0, lam_min=0.15,", "lam0=1.2, lam_max=2.0, lam_min=0.15,"),
        ("                 toxic_bps=None, ack_fix=False):", "                 toxic_bps=25.0, ack_fix=True, chase_max_bps=80.0):"),
        (CHASE_OLD, CHASE_NEW),
        # speed (identical values): build the price and position vectors with C-level map instead of a generator
        ("        return np.fromiter((px[p] for p in self.ids), dtype=float, count=self.n)\n",
         "        return np.fromiter(map(px.__getitem__, self.ids), dtype=float, count=self.n)\n"),
        ("        return np.fromiter((float(P.get(p, 0.0)) for p in self.ids), dtype=float, count=self.n)\n",
         "        return np.fromiter(map(P.get, self.ids, repeat(0.0)), dtype=float, count=self.n)\n"),
        ("import math\nimport os\n", "import math\nimport os\nfrom itertools import repeat\n"),
    ])
    k = "# kalp_final_r9: built by round9/strategies/make_finals.py from kalp_obh_r9.py (own_base + harsh_r9 options). Edit the generator.\n" + k
    (HERE / "kalp_final_r9.py").write_text(k, encoding="utf-8", newline="\n")
    h = (HERE / "harsh_comb_r9.py").read_text(encoding="utf-8")
    h = patch(h, [
        ("slice_until=4.7, x_fade=0.6, inv_bps=12.0, lim_frac=0.5, book_cap=0.95, cap=0.985,",
         "slice_until=4.7, x_fade=0.9, inv_bps=12.0, lim_frac=0.5, book_cap=0.95, cap=0.985,"),
        ("                 toxic_bps=None, ack_fix=False):", "                 toxic_bps=None, ack_fix=False, chase_max_bps=80.0):"),
        (CHASE_OLD, CHASE_NEW),
    ])
    h = "# harsh_final_r9: built by round9/strategies/make_finals.py from harsh_comb_r9.py (harsh_r9_v1). Edit the generator.\n" + h
    (HERE / "harsh_final_r9.py").write_text(h, encoding="utf-8", newline="\n")
    print("wrote kalp_final_r9.py, harsh_final_r9.py")


if __name__ == "__main__":
    main()
