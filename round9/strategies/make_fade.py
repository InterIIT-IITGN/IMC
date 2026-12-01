"""Build round9/strategies/raj_r9_fade.py: raj_r9_v3 (the R9 baseline) + a post-batch OVERSHOOT FADE.

    python3 round9/strategies/make_fade.py

Method (round9/NEW_METHOD.md). At every interval open ~14 signal traders hit the exchange in one batch, in random order.
After the batch the screen of a heavily traded product sits far past the clean fair: on the exact clean prices of our
real-time sessions (round9/analysis/batch_diag.py), pushes above 50 bps were followed by a clean 5-interval move of only
~38 bps in the crowd's direction, so a unit sold into such a push and held is worth ~+27 bps before costs. The fade:
  - runs from hedge() (every price update) once our own book for the interval has gone out, at most every `fade_every` s;
  - X = log(screen / fair) per product, the fair being the bot's own robust fit with our impact and the tracked rivals'
    impact removed; alpha = the expected move still to come (the signal the quotes use);
  - trades only AGAINST the displacement (sign(alpha - X) = -sign(X)) and only where |X| >= fade_min;
  - size = fade_k x liquidity x (|alpha - X| - fee - fade_margin) lots (lot i costs i/k more than the first), at most
    fade_max_lots per product per call, within the same worst-case interval limits and groups as the book;
  - limit price: never give back more than half of the expected gain (book_lim applies as in the book).
Everything else is raj_r9_v3 byte for byte; fade_k = 0 gives the baseline.
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "raj_r9_v3.py"
OUT = HERE / "raj_r9_fade.py"

PATCHES = [
    # 1. header
    ("# R9 port of round8/strategies/raj_r8_v3.py by round9/port_r9.py: R9 rules, train-half (intervals 1-150) vol and roster, horizon 5.\n",
     "# R9 port of round8/strategies/raj_r8_v3.py by round9/port_r9.py: R9 rules, train-half (intervals 1-150) vol and roster, horizon 5.\n"
     "# raj_r9_fade: + post-batch overshoot fade (round9/strategies/make_fade.py, round9/NEW_METHOD.md). Built file: edit the generator.\n"),
    # 2. constructor parameters
    ("                 bridge=True, cust_lag=0, mix_clip=False, mix_min_prec=0.0, mix_mode=\"center\", trace=False):\n",
     "                 bridge=True, cust_lag=0, mix_clip=False, mix_min_prec=0.0, mix_mode=\"center\", trace=False,\n"
     "                 fade_k=0.5, fade_min_bps=40.0, fade_margin_bps=6.0, fade_every=0.3, fade_max_lots=40,\n"
     "                 fade_lot_min=1, fade_ttl=2.0, fade_alpha_w=1.0):\n"),
    # 3. store them (after book_gamma, a line that exists once)
    ("        self.book_gamma = book_gamma           # 1 = size as if we were alone; larger = leave room for rivals / error\n",
     "        self.book_gamma = book_gamma           # 1 = size as if we were alone; larger = leave room for rivals / error\n"
     "        # post-batch overshoot fade (make_fade.py): trade against a screen the crowd pushed past fair + alpha\n"
     "        self.fade_k = float(fade_k); self.fade_min = fade_min_bps / 1e4; self.fade_margin = fade_margin_bps / 1e4\n"
     "        self.fade_every = float(fade_every); self.fade_max_lots = int(fade_max_lots); self.fade_lot_min = int(fade_lot_min)\n"
     "        self._fade_t = 0.0; self.fade_n = [0, 0, 0]      # calls, orders, lots\n"
     "        self.fade_ttl = float(fade_ttl); self._fade_pend = []    # (time sent, product, signed lots): own reservation\n"
     "        self.fade_alpha_w = float(fade_alpha_w)   # weight of our expected move in the fade's edge (< 1: shrunk)\n"),
    # 4. call it from hedge() mid-session, before the (default-off) gap path
    ("            if self.gap_k > 0 and self.book_k == self.k:\n"
     "                return self._gap(market, portfolio)\n"
     "            return []\n",
     "            if self.fade_k > 0 and self.book_k == self.k:\n"
     "                out = self._fade(market, portfolio)\n"
     "                if out:\n"
     "                    return out\n"
     "            if self.gap_k > 0 and self.book_k == self.k:\n"
     "                return self._gap(market, portfolio)\n"
     "            return []\n"),
    # 5. the method, before _gap
    ("    def _gap(self, market, portfolio):\n",
     '''    def _fade(self, market, portfolio):
        """Post-batch overshoot fade: sell into a screen the crowd pushed up past fair + the move still to come (buy into
        one pushed down), only where the push is at least fade_min. Sized like the book (lot i costs i/k more), inside the
        same worst-case limits; throttled to one evaluation every fade_every seconds (the fit is the costly part)."""
        now = time.time()
        if now - self._fade_t < self.fade_every:
            return []
        self._fade_t = now
        if int(portfolio.get("breach_count", portfolio.get("breaches", 0)) or 0) >= self.max_breaches - 2:
            return []
        self.fade_n[0] += 1
        fair = self._fair(market)
        S = self.screen
        X = np.log(S / fair)                       # everyone's outstanding impact on each screen (ours included)
        # expected log move still to come (signed). fade_alpha_w < 1 shrinks it for the fade decision only: on the exact
        # clean prices of field B the move after a push X was ~10 bps + 0.45 X, smaller than the crowd's (and our) estimate
        alpha = self.fade_alpha_w * (self.beta @ self.M)
        edge = alpha - X                           # log gain of one unit bought at the screen
        sgn = np.sign(edge)
        ok = (np.abs(X) >= self.fade_min) & (sgn == -np.sign(X))
        net = np.abs(edge) - self.fee - self.fade_margin
        size = np.minimum(np.floor(self.fade_k * self.liq * net), self.fade_max_lots)
        want = np.nonzero(ok & (size >= self.fade_lot_min))[0]
        if not len(want):
            return []
        pos = np.zeros(len(self.ids))
        for p, v in (portfolio.get("positions") or {}).items():
            if p in self.idx:
                pos[self.idx[p]] = float(v)
        cap = self.cap_frac
        # worst case: every live quote, every book order in flight and every fade sent in the last fade_ttl seconds fills.
        # Fades keep their OWN short-lived reservation (not infl_up / infl_dn, which the quotes read and only the next
        # book resets): a rejected fade must not hold room the quotes need for the rest of the interval.
        self._fade_pend = [e for e in self._fade_pend if now - e[0] < self.fade_ttl]
        pu = np.zeros(len(self.ids)); pd_ = np.zeros(len(self.ids))
        for _, i, q in self._fade_pend:
            if q > 0:
                pu[i] += q
            else:
                pd_[i] -= q
        up = pos + self.q_up + self.infl_up + pu
        dn = pos - self.q_dn - self.infl_dn - pd_
        gup = np.array([sum(w * up[i] if w > 0 else w * dn[i] for i, w in mem) for mem in self.g_members])
        gdn = np.array([sum(w * dn[i] if w > 0 else w * up[i] for i, w in mem) for mem in self.g_members])
        trades = []
        for i in want[np.argsort(-(size * net * S)[want])]:
            s = sgn[i]
            room = cap * self.ilong[i] - up[i] if s > 0 else cap * self.ishort[i] + dn[i]
            for g, w in self.g_of[i]:
                if w * s > 0:
                    room = min(room, (cap * self.g_ilim[g] - gup[g]) / abs(w))
                else:
                    room = min(room, (cap * self.g_ilim[g] + gdn[g]) / abs(w))
            nlot = int(min(size[i], math.floor(room)))
            if nlot < self.fade_lot_min:
                continue
            if s > 0:
                up[i] += nlot
            else:
                dn[i] -= nlot
            self._fade_pend.append((now, int(i), nlot if s > 0 else -nlot))
            for g, w in self.g_of[i]:
                if w * s > 0:
                    gup[g] += abs(w) * nlot
                else:
                    gdn[g] -= abs(w) * nlot
            trades.append({"product_id": self.ids[i], "side": "BUY" if s > 0 else "SELL", "quantity": nlot,
                           "limit_price": float(S[i] * math.exp(s * self.book_lim * net[i]))})
        if trades:
            self.fade_n[1] += len(trades); self.fade_n[2] += sum(t["quantity"] for t in trades)
        return trades

    def _gap(self, market, portfolio):
'''),
]


def main():
    src = SRC.read_text(encoding="utf-8")
    for old, new in PATCHES:
        n = src.count(old)
        assert n == 1, (n, old[:80])
        src = src.replace(old, new)
    OUT.write_text(src, encoding="utf-8", newline="\n")
    print("wrote", OUT, len(src), "bytes")


if __name__ == "__main__":
    main()
