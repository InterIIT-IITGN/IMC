"""Fit a quoting model for every R4 team from the organisers' R4 logs -> round5/sim/rivals_r4.json.

Model (per team j, per RFQ with features x = [1, lp, lp^2, ls, ph, ph^2]; lp = log(price) - 6.5, ls = log(qty / 4), ph = interval / 100):
    with prob pi_j(x) = logistic(x . eta_j) team j quotes THROUGH the exchange price, giving away z_j = exp(x . theta_j + sigma_j e) per
    unit (e ~ N(0, 1)); otherwise it quotes at or behind the exchange price (never wins: every R4 RFQ was won through the price).
The RFQ goes to the largest z. Likelihood of "winner w at giveaway z":  pi_w f_w(z) prod_{k != w} F_k(z),
    F_k(z) = 1 - pi_k + pi_k Phi((log z - mu_k) / sigma_k).
Fitted by L-BFGS with an analytic gradient on every R4 customer fill (21 sessions, 105k RFQs, 23 teams incl. 3089).

    python round5/sim/fit_rivals.py --fills PATH/cust.csv     (cust.csv from round5/analysis/r4_live/customer_fills.py)
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit, log_ndtr, ndtr

HERE = Path(__file__).resolve().parent
LOG_SQRT_2PI = 0.5 * np.log(2 * np.pi)


def features(price, qty, interval, n_int=100):
    lp = np.log(price) - 6.5
    ls = np.log(qty / 4.0)
    ph = interval / float(n_int)
    return np.stack([np.ones_like(lp), lp, lp * lp, ls, ph, ph * ph], 1)


def unpack(w, K, p):
    th = w[:K * p].reshape(K, p); et = w[K * p:2 * K * p].reshape(K, p); s = w[2 * K * p:]
    return th, et, s


def nll(w, X, lz, win, K, p, l2=1e-3):
    th, et, s = unpack(w, K, p)
    sig = np.exp(s)
    mu = X @ th.T                       # n x K
    pi = expit(X @ et.T)
    u = (lz[:, None] - mu) / sig        # n x K
    Phi = ndtr(u)
    phi = np.exp(-0.5 * u * u - LOG_SQRT_2PI)
    F = 1 - pi + pi * Phi
    F = np.maximum(F, 1e-300)
    n = len(lz)
    W = np.zeros((n, K), bool); W[np.arange(n), win] = True
    # winner term: log pi + log phi(u) - log sigma - lz ; others: log F
    lw = np.log(np.maximum(pi, 1e-300)) - 0.5 * u * u - LOG_SQRT_2PI - s[None, :]
    ll = np.where(W, lw, np.log(F)).sum()
    # gradients
    dmu = np.where(W, u / sig, -pi * phi / sig / F)
    ds = np.where(W, u * u - 1, -pi * phi * u / F)
    dpi_logit = np.where(W, 1 - pi, (Phi - 1) * pi * (1 - pi) / F)
    gth = dmu.T @ X; get = dpi_logit.T @ X; gs = ds.sum(0)
    g = np.concatenate([gth.ravel(), get.ravel(), gs])
    reg = l2 * (w ** 2).sum()
    return -(ll) / n + reg, -g / n + 2 * l2 * w


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fills", required=True)
    ap.add_argument("--out", default=str(HERE / "rivals_r4.json"))
    a = ap.parse_args()
    C = pd.read_csv(a.fills)
    C["z"] = C["sub"] if "sub" in C else -C["edge"]
    C = C[C.z > 0]
    teams = sorted(C.team.astype(str).unique())
    tix = {t: i for i, t in enumerate(teams)}
    X = features(C.reference_price.values, C.quantity.values, C.interval_id.values)
    lz = np.log(C.z.values)
    win = C.team.astype(str).map(tix).values
    K, p = len(teams), X.shape[1]
    # init: winners' own log z mean; pi from win share
    w0 = np.zeros(2 * K * p + K)
    th, et, s = unpack(w0, K, p)
    for j in range(K):
        m = win == j
        th[j, 0] = lz[m].mean() if m.any() else lz.mean() - 2
        et[j, 0] = np.log((m.mean() + 1e-3) * K / (1 - min(0.99, (m.mean() + 1e-3) * K)))
        s[j] = np.log(lz[m].std() + 0.3) if m.sum() > 2 else 0.0
    w0 = np.concatenate([th.ravel(), et.ravel(), s])
    r = minimize(nll, w0, args=(X, lz, win, K, p), jac=True, method="L-BFGS-B", options={"maxiter": 3000, "maxfun": 6000})
    print("converged:", r.success, r.message, "nll/RFQ %.4f" % r.fun, "iterations", r.nit)
    th, et, s = unpack(r.x, K, p)
    out = {"teams": teams, "features": "1, lp=log(price)-6.5, lp^2, ls=log(qty/4), ph=interval/100, ph^2",
           "theta": th.tolist(), "eta": et.tolist(), "log_sigma": s.tolist(), "n_rfq": int(len(lz)),
           "sessions": int(C.session.nunique())}
    Path(a.out).write_text(json.dumps(out))
    print("wrote", a.out)


if __name__ == "__main__":
    main()
