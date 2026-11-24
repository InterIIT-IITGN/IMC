"""Estimate the LIVE impact half-life multiplier m (live half-life = m x kit PRODUCT_SPECS impact_half_life) from the R7 live logs.

    python round8/analysis/live/hl_estimate.py --round r7 --sessions 1,2,3 [--zip /live/r7/sessions.zip]

Identification (fair moves cancel):
  - A formula product's FAIR price is exactly its settlement formula of the independent legs' fair prices (no constants in R7).
  - Screen = fair x e^(own impact). Trades on a leg move formula products only by `damping` x sensitivity (and that move is
    seen in the formula product's own screen), so
        g_p = log S_p - log(sum_j W_pj S_j)  ~=  I_p - sum_j w_pj I_j  (+ a small formula gap),   w_pj = W_pj S_j / sum W S.
    Information / alpha moves the legs' fair prices and the formula's fair price together, so it cancels out of g.
  - Impact jumps are observed exactly: at impact-only price versions (no clock move) every product's log price change is
    impact. Each jump then decays with a random half-life, lognormal around m x kit_hl (sigma 0.4), as in rfq/engine.py.
  - For a grid of m, rebuild every product's impact I(t) from the observed jumps and score how well the predicted g matches
    the observed g at clock versions: residual variance of the change of (g_obs - g_pred) over 1 and 5 ticks, pooled over
    formula products. The true m minimises it.
"""
import argparse
import importlib
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

GRID = [0.3, 0.4, 0.5, 0.55, 0.6, 0.65, 0.7, 0.8, 0.9, 1.0, 1.2, 1.5]
SIGMA = 0.4
TICK = 0.5


def kit(rn):
    ex = importlib.import_module(f"{rn}.{rn}_exchange")
    from round6.sim import kit6
    K = kit6.load_kit(rn) if hasattr(kit6, "load_kit") else None
    return ex, K


def formula_matrix(rn, products):
    """W[p, j]: units of independent leg j in product p (formulas of formulas expanded), from the settlement rules csv."""
    import csv, re
    rules = {r["product"]: r["settlement"] for r in csv.DictReader(open(ROOT / rn / f"{rn}_settlement_rules.csv"))}
    idx = {p: i for i, p in enumerate(products)}
    memo = {}

    def expand(p):
        if p in memo:
            return memo[p]
        rule = rules[p].strip()
        if rule.upper().startswith("LAST") or rule == "" or rule.upper() == "LAST_PRICE":
            out = {p: 1.0}
        else:
            out = {}
            expr = rule.replace(" ", "")
            terms = re.findall(r"([+-]?[^+-]+)", expr)
            for t in terms:
                m = re.fullmatch(r"([+-]?)(?:([\d.]+)\*)?([A-Z]\d{3})", t)
                if not m:
                    raise ValueError(f"cannot parse term {t!r} of {p}: {rule}")
                sgn = -1.0 if m.group(1) == "-" else 1.0
                c = float(m.group(2)) if m.group(2) else 1.0
                for q, w in expand(m.group(3)).items():
                    out[q] = out.get(q, 0.0) + sgn * c * w
        memo[p] = out
        return out
    legs = [p for p in products if rules[p].strip().upper().startswith("LAST")]
    L = {p: i for i, p in enumerate(legs)}
    W = np.zeros((len(products), len(legs)))
    for p in products:
        for q, w in expand(p).items():
            W[idx[p], L[q]] = w
    return W, legs, rules


def kernel_nodes(n=7):
    """Gauss-Hermite nodes for a lognormal half-life with mean 1 (sigma 0.4): hl = exp(s z - s^2/2)."""
    z, w = np.polynomial.hermite_e.hermegauss(n)
    w = w / w.sum()
    return np.exp(SIGMA * z - SIGMA ** 2 / 2), w


def session(z, s, products, kit_hl, W, leg_idx, form_idx, grid):
    px = pd.read_csv(z.open(f"sessions/session_{s}/exchange_prices.csv"))
    tr = pd.read_csv(z.open(f"sessions/session_{s}/trades.csv"), usecols=["time_utc", "price_version", "counterparty"])
    tr = tr[tr.counterparty == "exchange"]
    P = px[products].to_numpy(float)
    ver = px.price_version.to_numpy()
    lp = np.log(P)
    d = np.diff(lp, axis=0)
    nch = (np.abs(d) > 1e-12).sum(1)
    clock = np.r_[True, nch > 250]                      # row 0 is the first published snapshot
    # wall time of every version: clock rows are 0.5 s apart; impact rows at their trades' time
    ci = np.cumsum(clock) - 1
    tt = tr.assign(t=pd.to_datetime(tr.time_utc).astype("int64") / 1e9).groupby("price_version").t.median()
    tv = pd.Series(ver).map(tt).to_numpy()
    imp = ~clock
    ok = imp & np.isfinite(tv)
    t0 = np.nanmin(tv[ok] - TICK * ci[ok]) if ok.any() else 0.0
    t = np.where(ok, tv - t0, TICK * ci)
    t = np.maximum.accumulate(np.where(np.isfinite(t), t, TICK * ci))
    nodes, wq = kernel_nodes()
    G = np.asarray(grid)
    # decay rate per (m, node, product): I <- I * 2^(-dt / (m * node * kit_hl))
    hl = G[:, None, None] * nodes[None, :, None] * kit_hl[None, None, :]
    I = np.zeros_like(hl)
    Ihat = np.zeros((len(G), clock.sum(), len(products)))
    touched = np.zeros((clock.sum(), len(products)), bool)   # product had an impact jump since the previous clock row
    k = 0
    J = np.vstack([np.zeros(len(products)), d])            # observed jump at each row (impact rows only)
    tprev = t[0]
    jf = np.zeros(len(products), bool)
    for r in range(len(lp)):
        dt = t[r] - tprev
        if dt > 0:
            I *= np.power(2.0, -dt / hl)
        tprev = t[r]
        if imp[r]:
            I += J[r][None, None, :]
            jf |= np.abs(J[r]) > 1e-12
        if clock[r]:
            Ihat[:, k, :] = (I * wq[None, :, None]).sum(1)
            touched[k] = jf; jf = np.zeros(len(products), bool)
            k += 1
    S = P[clock]
    legS = S[:, leg_idx]
    Wf = W[form_idx]                                        # formula products x legs
    num = legS[:, None, :] * Wf[None, :, :]                 # (ticks, formulas, legs)
    den = num.sum(2)
    wts = num / den[:, :, None]
    g = np.log(S[:, form_idx]) - np.log(den)               # observed gap
    out = {}
    for a, m in enumerate(G):
        pred = Ihat[a][:, form_idx] - (wts * Ihat[a][:, None, leg_idx]).sum(2)
        r = g - pred
        res = {}
        for L in (1, 5, 10, 20):
            dr = r[L:] - r[:-L]
            res[L] = float(np.nanmean(dr ** 2))
        out[float(m)] = res
    # no-model baseline: variance of changes of the observed gap itself
    base = {L: float(np.nanmean((g[L:] - g[:-L]) ** 2)) for L in (1, 5, 10, 20)}
    # QUIET windows: no impact jump in the formula product or any of its legs in (t, t+L], and a large gap at t (>= 15 bps):
    # the change of g there is impact decay only (fair moves cancel; the small formula gap is << 15 bps)
    legmask = Wf != 0                                        # formulas x legs
    tf = touched[:, form_idx] | (touched[:, leg_idx].astype(float) @ legmask.T.astype(float) > 0)
    quiet = {}
    for L in (2, 4, 6, 8):
        busy = np.zeros((len(g) - L, len(form_idx)), bool)
        for h in range(1, L + 1):
            busy |= tf[h:len(g) - L + h]
        sel = (~busy) & (np.abs(g[:-L]) >= 15e-4)
        dg = (g[L:] - g[:-L])[sel]
        q = {"n": int(sel.sum())}
        for a, m in enumerate(G):
            pred = Ihat[a][:, form_idx] - (wts * Ihat[a][:, None, leg_idx]).sum(2)
            dp = (pred[L:] - pred[:-L])[sel]
            q[float(m)] = [float(((dg - dp) ** 2).sum()), float(dg.sum()), float(dp.sum())]
        quiet[L] = q
    out["_quiet"] = quiet
    return out, base, int(clock.sum()), int(imp.sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", default="r7")
    ap.add_argument("--sessions", default="1")
    ap.add_argument("--zip", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    rn = a.round
    ex = importlib.import_module(f"{rn}.{rn}_exchange")
    products = list(ex.PRODUCT_SPECS)
    kit_hl = np.array([float(ex.PRODUCT_SPECS[p]["impact_half_life"]) for p in products])
    W, legs, rules = formula_matrix(rn, products)
    leg_idx = np.array([products.index(p) for p in legs])
    form_idx = np.array([i for i, p in enumerate(products) if p not in legs])
    z = zipfile.ZipFile(a.zip or f"/live/{rn}/sessions.zip")
    allres = {}
    for s in [int(x) for x in a.sessions.split(",")]:
        res, base, nc, ni = session(z, s, products, kit_hl, W, leg_idx, form_idx, GRID)
        quiet = res.pop("_quiet")
        allres[s] = {"res": res, "base": base, "quiet": quiet}
        best = {L: min(res, key=lambda m: res[m][L]) for L in (1, 5, 10, 20)}
        qbest = {L: min(GRID, key=lambda m: quiet[L][float(m)][0]) for L in quiet}
        print(f"session {s}: clock {nc}, impact {ni}; best m all windows {best}; QUIET windows {qbest} "
              f"(n {[quiet[L]['n'] for L in quiet]})", flush=True)
    print("\npooled QUIET-window SSE relative to m=1.0 (lower is better), observed / predicted total change:")
    for L in (2, 4, 6, 8):
        tot = {m: sum(allres[s]["quiet"][L][float(m)][0] for s in allres) for m in GRID}
        n = sum(allres[s]["quiet"][L]["n"] for s in allres)
        dg = sum(allres[s]["quiet"][L][float(GRID[0])][1] for s in allres)
        line = "  ".join(f"{m}:{tot[m] / tot[1.0]:.3f}" for m in GRID)
        ratio = {m: dg / sum(allres[s]["quiet"][L][float(m)][2] for s in allres) for m in (0.5, 1.0)}
        print(f"  L={L} (n {n:,}): best m {min(tot, key=tot.get)} | {line} | obs/pred: m0.5 {ratio[0.5]:.2f}, m1.0 {ratio[1.0]:.2f}")
    if a.out:
        Path(a.out).write_text(json.dumps(allres, indent=1))


if __name__ == "__main__":
    main()
