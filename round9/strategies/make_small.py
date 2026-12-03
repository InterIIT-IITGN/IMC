"""Build round9/strategies/raj_r9_small.py: raj_r9_v3 (the R9 baseline) + cheap points from SMALL customer orders.

    python3 round9/strategies/make_small.py          # raj_r9_small.py (all options off by default except size_learn, cost_cap 2)
    python3 round9/strategies/make_small.py --c4s    # raj_r9_small_c4s.py: the sz_c4s candidate as defaults

Why (team analysis of R8, checked on the R9 kit and our sessions, round9/SMALL_ORDERS.md):
  - Orders points count filled RFQs, whatever their size. The smallest 25 % of R9 RFQs (notional <= ~680) hold 1.4 % of
    all customer notional: paying 100 bps through fair on a 300 order costs 3, and the fill counts as much as a large one.
  - raj_v3 never quotes more than 40 bps through its fair (GRID starts at -40). Its points bonus is so large (lam saturates)
    that this floor is the real price control on every order, so raising the order bonus changes nothing. Live R7, the
    winners of size-2 RFQs paid a median 50-57 bps through fair, the deepest 10 % 125-139 bps: we could not compete there.
  - The rival learner (P(win) per edge) is one curve per customer, pooled over sizes; the clearing edge depends strongly
    on size (live R7: median -57 / -44 / -33 bps for sizes 2 / 4 / 10, dumb customers).
Changes (everything else is raj_r9_v3 byte for byte):
  1. size_learn: one rival curve per (customer, notional bucket), buckets at size_cuts (the R9 kit's quartiles).
  2. cost_cap: per RFQ, the deepest edge allowed is max(base_floor_bps, cost_cap / notional) through fair, i.e. at most
     cost_cap currency paid away on one order (the GRID now reaches -250 bps). cost_cap = 0 keeps the -40 bps floor.
  3. cap_adapt: the cap follows our standing in fills against the best plausibly eligible rival (live results name the
     winner of every RFQ, as _adapt already reads): it rises while we do not lead by lead_margin, falls with a comfortable
     lead, within [cap_lo, cap_hi]. Orders beyond first place earn no points.
  4. cap_sep: the cap's extra depth (beyond base_floor_bps) is charged to its own budget, not to the flow-loss budget that
     sets lam. Field E showed why: small-order spending used up the shared budget, lam fell, and large orders lost their
     bonus (capped variants filled fewer orders above 1,682 than the learner alone). The cap is switched off while its
     spending exceeds small_frac x our PnL + small_per_k per interval.
  5. cap_last / cap_qty: limits are in units, and a small-notional order is not a small one in units (size 10 on a cheap
     product uses as much limit room as size 10 on an expensive one). Fields E-G: every capped variant filled 400-1,400
     fewer orders above 1,682 a session than raj_v3, more the deeper the cap, while its small fills took 8-13k units of
     room (raj_v3's whole customer flow: ~18k). cap_last accepts the cap-funded quotes (edge deeper than base_floor) only
     after all others in the best-first limit pass; cap_qty > 0 gives the cap only to orders of at most cap_qty units.
  6. sep_all (with cap_sep): a cap-funded fill's whole cost (edge + alpha) goes to the small budget, not only the depth
     beyond base_floor_bps. Solo field I (round9/SMALL_ORDERS.md): c4s alone kept pace on orders above 1,682 for 100
     intervals, then filled about half as many as raj_v3, at the same edges: the 40 bps base of its ~6,400 small fills a
     session still drained the shared budget that sets lam. With sep_all the shared budget pays only for what raj_v3
     also buys; small_frac / small_per_k then cover the whole small-order spend (raise them).
With size_learn=False, cost_cap=0 and cap_adapt=False the decisions are the baseline's (the deeper GRID only splits the
learner's lowest bin, and with no censoring below -40 the product-limit P(win) at -40 and above is unchanged).
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "raj_r9_v3.py"
OUT = HERE / "raj_r9_small.py"

PATCHES = [
    # 1. header
    ("# R9 port of round8/strategies/raj_r8_v3.py by round9/port_r9.py: R9 rules, train-half (intervals 1-150) vol and roster, horizon 5.\n",
     "# R9 port of round8/strategies/raj_r8_v3.py by round9/port_r9.py: R9 rules, train-half (intervals 1-150) vol and roster, horizon 5.\n"
     "# raj_r9_small: + per-size rival learner and a per-order cost cap for small orders (round9/strategies/make_small.py,\n"
     "# round9/SMALL_ORDERS.md). Built file: edit the generator.\n"),
    # 2. a deeper edge grid (the per-RFQ floor in _quote keeps base_floor_bps for every order the cap does not reach)
    ("GRID = np.arange(-40.0, 26.0)          # candidate edges in bps of fair; negative = through fair (we pay the customer)\n",
     "GRID = np.arange(-250.0, 26.0)         # candidate edges in bps of fair; negative = through fair (we pay the customer)\n"),
    # 3. constructor parameters
    ("                 bridge=True, cust_lag=0, mix_clip=False, mix_min_prec=0.0, mix_mode=\"center\", trace=False):\n",
     "                 bridge=True, cust_lag=0, mix_clip=False, mix_min_prec=0.0, mix_mode=\"center\", trace=False,\n"
     "                 size_learn=True, size_cuts=(700.0, 1700.0, 4800.0), cost_cap=2.0, base_floor_bps=40.0,\n"
     "                 cap_adapt=False, cap_lo=0.5, cap_hi=6.0, cap_step=0.03,\n"
     "                 cap_sep=False, small_frac=0.08, small_per_k=10.0, cap_last=False, cap_qty=0.0, sep_all=False):\n"),
    # 4. store them (after book_gamma, a line that exists once)
    ("        self.book_gamma = book_gamma           # 1 = size as if we were alone; larger = leave room for rivals / error\n",
     "        self.book_gamma = book_gamma           # 1 = size as if we were alone; larger = leave room for rivals / error\n"
     "        # small orders (make_small.py): rival curves per (customer, notional bucket); at most cost_cap currency paid\n"
     "        # through fair on one order, never less deep than base_floor_bps (the baseline's -40 bps)\n"
     "        self.size_learn = bool(size_learn); self.size_cuts = np.array(sorted(size_cuts), dtype=float)\n"
     "        self.cost_cap = float(cost_cap); self.base_floor = float(base_floor_bps)\n"
     "        self.cap_adapt = bool(cap_adapt); self.cap_lo = float(cap_lo); self.cap_hi = float(cap_hi)\n"
     "        self.cap_step = float(cap_step)\n"
     "        self.cap_sep = bool(cap_sep); self.small_frac = float(small_frac); self.small_per_k = float(small_per_k)\n"
     "        self.small_pnl = 0.0; self._cap_on = True      # the cap's own spending; whether it is still allowed\n"
     "        self.cap_last = bool(cap_last); self.cap_qty = float(cap_qty)   # limit room: cap-funded quotes go last\n"
     "        self.sep_all = bool(sep_all)           # cap_sep: a cap-funded fill's WHOLE cost goes to the small budget\n"),
    # 5. the learner's key: customer + notional bucket (fixed for the interval at the first parse of its RFQs)
    ("            qty = np.fromiter(map(float, qs), dtype=float, count=m)\n"
     "            d = -sd * qty                                                          # what the fill does to OUR position\n",
     "            qty = np.fromiter(map(float, qs), dtype=float, count=m)\n"
     "            if self.size_learn:                                                    # rival curve per customer and size\n"
     "                bk = np.searchsorted(self.size_cuts, qty * fair[pi]).tolist()\n"
     "                cs = tuple(map(\"{}|{}\".format, cs, bk))\n"
     "            d = -sd * qty                                                          # what the fill does to OUR position\n"),
    # 6. the per-RFQ floor
    ("        score *= self.p_accept\n"
     "        best = score.argmax(1)\n",
     "        score *= self.p_accept\n"
     "        # deepest edge allowed per RFQ: base_floor bps, or cost_cap currency on the whole order if that is deeper\n"
     "        scap = self.cost_cap if self._cap_on else 0.0\n"
     "        capb = scap / notional * 1e4\n"
     "        if self.cap_qty > 0:                                       # the cap only for orders of at most cap_qty units\n"
     "            capb = np.where(qty <= self.cap_qty, capb, 0.0)\n"
     "        flo = np.minimum(-GRID[0], np.maximum(self.base_floor, capb))\n"
     "        score[GRID[None, :] < -flo[:, None]] = -1e18\n"
     "        best = score.argmax(1)\n"),
    # 7. adaptive cap: no plausibly eligible rival -> fall
    ("        if lf_ <= 0 and ln_ <= 0:\n"
     "            self.lf = max(self.lf_lo, self.lf - self.lf_step)\n"
     "            return\n"
     "        rf = self.my_fills / max(lf_, 1.0)\n",
     "        if lf_ <= 0 and ln_ <= 0:\n"
     "            self.lf = max(self.lf_lo, self.lf - self.lf_step)\n"
     "            if self.cap_adapt:\n"
     "                self.cost_cap = max(self.cap_lo, self.cost_cap * (1.0 - self.cap_step))\n"
     "            return\n"
     "        rf = self.my_fills / max(lf_, 1.0)\n"
     "        if self.cap_adapt:                       # orders: lead the best eligible rival in fills by lead_margin\n"
     "            if rf < 1.0 + self.lead_margin:\n"
     "                self.cost_cap = min(self.cap_hi, max(self.cost_cap, self.cap_lo) * (1.0 + self.cap_step))\n"
     "            elif rf > 1.0 + 2.0 * self.lead_margin:\n"
     "                self.cost_cap = max(self.cap_lo, self.cost_cap * (1.0 - self.cap_step))\n"),
    # 8. cap_sep: what a fill cost beyond base_floor goes to small_pnl, the rest to flow_pnl as before (same sum)
    ("                    self.flow_pnl += (mine + alpha) * notional / 1e4      # what this fill should earn (or cost) us\n",
     "                    if self.cap_sep and mine < -self.base_floor and self.sep_all:   # all of it: own budget\n"
     "                        self.small_pnl += (mine + alpha) * notional / 1e4\n"
     "                    elif self.cap_sep and mine < -self.base_floor:   # the cap's extra depth has its own budget\n"
     "                        self.small_pnl += (mine + self.base_floor) * notional / 1e4\n"
     "                        self.flow_pnl += (alpha - self.base_floor) * notional / 1e4\n"
     "                    else:\n"
     "                        self.flow_pnl += (mine + alpha) * notional / 1e4      # what this fill should earn (or cost) us\n"),
    # 9. cap_sep: the cap stays on while its spending is within its budget (checked once per interval, with lam)
    ("            else:\n"
     "                self.lam *= 0.7\n",
     "            else:\n"
     "                self.lam *= 0.7\n"
     "            if self.cap_sep:\n"
     "                self._cap_on = -self.small_pnl < self.small_frac * max(0.0, float(pnl)) + self.small_per_k * k\n"),
    # 10. cap_last: in the best-first limit pass, the cap-funded quotes (deeper than base_floor) take the room left over
    ("        cand = order[:npos]\n",
     "        cand = order[:npos]\n"
     "        if self.cap_last and npos:                                  # cap-funded quotes take the limit room left over\n"
     "            cand = cand[np.argsort(edge[cand] < -self.base_floor, kind=\"stable\")]\n"),
]


# --c4s: the candidate tested as sz_c4s in fields F-H (cap 4 + own budget, per-size learner) with those settings as the
# DEFAULTS, since the live runner calls Dealer() with no parameters. Only the constructor's default values differ.
C4S = [
    ("                 size_learn=True, size_cuts=(700.0, 1700.0, 4800.0), cost_cap=2.0, base_floor_bps=40.0,\n",
     "                 size_learn=True, size_cuts=(700.0, 1700.0, 4800.0), cost_cap=4.0, base_floor_bps=40.0,\n"),
    ("                 cap_sep=False, small_frac=0.08, small_per_k=10.0, cap_last=False, cap_qty=0.0, sep_all=False):\n",
     "                 cap_sep=True, small_frac=0.08, small_per_k=10.0, cap_last=False, cap_qty=0.0, sep_all=False):\n"),
    ("# raj_r9_small: + per-size rival learner and a per-order cost cap for small orders (round9/strategies/make_small.py,\n",
     "# raj_r9_small_c4s: defaults = sz_c4s (cost_cap 4, cap_sep). + per-size rival learner and a per-order cost cap for\n"
     "# small orders (round9/strategies/make_small.py --c4s,\n"),
]
OUT_C4S = HERE / "raj_r9_small_c4s.py"


def main():
    import sys
    args = sys.argv[1:]
    c4s = "--c4s" in args
    args = [a for a in args if a != "--c4s"]
    out = Path(args[0]) if args else (OUT_C4S if c4s else OUT)
    src = SRC.read_text(encoding="utf-8")
    for old, new in PATCHES + (C4S if c4s else []):
        n = src.count(old)
        assert n == 1, (n, old[:80])
        src = src.replace(old, new)
    out.write_text(src, encoding="utf-8", newline="\n")
    print("wrote", out, len(src), "bytes")


if __name__ == "__main__":
    main()
