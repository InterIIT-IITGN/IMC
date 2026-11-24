"""Diagnostics for the rival-impact tracker (round8/agents/impact/impact_bot.py), one arena8 session.

    python -m round8.agents.impact.diag --intervals 60 --seed 60000 --seat 12 --params '{"rival_track": true, "rival_w": 0.0}'

`ours` = a recording subclass of the bot. The row hook exposes the true fair path and the engine's impact book, so:
  1. every observation the tracker classifies (impact-only / clock move / skipped) is checked against the true row;
  2. at every on_market the fair estimate of the bot (its own fit) and a shadow fit with the tracked rival impact removed
     (same screens, same starting legs) are compared with the TRUE fair; the true outstanding impact of all dealers
     (screen vs true fair) is split into ours (exact clock decay of q/k per trade) and the rest.
With rival_w 0 the bot trades exactly as the baseline (the tracker only watches), so the shadow fit is a paired what-if.
"""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from round6.sim import run as R  # noqa: E402
from round8 import arena8 as A  # noqa: E402

ST = {"row": 0, "S": None, "book": None}


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, str(ROOT / path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_rec(mod):
    class Rec(mod.Dealer):
        def __init__(self, **kw):
            super().__init__(**kw)
            self.d_obs = []            # (row, om, kind, ref_row)
            self.d_om = []
            self.d_refrow = None
            self.own_true = None
            self.own_row = None

        # ---- classification check
        def _observe(self, market, om=False):
            before = list(self.rv_n)
            super()._observe(market, om)
            a = self.rv_n
            kind = "imp" if a[0] > before[0] else "clk" if a[1] > before[1] else "skip" if a[2] > before[2] else "none"
            row = ST["row"]
            if kind in ("imp", "clk"):
                self.d_obs.append((row, om, kind, self.d_refrow))
                self.d_refrow = row

        def _own_decay(self):
            row = ST["row"]
            if self.own_true is None:
                self.own_true = np.zeros(self.n); self.own_row = row
            if row != self.own_row:
                self.own_true *= 0.5 ** (0.5 * (row - self.own_row) / self.hl)
                self.own_row = row

        def on_ack(self, ack):
            if self.ready:
                self._own_decay()
                for ex in (ack or {}).get("executions") or []:
                    i = self.idx[ex["product_id"]]
                    s = 1.0 if ex["side"] == "BUY" else -1.0
                    self.own_true[i] += s * float(ex["quantity"]) / self.liq[i]
            return super().on_ack(ack)

        def _fit(self, L, y):
            """The bot's fit (same passes and weights) from legs L on log screens y."""
            F = self.W @ L
            r = y - np.log(F)
            B = (self.W * L[None, :]) / F[:, None]
            w = np.ones(len(y))
            for it in range(self.fit_passes):
                Bw = B * w[:, None]
                G = B.T @ Bw + self.eye_reg
                step = np.linalg.solve(G, Bw.T @ r)
                miss = np.abs(r - B @ step)
                w = np.minimum(1.0, self.thr / np.maximum(miss, 1e-12))
            return L * np.exp(step)

        def on_market(self, market, portfolio, exchange=None):
            L0 = None if not self.ready or self.L is None else self.L.copy()
            out = super().on_market(market, portfolio, exchange)
            try:
                if L0 is None or self.screen is None or self.k is None:
                    return out
                row = ST["row"]
                ft = ST["S"].fair[row]
                lS = np.log(self.screen)
                Lr = self._fit(L0, lS - self._I_fit - self.Rv)      # shadow: tracked rival impact removed
                self.d_om.append({"k": self.k, "row": row, "lft": np.log(ft), "lS": lS, "lfb": np.log(self.W @ self.L),
                                  "lfr": np.log(self.W @ Lr), "I": self._I_fit.copy(), "Rv": self.Rv.copy(),
                                  "own": self._own_fit.copy(), "mv": self.beta @ self.M_now, "gate": self.gate})
            except Exception as exc:  # pragma: no cover
                print("diag error", exc)
            return out

        def _decay(self, market):
            """I after decay = what the fit subtracts (captured for the shadow fit; the acks of our book come later)."""
            super()._decay(market)
            self._I_fit = self.I.copy()
            if self.ready:
                self._own_decay()
                self._own_fit = self.own_true.copy()
    return Rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bot", default="round8/agents/impact/impact_bot.py")
    ap.add_argument("--params", default='{"rival_track": true, "rival_w": 0.0}')
    ap.add_argument("--field", default="r6like"); ap.add_argument("--gen", default="r8train")
    ap.add_argument("--intervals", type=int, default=60); ap.add_argument("--seed", type=int, default=60000)
    ap.add_argument("--seat", type=int, default=12, help="our seat (1 = first to the exchange), fixed order")
    ap.add_argument("--opts", default="{}")
    ap.add_argument("--out", default=None)
    ap.add_argument("--live-open", action="store_true", help="every on_market() sees the boundary prices (live)")
    a = ap.parse_args()
    opts = json.loads(a.opts); prm = json.loads(a.params)
    mod = load_module(a.bot, "impact_bot_diag")
    Rec = make_rec(mod)
    spec = A.build_spec(a.field)
    K, S, roster = A.make_session(a.gen, a.intervals, a.seed, opts)
    dealers = []
    for lab, path, p in spec:
        d = Rec(**prm) if lab == "ours" else R.load_dealer(path, p)
        dealers.append((lab, d))
    perm = np.random.default_rng(a.seed + 7770).permutation(len(dealers))
    dealers = [dealers[i] for i in perm]
    j = [lab for lab, _ in dealers].index("ours")
    dealers.insert(a.seat - 1, dealers.pop(j))
    ours = dict(dealers)["ours"]
    if a.live_open:
        from round8.agents.impact.bench_x import BoundaryOpen
        boundary = {}
        dealers = [(lab, BoundaryOpen(d, boundary)) for lab, d in dealers]

    def hook(book, S_, row, k, rng):
        ST["row"] = row; ST["S"] = S_; ST["book"] = book
    types = R.customer_types(roster)
    res = R.run_session(K, S, dealers, field=R.Field("none", types, a.seed, 1.0), seed=a.seed, quote_every="last",
                        cap=(0.003, 0.012), hl_sigma=0.4, damping=0.01, horizon=A.HORIZON, version_on_trade=True,
                        order_mode="fixed", rival_impact=hook)
    r = res["ours"]
    print(f"ours pnl {r['pnl']:.0f} fills {r['n_fill']:.0f} impact {r['impact_cost']:.0f} rv_n {ours.rv_n} "
          f"errors {r['n_errors']} failed {ours.failed}")
    if ours.failed:
        print(ours.last_error)
    # 1. classification
    obs = ours.d_obs
    tot = {"imp_ok": 0, "imp_bad": 0, "clk_ok": 0, "clk_missed": 0}
    first_imp = 0
    for row, om, kind, ref in obs:
        if ref is None:
            continue
        moved = row != ref
        if kind == "imp":
            tot["imp_bad" if moved else "imp_ok"] += 1
        else:
            tot["clk_ok" if moved else "clk_missed"] += 1
    print("classification vs true row:", tot)
    # 2. fair errors at on_market
    D = ours.d_om[5:]
    n_ind = 50
    ind = np.zeros(len(D[0]["lS"]), dtype=bool); ind[ours.leg_idx] = True
    eb = np.array([d["lfb"] - d["lft"] for d in D]) * 1e4
    er = np.array([d["lfr"] - d["lft"] for d in D]) * 1e4
    T = np.array([d["lS"] - d["lft"] for d in D]) * 1e4
    own = np.array([d["own"] for d in D]) * 1e4
    I = np.array([d["I"] for d in D]) * 1e4
    Rv = np.array([d["Rv"] for d in D]) * 1e4
    mv = np.array([d["mv"] for d in D]) * 1e4
    Rt = T - own
    for nm, m in (("indep", ind), ("formula", ~ind)):
        print(f"--- {nm}: rms bps: fair err base {np.sqrt((eb[:, m] ** 2).mean()):.2f} rv {np.sqrt((er[:, m] ** 2).mean()):.2f} | "
              f"total impact T {np.sqrt((T[:, m] ** 2).mean()):.2f} own(true) {np.sqrt((own[:, m] ** 2).mean()):.2f} "
              f"own I {np.sqrt((I[:, m] ** 2).mean()):.2f} rival(true) {np.sqrt((Rt[:, m] ** 2).mean()):.2f} "
              f"Rv {np.sqrt((Rv[:, m] ** 2).mean()):.2f}")
        x = Rt[:, m].ravel(); y = Rv[:, m].ravel()
        print(f"    Rv vs rival(true): slope {np.polyfit(x, y, 1)[0]:.2f} corr {np.corrcoef(x, y)[0, 1]:.2f}; "
              f"fair err base on rival(true) slope {np.polyfit(x, eb[:, m].ravel(), 1)[0]:.2f} "
              f"rv {np.polyfit(x, er[:, m].ravel(), 1)[0]:.2f}; corr(fair err base, expected move) "
              f"{np.corrcoef(eb[:, m].ravel(), mv[:, m].ravel())[0, 1]:.2f}")
        sg = np.sign(mv[:, m]); t = T[:, m]
        cases = []
        for gw in (1.0, 1.5):
            cases.append((f"base plain {gw}", gw * (eb[:, m] - t)))
            cases.append((f"rv   plain {gw}", gw * (er[:, m] - t)))
        for gw in (1.5, 2.0):
            kb = I[:, m]; kr = I[:, m] + Rv[:, m]
            cases.append((f"base split {gw}", -kb + gw * (eb[:, m] - t + kb)))
            cases.append((f"rv   split {gw}", -kr + gw * (er[:, m] - t + kr)))
        for lab, gap in cases:
            err = gap + t                                   # gap term error vs the true gap -T
            print(f"    gap error {lab}: rms {np.sqrt((err ** 2).mean()):6.2f} bps, mean signed by move {np.mean(err * sg):+6.2f}")
    for nm, m in (("indep", ind), ("formula", ~ind)):
        t = T[:, m]; i = I[:, m]; rr = Rv[:, m]; sg = np.sign(mv[:, m])
        print(f"{nm}: impact left in the fit's input, rms (signed by move): baseline T-I {np.sqrt(((t - i) ** 2).mean()):.1f} "
              f"({((t - i) * sg).mean():+.1f}), tracker T-I-Rv {np.sqrt(((t - i - rr) ** 2).mean()):.1f} "
              f"({((t - i - rr) * sg).mean():+.1f}); T {np.sqrt((t ** 2).mean()):.1f} ({(t * sg).mean():+.1f})")
    g = np.array([d["gate"] for d in ours.d_om]); kk = np.array([d["k"] for d in ours.d_om])
    q = [(lo, hi) for lo, hi in ((1, 25), (26, 50), (51, 100), (101, 150), (151, 200), (201, 300)) if (kk >= lo).any() and lo <= kk.max()]
    print("gate by interval range: " + "  ".join(f"{lo}-{hi}: {g[(kk >= lo) & (kk <= hi)].mean():.2f}" for lo, hi in q
                                                 if ((kk >= lo) & (kk <= hi)).any()) +
          f"  | b_info at the end {getattr(ours, 'b_info', float('nan')):.2f}")
    if a.out:
        np.savez_compressed(a.out, eb=eb, er=er, T=T, own=own, I=I, Rv=Rv, mv=mv, ind=ind)


if __name__ == "__main__":
    main()
