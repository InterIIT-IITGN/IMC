"""kalp_own_r9.py + harsh_r9 features as options -> kalp_obh_r9.py (all options off = kalp_own_r9).

    python3 round9/strategies/make_obcomb.py

rank        value of an order / of notional from the rank controller, with its cut-only spend brake (replaces lam)
buckets     rival model per notional bucket (own residual curve and spread each)
room_share  quote room goes to the best value per share of the product's interval limit
book_cap    share of the limits the exchange trades may use (harsh_r9: 0.95)
The first two are copied from round9/harsh/harsh_body.py.
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
own = (HERE / "kalp_own_r9.py").read_text(encoding="utf-8")
har = (HERE.parent / "harsh" / "harsh_r9_v1.py").read_text(encoding="utf-8")


def cut(src, start, end):
    i = src.index(start)
    return src[i:src.index(end, i)]


assert own.count("class Dealer:") == 1
base = own.replace("class Dealer:", "class OwnDealer:")
assert 'if __name__' not in base
# harsh_r9's own methods, renamed where own_base has a method of the same name
marginal = cut(har, "    def _marginal(", "    def _ctrl(")
rank_ctrl = cut(har, "    def _ctrl(", "    def quote(").replace("def _ctrl(", "def _rank_ctrl(").replace(
    "        if k % 50 == 0:\n            self._status()\n", "").replace("self.spent", "self.cost")
b_learn = cut(har, "    def _learn(", "    def _marginal(").replace("def _learn(", "def _learn_b(")
b_const = cut(har, "NB = np.array(", "\n\n")

extra = '''

# ---------------------------------------------------------------- options taken from harsh_r9
''' + b_const + '''
ZB = np.linspace(-3.5, 3.0, 53)


class Dealer(OwnDealer):
    def __init__(self, rank=False, buckets=False, room_share=False, book_cap=None, n_teams=23, round_points=2500.0,
                 pts_per_k=30.0, rank_on=True, rank_rel=0.05, rank_rel_k=0.5, rank_abs_o=20.0, rank_abs_v=2.0e5, warm=30,
                 v_order0=4.0, v_vol0=15.0, v_order_min=0.5, v_order_max=12.0, v_vol_min=2.0, v_vol_max=40.0, **kw):
        mine = {k: v for k, v in locals().items() if k not in ("self", "kw", "__class__")}
        super().__init__(**kw)
        for k, v in mine.items():
            setattr(self, k, v)
        self.brake, self.v_order, self.v_vol = 1.0, float(v_order0), float(v_vol0)
        self.me, self.t_cnt, self.t_ntl = None, {}, {}
        self.hist_z = None

    def _setup(self, market):
        super()._setup(market)
        if self.buckets:
''' + cut(har, "        mu0 = -173.0 *", "        self.A = np.zeros").replace("\n        ", "\n            ").replace(
    "        mu0", "            mu0", 1).rstrip(" ") + '''            self.A, self.b = np.zeros((NF, NF)), np.zeros(NF)
            self.th = self.th0.copy()
            self.spread = np.ones(NK)
            hz = self.hist_z
            self.hist_z = np.tile(hz, (NK, 1))
            self._surv()

    def _surv(self):
        if not self.buckets or np.ndim(self.hist_z) == 1:
            return super()._surv()
        c = np.cumsum(self.hist_z, axis=1)
        tail = 1.0 - (c - 0.5 * self.hist_z) / c[:, -1:]
        self.S_z = np.array([np.interp(ZB, HB, tail[b]) for b in range(NK)])

    def _learn(self):
        return self._learn_b() if self.buckets else super()._learn()

''' + b_learn + marginal + rank_ctrl + '''    def _ctrl(self, portfolio):
        return self._rank_ctrl(portfolio) if self.rank else super()._ctrl(portfolio)

    def _trades(self, *a, **kw):
        if self.book_cap is None:
            return super()._trades(*a, **kw)
        full, self.cap = self.cap, self.book_cap
        try:
            return super()._trades(*a, **kw)
        finally:
            self.cap = full

    def on_customer_result(self, result):
        try:
            w = result.get("winner")
            px = result.get("price")
            if w is not None and px:
                q = float(result.get("quantity") or 0.0)
                self.t_cnt[w] = self.t_cnt.get(w, 0.0) + 1.0
                self.t_ntl[w] = self.t_ntl.get(w, 0.0) + q * float(px)
                if result.get("traded"):
                    self.me = w
        except Exception:
            self._oops()
        super().on_customer_result(result)

    def _oops(self):
        super()._oops()
        if self.errors <= 3:
            print("[obh] error", self.errors, self.last_error, flush=True)
'''

# _quote: own_base's, with the three quote-side options
q = cut(own, "    def _quote(", "    def _ctrl(")


def sub(old, new):
    global q
    assert q.count(old) == 1, (q.count(old), old)
    q = q.replace(old, new)


sub("        bonus = self.lam * (self.v_flow + self.v_order / nt * 1e4)\n",
    """        if self.rank:
            bonus = self.v_vol + self.v_order / nt * 1e4
        else:
            bonus = self.lam * (self.v_flow + self.v_order / nt * 1e4)
""")
a = q.index("        X, s0 = self._features(")
b = q.index("        pa = np.clip(")
generic = q[a:b]
q = q[:a] + """        if self.buckets:
            bk = np.searchsorted(NB, nt)
            X = np.zeros((m, NF))
            X[np.arange(m), bk] = 1.0
            X[:, NK] = np.clip(alpha / 20.0, -4.0, 4.0)
            X[:, NK + 1], X[:, NK + 2] = (cls > 0), (cls < 0)
            s0 = bk                                     # the record's slot for the spread carries the bucket
            mu = X @ self.th
            sg = self.s_b[bk] * self.spread[bk]
            E = np.clip(mu[:, None] + sg[:, None] * ZB[None, :], -self.max_pay_bps, self.accept_hi)
            zz = (E - mu[:, None]) / sg[:, None]
            pw = np.empty_like(E)
            for h in np.unique(bk).tolist():
                r = bk == h
                pw[r] = np.interp(zz[r].ravel(), ZB, self.S_z[h]).reshape(-1, len(ZB))
        else:
""" + "".join("    " + line if line.strip() else line for line in generic.splitlines(True)) + q[b:]
sub("order = np.argsort(-best)\n",
    "order = np.argsort(-best / (qty / self.lim[pi]) if self.room_share else -best)\n")
sub("""                break
            i = int(pi[a])""", """                if self.room_share:
                    continue
                break
            i = int(pi[a])""")
sub("float(s0[a])", "(int(s0[a]) if self.buckets else float(s0[a]))")

(HERE / "kalp_obh_r9.py").write_text(base.rstrip() + "\n" + extra + "\n" + q.rstrip() + "\n", encoding="utf-8", newline="\n")
print("kalp_obh_r9.py written")
