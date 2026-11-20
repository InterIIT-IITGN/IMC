"""Why does sayeed_r7 beat Kalp's final? PnL attribution by source plus ablations.

    python round7/analysis/sayeed_vs_kalp.py --sessions 30 --intervals 400 --out round7/results/sayeed_vs_kalp/run.json
    python round7/analysis/sayeed_vs_kalp.py --report round7/results/sayeed_vs_kalp/run.json

Set-up as round7/analysis/h2h_teammates.py synth mode (train-half generator, train roster for every bot, R7 customer ids,
war x4 field, version_on_trade on). Each variant plays ALONE in the mixed6 crowd on the same seeds (paired), and a
"shared" arena puts kalp_final and sayeed together in the crowd.

Every bot is wrapped in a recorder that tags each exchange execution by the callback that sent it:
    book      on_market() (row-0 alpha book)
    hedge_lim hedge() trades with a limit price (Kalp: fade + book re-target; Sayeed: none)
    hedge_mkt hedge() trades without a limit price (limit / end-of-session hedges)
    close     hedge() in the closing window
and the engine records customer fills. Each unit is split into
    at_exec   sg * q * (true fair - price)          (impact paid on the exchange; edge vs fair on customer fills)
    alpha4    sg * q * (fair 40 rows later - fair)  (the move over the 4-interval horizon)
    hold      sg * q * (settlement - fair 40 rows later)   (holding beyond the horizon)
so pnl = sum(at_exec + alpha4 + hold) - fees - penalties (checked).

Variants (text patches of the bot files, asserted unique):
    sayeed_target  Sayeed's book trades only up to Kalp-style targets: size = max(0, k (gain - fee)/gamma - sgn x pos)
    kalp_accum     Kalp's row-0 book sends fresh lots each interval (d = target, not target - position)
    sayeed_nogap   Sayeed's book gain without the fair-vs-screen gap (signal only)
    sayeed_noflow  no points bonuses: quotes on alpha + inventory only
    sayeed_lsfair  plain least-squares fair value (no down-weighting of disagreeing screens)
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1"); os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "round7" / "analysis"))
from round6.sim import run as R  # noqa: E402
from round6.sim.arena_pair import CROWDS, CORES  # noqa: E402
from round6.sim.market6 import synth_session, ROSTER_R7, TICKS  # noqa: E402
import holdout as HO  # noqa: E402
from h2h_teammates import load  # noqa: E402

KALP = "round7/final_submission/3089_round7.py"
SAY = "round7/sayeed/sayeed_r7.py"
HF = "round7/harsh/harsh_r7_v1_fast.py"
KS = "round7/strategies/kalp_sayeed_r7.py"
PATCHES = {
    "sayeed_target": (SAY, [("        closing = left is not None and left < self.end_intervals\n",
                             "        size = np.maximum(0.0, size - sgn * pos)   # PATCH: trade only up to the target\n"
                             "        closing = left is not None and left < self.end_intervals\n")]),
    "kalp_accum": (KALP, [("        d = tgt - pos_f\n", "        d = tgt   # PATCH: fresh lots every interval\n")]),
    "sayeed_nogap": (SAY, [("edge = self.beta @ self.M_now + np.log(fair / S)", "edge = self.beta @ self.M_now   # PATCH")]),
}
VARIANTS = {  # name: (path or patch name, params, loader name for the roster swap)
    "kalp_final": (KALP, {}, "kalp_final"),
    "sayeed": (SAY, {}, "sayeed_r7"),
    "sayeed_target": ("sayeed_target", {}, "sayeed_r7"),
    "kalp_accum": ("kalp_accum", {}, "kalp_final"),
    "sayeed_nogap": ("sayeed_nogap", {}, "sayeed_r7"),
    "sayeed_noflow": (SAY, {"flow_bonus_bps": 0.0, "order_bonus": 0.0, "bonus_budget": 0.0, "loss_frac": 0.0}, "sayeed_r7"),
    "sayeed_lsfair": (SAY, {"fit_bps": 1e9}, "sayeed_r7"),
    # kalp_sayeed_r7 hybrid (round7/strategies/kalp_sayeed_r7.py): Sayeed's bot + Kalp's fade and/or book controller
    "ks": (KS, {}, "sayeed_r7"),
    "harsh": ("round7/harsh/harsh_r7_v1_fast.py", {}, "sayeed_r7"),   # Harsh's bot, fast build (identical outputs)
    # E61: guideline ideas on Harsh's bot (the final since 2026-11-19)
    "h_base": (HF, {}, "sayeed_r7"),
    "h_skew12": (HF, {"skew_bps": 12.0}, "sayeed_r7"),          # use customers to unwind: stronger quote inventory skew
    "h_skew20": (HF, {"skew_bps": 20.0}, "sayeed_r7"),
    "h_prior200": (HF, {"prior_strength": 200.0}, "sayeed_r7"),  # customer prior closer to 50/50: learn live 3x faster
    "h_end3": (HF, {"end_intervals": 3}, "sayeed_r7"),           # the close: wind down over 3 intervals, not 4
    "h_stop1": (HF, {"book_stop": 1}, "sayeed_r7"),              # ... book trades until 1 interval before the end
    "h_end3_stop1": (HF, {"end_intervals": 3, "book_stop": 1}, "sayeed_r7"),
    # E63: the final kalp_harsh_r7 (Harsh fast + skew 20 + end 3 / stop 1 as defaults)
    "kalp_harsh": ("round7/strategies/kalp_harsh_r7.py", {}, "sayeed_r7"),
    "ks_fade": (KS, {"fade": True}, "sayeed_r7"),
    "ks_bk": (KS, {"bk_from": 40}, "sayeed_r7"),
    "ks_both": (KS, {"fade": True, "bk_from": 40}, "sayeed_r7"),
    "ks_fade_m2": (KS, {"fade": True, "fade_margin_bps": 2.0}, "sayeed_r7"),
    # limits: pay penalties for flow / PnL (interval limit on expected fills, worst case only against max_risk)
    "ks_cap1": (KS, {"cap_frac": 1.0}, "sayeed_r7"),
    "ks_exp": (KS, {"limit_mode": "expected"}, "sayeed_r7"),
    "ks_exp_m15": (KS, {"limit_mode": "expected", "exp_mult": 1.5}, "sayeed_r7"),
    "ks_exp_cap1": (KS, {"limit_mode": "expected", "cap_frac": 1.0}, "sayeed_r7"),
}
SOURCES = ("book", "hedge_lim", "hedge_mkt", "close", "cust")
PARTS = ("units", "at_exec", "alpha4", "hold")
PATCH_DIR = ROOT / "out" / "sayeed_vs_kalp_variants"


def variant_path(name):
    if name not in PATCHES:
        return name
    src, reps = PATCHES[name]
    s = (ROOT / src).read_text(encoding="utf-8")
    for a, b in reps:
        assert s.count(a) == 1, (name, a)
        s = s.replace(a, b)
    PATCH_DIR.mkdir(parents=True, exist_ok=True)
    p = PATCH_DIR / f"{name}.py"
    if not p.exists() or p.read_text(encoding="utf-8") != s:
        p.write_text(s, encoding="utf-8")
    return str(p)


class Recorder:
    """Delegates every callback; logs each execution with the callback that sent it and the true fair at that moment."""

    def __init__(self, inner, K):
        self.d = inner; self.K = K
        self.src = None; self.fair = None; self.k = 0; self.lim_products = set()
        self.log = []                           # (k, source, product index, signed qty, price, fair at exec)

    def _mk(self, market):
        ft = market.get("_fair_true")
        if ft is not None:
            self.fair = ft
        self.k = int(market.get("interval_id", 0) or 0)

    def on_market(self, market, portfolio, exchange=None):
        self._mk(market); self.src = "book"
        return self.d.on_market(market, portfolio, exchange)

    def quote(self, orders, market, portfolio):
        self._mk(market)
        return self.d.quote(orders, market, portfolio)

    def hedge(self, market, portfolio):
        self._mk(market)
        out = self.d.hedge(market, portfolio)
        self.src = "close" if market.get("closing") else "hedge"
        self.lim_products = set()
        for t in out or []:
            if isinstance(t, dict) and t.get("limit_price") is not None:
                self.lim_products.add(t.get("product_id"))
            elif isinstance(t, (list, tuple)) and len(t) > 3 and t[3] is not None:
                self.lim_products.add(t[0])
        return out

    def on_customer_result(self, result):
        return self.d.on_customer_result(result)

    def on_ack(self, ack):
        try:
            for ex in (ack or {}).get("executions") or []:
                p = ex["product_id"]; i = self.K.idx[p]
                sg = 1.0 if ex["side"] == "BUY" else -1.0
                src = self.src
                if src == "hedge":
                    src = "hedge_lim" if p in self.lim_products else "hedge_mkt"
                self.log.append((self.k, src, i, sg * float(ex["quantity"]), float(ex["price"]), float(self.fair[p])))
        except Exception:
            pass
        return self.d.on_ack(ack) if hasattr(self.d, "on_ack") else None


def attribute(K, S, rec, fills, res, row_of):
    """rec: Recorder log; fills: engine fills (k, i, signed q, price, fair at match)."""
    srow = min(TICKS * S.n_int + S.close_ticks - 1 + TICKS * S.settle_delay, S.rows - 1)
    settle = K.W @ S.fair[srow, K.indep]
    out = {s: dict.fromkeys(PARTS, 0.0) for s in SOURCES}

    def add(src, row, i, q, px, f0):
        f4 = S.fair[min(row + TICKS * 4, S.rows - 1), i]
        o = out[src]
        o["units"] += abs(q); o["at_exec"] += q * (f0 - px); o["alpha4"] += q * (f4 - f0); o["hold"] += q * (settle[i] - f4)
    for k, src, i, q, px, f0 in rec.log:
        add(src, row_of(k, src), i, q, px, f0)
    for k, i, q, px, f0 in fills:
        add("cust", TICKS * (k - 1) + TICKS - 1, i, q, px, f0)
    pen = res["pen_int"] + res["pen_end"] + res["pen_mr"]
    tot = sum(o["at_exec"] + o["alpha4"] + o["hold"] for o in out.values()) - res["fees"] - pen
    return out, tot


def job(a):
    mode, seed, n_int, names, acc_mult = a[:5]
    perm = a[5] if len(a) > 5 else None
    K, Kt, H, roster = HO.setup()
    # the customers' TRUE accuracies; the bots keep `roster` as their prior. perm "reverse": the most accurate id gets the
    # least accurate value and so on (smart <-> dumb), the worst case for a prior taken from the history
    true_roster = roster
    if perm == "reverse":
        ids = sorted(roster, key=lambda c: roster[c])
        true_roster = {c: roster[d] for c, d in zip(ids, reversed(ids))}
    # acc_mult scales every customer's edge over 50 %: 1 = as in the history, 0.5 = half as informed, 0 = uninformed
    S = synth_session(Kt, n_int, seed, roster=true_roster, horizon=HO.HOR, rfq_max=K.rfq_max, event_informed=False,
                      acc_mult=acc_mult)
    types = R.customer_types(ROSTER_R7)

    def row_of(k, src):
        # book: row 0 of interval k; hedge trades: mid-interval (row 5) is the average; close: the first closing row
        r0 = TICKS * (k - 1)
        return {"book": r0, "hedge_lim": r0 + 5, "hedge_mkt": r0 + 5, "close": TICKS * S.n_int}[src]
    recs = {}
    bots = []
    for n in names:
        path, prm, ln = VARIANTS[n]
        d = load(ln, variant_path(path), roster) if not prm else _load_prm(ln, variant_path(path), roster, prm)
        recs[n] = Recorder(d, K)
        bots.append((n, recs[n]))
    bots += [(f"r{j}", R.load_dealer(CORES["r7"], {**prm, "roster": roster})) for j, prm in enumerate(CROWDS["mixed6"])]
    t0 = time.time()
    res = R.run_session(K, S, bots, field=R.Field("war", types, seed, 4.0), seed=seed, quote_every="last", horizon=HO.HOR,
                        order_mode="random", version_on_trade=True, record=True, cheat=True)
    out = {}
    for n in names:
        r = res[n]
        attr, tot = attribute(K, S, recs[n], r["fills"], r, row_of)
        tr = np.array([t[n] for t in r["trace"]])                     # position after each interval's match
        lim = np.minimum(K.imax_long, K.imax_short)
        out[n] = {"pnl": r["pnl"], "check": tot, "fees": r["fees"], "pen": r["pen_int"] + r["pen_end"] + r["pen_mr"],
                  "n_fill": r["n_fill"], "notional": r["notional"], "attr": attr,
                  "gross": float(np.mean(np.abs(tr) @ S.fair[0])),     # mean gross exposure (at session-start prices)
                  "lim_use": float(np.mean(np.abs(tr) / lim[None, :])),
                  "crowd": float(np.mean([res[f"r{j}"]["pnl"] for j in range(6)]))}
    return mode, seed, out, time.time() - t0


def _load_prm(ln, path, roster, prm):
    if ln == "sayeed_r7":
        d = R.load_dealer(path, prm)
        g = type(d).__init__.__globals__
        g["ROSTER"].clear(); g["ROSTER"].update(roster)
        return d
    return R.load_dealer(path, {**prm, "roster": roster})


def report(path):
    data = json.load(open(path))
    for mode in ("solo", "shared"):
        rows = [d for d in data if d[0] == mode]
        if not rows:
            continue
        names = [nm for nm in VARIANTS if all(nm in d[2] for d in rows)] if mode == "solo" else list(rows[0][2])
        if mode == "solo":
            full = max(len(d[2]) for d in rows)
            rows = [d for d in rows if len(d[2]) == full]
            names = [nm for nm in VARIANTS if nm in rows[0][2]]
        n = len(rows)
        print(f"\n## {mode}: {n} sessions, " +("each variant alone in the mixed6 crowd" if mode == "solo"
                                                                 else "kalp_final and sayeed in the same sessions with the crowd"))
        g = lambda nm, f: np.array([f(d[2][nm]) for d in rows])
        base = g("kalp_final", lambda r: r["pnl"]) if "kalp_final" in names else None
        print("| bot | PnL (se) | vs kalp_final (se) | fills | notional | gross exposure | limit use | crowd PnL | check |")
        print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for nm in names:
            p = g(nm, lambda r: r["pnl"]); se = p.std(ddof=1) / np.sqrt(n)
            dd = p - base if base is not None else p * 0
            print(f"| {nm} | {p.mean() / 1e3:.1f}k ({se / 1e3:.1f}k) | {dd.mean() / 1e3:+.1f}k ({dd.std(ddof=1) / np.sqrt(n) / 1e3:.1f}k) | "
                  f"{g(nm, lambda r: r['n_fill']).mean():,.0f} | {g(nm, lambda r: r['notional']).mean() / 1e6:.2f}M | "
                  f"{g(nm, lambda r: r['gross']).mean() / 1e6:.2f}M | {g(nm, lambda r: r['lim_use']).mean():.0%} | "
                  f"{g(nm, lambda r: r['crowd']).mean() / 1e3:.1f}k | {np.abs(g(nm, lambda r: r['check'] - r['pnl'])).max():.0f} |")
        print("\nAttribution per session (k): units traded, impact/edge at execution, move over the 4-interval horizon, "
              "holding beyond it; fees and penalties")
        print("| bot | source | units | at exec | alpha 4 int | hold | net |")
        print("|---|---|---:|---:|---:|---:|---:|")
        for nm in names:
            for s in SOURCES:
                v = {pt: g(nm, lambda r: r["attr"][s][pt]).mean() for pt in PARTS}
                if v["units"] == 0:
                    continue
                net = v["at_exec"] + v["alpha4"] + v["hold"]
                print(f"| {nm} | {s} | {v['units']:,.0f} | {v['at_exec'] / 1e3:.1f} | {v['alpha4'] / 1e3:.1f} | "
                      f"{v['hold'] / 1e3:.1f} | {net / 1e3:.1f} |")
            print(f"| {nm} | fees / penalties | | {-g(nm, lambda r: r['fees']).mean() / 1e3:.1f} | | | "
                  f"{-g(nm, lambda r: r['pen']).mean() / 1e3:.1f} |")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", type=int, default=30); ap.add_argument("--intervals", type=int, default=400)
    ap.add_argument("--seed", type=int, default=81000); ap.add_argument("--workers", type=int, default=11)
    ap.add_argument("--only", default=",".join(VARIANTS)); ap.add_argument("--shared", type=int, default=1)
    ap.add_argument("--out"); ap.add_argument("--report")
    ap.add_argument("--acc-mult", type=float, default=1.0, help="customers' informedness (0 = uninformed)")
    ap.add_argument("--cust-perm", default=None, help="'reverse': customers' true accuracies reversed vs the bots' prior")
    a = ap.parse_args()
    if a.report:
        report(a.report); sys.exit()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    names = a.only.split(",")
    for n in names:
        variant_path(VARIANTS[n][0])             # write the patched files once, before the workers start
    jobs = [("solo", a.seed + s, a.intervals, [n], a.acc_mult, a.cust_perm) for s in range(a.sessions) for n in names]
    if a.shared:
        jobs += [("shared", a.seed + s, a.intervals, ["kalp_final", "sayeed"], a.acc_mult) for s in range(a.sessions)]
    out = []
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        for i, r in enumerate(ex.map(job, jobs)):
            # solo rows of the same seed are merged so the report can pair them
            out.append(r)
            print(f"job {i + 1}/{len(jobs)} ({r[3]:.0f}s, elapsed {time.time() - t0:.0f}s)", flush=True)
            if (i + 1) % 10 == 0 or i + 1 == len(jobs):
                merged = {}
                for mode, seed, res, _ in out:
                    merged.setdefault((mode, seed), {}).update(res)
                json.dump([[m, s, r] for (m, s), r in merged.items()], open(a.out, "w"))
    report(a.out)
