"""harsh_r9_v1.py + own_tox's two options (off by default = harsh_r9_v1) -> harsh_comb_r9.py.

    python3 round9/strategies/make_comb.py

toxic_bps  no rank value (V_order, V_vol) for an RFQ whose expected move against us is worse than this (bps)
ack_fix    exchange orders in flight are released per batch, not all at once by whichever ack arrives first
Both are ported from round9/strategies/own_body.py.
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
s = (HERE.parent / "harsh" / "harsh_r9_v1.py").read_text(encoding="utf-8")


def sub(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old)
    s = s.replace(old, new)


sub("end_intervals=3, last_trade=1):", "end_intervals=3, last_trade=1,\n                 toxic_bps=None, ack_fix=False):")
sub("        self.n_quotes = self.n_wins = 0\n",
    "        self.n_quotes = self.n_wins = 0\n        self.pend = []                    # ack_fix: [time sent, [(product, signed lots), ...]] per batch\n")
sub("""        if time.time() - self.t_p > 1.5:
            self.up_p[:] = 0.0
            self.dn_p[:] = 0.0
        up, dn""", """        if self.ack_fix:
            now = time.time()
            del self.pend[:-50]
            self.up_p[:] = 0.0
            self.dn_p[:] = 0.0
            for t, items in self.pend:
                if now - t <= 1.5:
                    for i, q in items:
                        if q > 0:
                            self.up_p[i] += q
                        else:
                            self.dn_p[i] -= q
        elif time.time() - self.t_p > 1.5:
            self.up_p[:] = 0.0
            self.dn_p[:] = 0.0
        up, dn""")
sub("            self.t_p = time.time()\n", """            self.t_p = time.time()
            if self.ack_fix:
                self.pend.append([self.t_p, [(self.ix[o["product_id"]], o["quantity"] if o["side"] == "BUY" else -o["quantity"])
                                             for o in out]])
""")
sub("""            if fix:
                return fix
""", """            if fix:
                if self.ack_fix:
                    self.pend.append([time.time(), []])   # its ack must not release another batch
                return fix
""")
sub("""                self.up_p[:] = 0.0
                self.dn_p[:] = 0.0
        except Exception:""", """                if self.ack_fix:
                    if self.pend:
                        self.pend.pop(0)
                else:
                    self.up_p[:] = 0.0
                    self.dn_p[:] = 0.0
        except Exception:""")
sub("        per = (E + (self.q_alpha * alpha + relief + self.v_vol)[:, None]) * (nt / 1e4)[:, None] + self.v_order\n",
    """        vv, vo = self.v_vol, self.v_order
        if self.toxic_bps is not None:
            ok = alpha >= -float(self.toxic_bps)
            vv, vo = np.where(ok, self.v_vol, 0.0), np.where(ok, self.v_order, 0.0)[:, None]
        per = (E + (self.q_alpha * alpha + relief + vv)[:, None]) * (nt / 1e4)[:, None] + vo
""")
(HERE / "harsh_comb_r9.py").write_text(s, encoding="utf-8", newline="\n")
print("harsh_comb_r9.py written")
