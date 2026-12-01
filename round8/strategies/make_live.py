"""Build the E17 "live ideas" bots: best_r8 / raj_r8_v3 plus the R7/R6 live-session ideas L1-L7 as constructor options,
all OFF by default (round8/LIVE_IDEAS_RESULTS.md; findings in round8/LIVE_SESSIONS_ANALYSIS.md).

    python3 round8/strategies/make_live.py        # writes best_r8_live.py, raj_r8_v3_live.py

Every edit is a textual patch with an exact anchor (asserted to occur exactly once), so the defaults run the parent's code
path unchanged; re-run after any parent change, never edit the _live.py files by hand.

Options (defaults = parent):
  L1 smart_off=False      refuse every RFQ of a smart customer (roster accuracy >= smart_x)
     smart_add=0.0        or: subtract this many bps from the value of a smart customer's fill (wider quotes)
  L2 l2_neg=1.0           extra weight on a fill's expected move when it goes AGAINST us (alpha < 0): value += (l2_neg - 1) min(alpha, 0)
     l2_cut=None          refuse fills whose alpha (bps, after q_alpha) is below -l2_cut
  L3 l3=None              (size 2, size 4, size 10) bps added to the value of a fill: per-size edge offsets
  L4 l4_lots=0            book orders at most this many lots; the rest l4_lots per later price row, each chunk
                         re-priced at the current screen (sent only while the book's edge still pays)
     l4_max_sec=2.5       ... until this many seconds into the interval (then dropped)
  L5 l5_hold=0.0          share of each book order held back at the open ...
     l5_row=1             ... decided on this price row (0.5 s per row) with the book's edge re-evaluated at the current screen
     l5_min_bps=0.0       ... and sent only if the rivals' tracked impact since our book pushed the screen our way by >= this
  L6 l6_sec=None          no intra-interval (gap) trades later than this many seconds into the interval
  E18 l2_minq=0          the L2 cut applies only to RFQs of at least this quantity (0 = all)
      lq_alpha=1.0        extra weight of the expected move in the quote value: value += (lq_alpha - 1) alpha
  L7 l7_fade=1.0          size multiplier of intra-interval trades that mostly fade the screen's gap to fair
     l7_follow=1.0        ... and of those that mostly follow the expected move
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent

PARAMS = (", smart_off=False, smart_add=0.0, smart_x=0.54, l2_neg=1.0, l2_cut=None, l3=None, l4_lots=0, l4_max_sec=2.5, "
          "l5_hold=0.0, l5_row=1, l5_min_bps=0.0, l6_sec=None, l7_fade=1.0, l7_follow=1.0, l2_minq=0, lq_alpha=1.0")

INIT = '''        # ---- E17 live-session options (round8/strategies/make_live.py). All OFF by default = the parent bot.
        self.smart_off = bool(smart_off); self.smart_add = float(smart_add); self.smart_x = float(smart_x)   # L1
        self._lv_smart = None
        self.l2_neg = float(l2_neg); self.l2_cut = None if l2_cut is None else float(l2_cut)                 # L2
        self.l3 = None if l3 is None else tuple(float(x) for x in l3)                                       # L3
        self.l4_lots = int(l4_lots); self.l4_max_sec = float(l4_max_sec)                                     # L4
        self.l5_hold = float(l5_hold); self.l5_row = int(l5_row); self.l5_min_bps = float(l5_min_bps)        # L5
        self.l6_sec = None if l6_sec is None else float(l6_sec)                                             # L6
        self.l7_fade = float(l7_fade); self.l7_follow = float(l7_follow)                                     # L7
        self.l2_minq = int(l2_minq); self.lq_alpha = float(lq_alpha)                                     # E18
        self.lv_q = self.smart_off or self.smart_add != 0.0 or self.l2_neg != 1.0 or self.l2_cut is not None \\
            or self.l3 is not None or self.lq_alpha != 1.0
        self._lv_rows = 0; self._lv_q = []; self._lv_qk = None; self._lv_sent = 0; self._lv_Rv0 = None
        self.lv_n = [0, 0, 0, 0, 0]            # L4 chunks sent, L5 sent, L5 dropped, L6 skips, L1/L2 refusals
'''

METHODS = '''
    # ---------------------------------------------------------------------------------------------------- E17 options
    def _lv_value(self, value, alpha, cs, qty, m):
        """L1 / L2 / L3: the value (bps of notional) of each RFQ's fill; -1e9 = refused."""
        v = value.copy()
        if self.lq_alpha != 1.0:                    # E18: weight of the expected move in the quotes (as best_r8's q_alpha)
            v += (self.lq_alpha - 1.0) * alpha
        if self.l2_neg != 1.0:
            v += (self.l2_neg - 1.0) * np.minimum(alpha, 0.0)
        if self.l3 is not None:
            v += np.where(qty <= 2, self.l3[0], np.where(qty <= 4, self.l3[1], self.l3[2]))
        if self.smart_off or self.smart_add:
            if self._lv_smart is None:
                self._lv_smart = frozenset(c for c, x in ROSTER.items() if x >= self.smart_x)
            sm = np.fromiter((c in self._lv_smart for c in cs), dtype=bool, count=m)
            if sm.any():
                if self.smart_off:
                    v[sm] = -1e9; self.lv_n[4] += int(sm.sum())
                else:
                    v[sm] -= self.smart_add
        if self.l2_cut is not None:
            bad = alpha < -self.l2_cut
            if self.l2_minq > 0:                    # E18: the cut only for RFQs of at least this size
                bad &= qty >= self.l2_minq
            if bad.any():
                v[bad] = -1e9; self.lv_n[4] += int(bad.sum())
        return v

    def _lv_el(self, market):
        """Seconds since the interval opened: the exchange's clock live, price rows (0.5 s each) in the simulator."""
        isec = float(market.get("interval_seconds") or 5.0)
        ca = market.get("closes_at")
        if ca is not None:
            try:
                return time.time() - (float(ca) - isec)
            except Exception:
                pass
        return self._lv_rows * isec / 10.0

    def _lv_split(self, trades, oi, sg):
        """L4 / L5: send only the front of each book order now, queue the rest (their limit room stays reserved)."""
        self._lv_q = []; self._lv_qk = self.k; self._lv_sent = 0
        self._lv_Rv0 = self.Rv.copy() if self.rival_track else None
        out = []
        for t, i, s in zip(trades, oi.tolist(), sg.tolist()):
            q = int(t["quantity"]); buy = s > 0
            hold = int(q * self.l5_hold) if self.l5_hold > 0 else 0
            front = q - hold
            send = min(front, self.l4_lots) if self.l4_lots > 0 else front
            if send > 0:
                out.append({**t, "quantity": send})
            if front - send > 0:
                self._lv_q.append([i, buy, front - send, t["limit_price"], 0])
            if hold > 0:
                self._lv_q.append([i, buy, hold, None, 1])
        return out

    def _lv_drop(self, i, buy, q):
        if buy:
            self.infl_up[i] = max(0.0, self.infl_up[i] - q)
        else:
            self.infl_dn[i] = max(0.0, self.infl_dn[i] - q)

    def _lv_drain(self, market):
        """One step per price row of the queued book lots (L4 chunks at the book's limit, L5 held lots re-priced)."""
        if self._lv_qk != self.k or self._lv_rows <= self._lv_sent:
            return []
        self._lv_sent = self._lv_rows
        el = self._lv_el(market)
        fair = None; edge = None
        out = []; keep = []
        for it in self._lv_q:
            i, buy, rem, lim, kind = it
            s = 1.0 if buy else -1.0
            if kind == 0 and el > self.l4_max_sec:
                self._lv_drop(i, buy, rem)
                continue
            if kind == 1 and self._lv_rows < self.l5_row:
                keep.append(it)
                continue
            if edge is None:
                # the book's edge at the current screen: known impact (ours, including the lots already bought, and
                # the rivals' tracked impact) is a cost, so a lot goes only while it still pays
                fair = self._fair(market); S = self.screen
                if self.gap_split:
                    known = self.I + self.rival_w * self.Rv if self.rival_track else self.I
                    edge = self.beta @ self.M_now - known + self.gap_w * (np.log(fair / S) + known)
                else:
                    edge = self.beta @ self.M_now + self.gap_w * np.log(fair / S)
                fee = self.fee if np.ndim(self.fee) == 0 else None
            f = fee if fee is not None else self.fee[i]
            net = abs(edge[i]) - f
            ok = edge[i] * s > 0 and net > 0
            if kind == 1:
                push = 0.0 if self._lv_Rv0 is None else (self.Rv[i] - self._lv_Rv0[i]) * s * 1e4
                ok = ok and push >= self.l5_min_bps
            q = int(min(rem, math.floor(self.liq[i] * net / self.book_gamma))) if ok else 0
            if kind == 0:
                q = min(q, self.l4_lots)
            if q >= 1:
                out.append({"product_id": self.ids[i], "side": "BUY" if buy else "SELL", "quantity": q,
                            "limit_price": float(S[i] * math.exp(s * self.book_lim * net))})
                self.lv_n[0 if kind == 0 else 1] += 1
            else:
                q = 0
            if kind == 0 and ok and rem - q > 0:
                keep.append([i, buy, rem - q, lim, 0])           # L4: the rest waits for the next row
            elif rem - q > 0:
                self._lv_drop(i, buy, rem - q); self.lv_n[2] += 1
        self._lv_q = keep
        return out
'''


def patch(src, old, new, count=1):
    n = src.count(old)
    assert n == count, f"anchor found {n} times (want {count}): {old[:80]!r}"
    return src.replace(old, new)


def build(parent, dest, doc):
    s = (HERE / parent).read_text()
    # constructor: new keyword parameters at the end of the signature, their setup first in the body
    m = re.search(r"    def __init__\(self(.*?)\):\n", s, re.S)
    assert m and s.count("    def __init__(self") == 1
    sig = m.group(0)
    s = s.replace(sig, sig[:-3] + PARAMS + "):\n" + INIT, 1)
    # clock-move counter: price rows since the interval's market (the open)
    s = patch(s, "                self.rv_n[1] += 1\n",
              "                self.rv_n[1] += 1\n                self._lv_rows = 0 if om else self._lv_rows + 1\n")
    # L1-L3: the value of each customer fill
    s = patch(s, "        value = alpha + inventory + bonus\n",
              "        value = alpha + inventory + bonus\n        if self.lv_q:\n"
              "            value = self._lv_value(value, alpha, cs, qty, m)\n")
    # L4 / L5: split the book's orders
    old = ('        trades = [{"product_id": p, "side": "BUY" if b else "SELL", "quantity": qq, "limit_price": lp}\n'
           '                  for p, b, qq, lp in zip(self.ids_arr[oi].tolist(), bs.tolist(), q.tolist(), limit.tolist())]\n'
           '        return [{"type": "trades", "trades": trades}]\n')
    s = patch(s, old, old.replace('        return [{"type": "trades", "trades": trades}]\n',
                                  '        if self.l4_lots > 0 or self.l5_hold > 0:\n'
                                  '            trades = self._lv_split(trades, oi, s[sel])\n'
                                  '            if not trades:\n                return []\n'
                                  '        return [{"type": "trades", "trades": trades}]\n'))
    # L4 / L5 drain and L6 cut-off in hedge(), mid-session branch, before the intra-interval gap trades
    s = patch(s, "            if self.gap_k > 0 and self.book_k == self.k:\n",
              "            if self._lv_q and self.book_k == self.k:\n"
              "                out = self._lv_drain(market)\n"
              "                if out:\n                    return out\n"
              "            if self.l6_sec is not None and self.gap_k > 0 and self._lv_el(market) > self.l6_sec:\n"
              "                self.lv_n[3] += 1\n                return []\n"
              "            if self.gap_k > 0 and self.book_k == self.k:\n")
    # L7: fade vs follow sizing of the gap trades
    s = patch(s, "        size = np.floor(self.gap_k * self.liq * net)\n",
              "        size = np.floor(self.gap_k * self.liq * net)\n"
              "        if self.l7_fade != 1.0 or self.l7_follow != 1.0:\n"
              "            g = np.log(fair / S) * np.sign(edge)\n"
              "            fade = np.maximum(g, 0.0) >= 0.5 * np.abs(edge)    # the gap to fair is most of the gain\n"
              "            size = np.floor(self.gap_k * self.liq * net * np.where(fade, self.l7_fade, self.l7_follow))\n")
    # methods: before quote()
    s = patch(s, "    def quote(self, orders, market, portfolio):\n", METHODS.lstrip("\n").replace(
        "    # ----", "    # ----", 1) + "\n    def quote(self, orders, market, portfolio):\n")
    s = f'"""{doc} (generated by round8/strategies/make_live.py; options L1-L7 OFF by default)."""\n' + s
    (HERE / dest).write_text(s)
    print("wrote", dest)


if __name__ == "__main__":
    build("best_r8.py", "best_r8_live.py", "best_r8 + E17 live-session options")
    build("raj_r8_v3.py", "raj_r8_v3_live.py", "raj_r8_v3 + E17 live-session options")
