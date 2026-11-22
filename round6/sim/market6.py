"""Round 6 market inputs for the fast engine: fair price paths, price events and customer RFQs.

A session needs `rows` fair-price rows (10 per interval) covering trading, the closing window and the settlement delay,
plus the customer horizon look-ahead. Everything here is FAIR (unimpacted) price; the engine adds dealers' impact.

Sources
  synth   : independent legs are Gaussian log random walks with the history's per-product vol (x vol_mult); formula
            products = direct formula x exp(AR(1) gap) fitted on the history; announced price events; RFQs drawn
            from the roster with accuracy x on the sign of the fair move over `horizon` intervals.
  replay  : the history's fair prices (r6_data.csv) and the history's RFQs (real sides), one 300-interval path.
"""
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TICKS = 10

# Accuracy x per customer id, estimated from r6_rfqs.csv (agreement of side with the 5-interval fair move,
# round6/analysis/eda_horizon.py). Rounded; se ~0.008.
ROSTER_R6 = {"UU9Y": 0.560, "FR3J": 0.556, "CJ2K": 0.537, "AC8U": 0.510, "QH3B": 0.508, "VZ2N": 0.510,
             "SV6O": 0.495, "WC8J": 0.498, "ZB2X": 0.497, "CE3M": 0.434, "TJ3G": 0.435, "TN8B": 0.452}
# R7: agreement with the 4-interval fair move (round7/analysis/compare_r6_r7.py customers; se ~0.0085)
ROSTER_R7 = {"VE4H": 0.561, "XC0Y": 0.541, "YW1W": 0.536, "UA9J": 0.519, "FO6W": 0.504, "OY0D": 0.501,
             "TC6O": 0.494, "UK4Z": 0.494, "LG9T": 0.492, "GN9K": 0.457, "VS9Y": 0.446, "GW3U": 0.435}
# R8: agreement with the 6-interval fair move, ALL 300 intervals (testing generator only; the bots embed the train-half
# estimate, round8/port_r8.py). round8/analysis/horizon_check.py
ROSTER_R8 = {"EL5P": 0.568, "WL2X": 0.567, "HL4I": 0.556, "XA9V": 0.510, "KY0S": 0.509, "VC9Y": 0.507, "MF4H": 0.498,
             "QN1N": 0.496, "MM8M": 0.490, "WC5L": 0.454, "FI8G": 0.441, "MH8G": 0.441}
ROSTERS = {"r6": ROSTER_R6, "r7": ROSTER_R7, "r8": ROSTER_R8}


class Session:
    """fair: rows x n fair prices; events: announced list; orders: list per interval (1-based) of order dicts."""
    pass


def _formula_fill(K, L_indep, gaps):
    """Fair prices of all products from independent log prices (rows x 50) and formula log gaps (rows x n)."""
    rows = L_indep.shape[0]
    P = np.zeros((rows, len(K.products)))
    P[:, K.indep] = np.exp(L_indep)
    for i in K.order:
        if K.indep[i]:
            continue
        legs = np.nonzero(K.D[i])[0]
        P[:, i] = (P[:, legs] @ K.D[i, legs]) * np.exp(gaps[:, i])
    return P


def make_events(K, n_int, rng, n_events=10, window=3, mean_pct=(0.5, 1.5), earliest=3, size_dist="exp"):
    """Announced events on independent products: window [first, last], landing interval uniform in it,
    direction 50/50, |x| random with mean mean_abs_pct percent."""
    ev = []
    indep = K.indep_ids
    for _ in range(n_events):
        p = indep[rng.integers(len(indep))]
        first = int(rng.integers(earliest, max(earliest + 1, n_int - window)))
        last = min(n_int, first + window - 1)
        mean_abs = float(rng.uniform(*mean_pct))
        land = int(rng.integers(first, last + 1))
        if size_dist == "exp":
            size = rng.exponential(mean_abs)
        elif size_dist == "fixed":
            size = mean_abs
        else:  # half-normal with that mean
            size = abs(rng.normal()) * mean_abs * np.sqrt(np.pi / 2)
        x = size * (1 if rng.random() < 0.5 else -1)
        ev.append({"public": {"product_id": p, "first_interval": first, "last_interval": last, "mean_abs_pct": round(mean_abs, 3)},
                   "interval": land, "x": float(x)})
    return ev


def synth_session(K, n_int, seed, vol_mult=1.0, roster=None, horizon=None, rfq_max=None, rfq_mode="uniform",
                  events=None, n_events=10, event_mean=(0.5, 1.5), event_size="exp", limit_bps=(3.0, 25.0),
                  close_ticks=4, settle_delay=1, gap_mult=1.0, acc_mult=1.0, level_sd=0.25, event_informed=True,
                  event_window=3):
    """event_informed: customers' sides follow the fair move INCLUDING event jumps (True) or the move without them."""
    name = getattr(K, "name", "r6")
    fit = json.loads((HERE / f"synth_{name}.json").read_text())
    rng = np.random.default_rng(seed)
    roster = roster or ROSTERS.get(name, ROSTER_R6)
    horizon = int(horizon or getattr(K, "horizon", 5))
    rfq_max = int(rfq_max or getattr(K, "rfq_max", 300))
    rows = TICKS * (n_int + horizon + settle_delay + 2) + close_ticks
    vol = np.array(fit["vol"])[K.indep] * vol_mult
    p0 = np.array(fit["p0"])[K.indep] * np.exp(rng.normal(0, level_sd, K.indep.sum()))
    inc = rng.normal(0, 1, (rows, len(vol))) * vol
    inc[0] = 0
    L = np.log(p0) + np.cumsum(inc, axis=0)
    ev = make_events(K, n_int, rng, n_events, window=int(event_window), mean_pct=event_mean, size_dist=event_size) if events is None else events
    L_noev = L.copy() if not event_informed else None
    for e in ev:
        j = K.iidx[e["public"]["product_id"]]
        r0 = TICKS * (e["interval"] - 1)
        L[r0:, j] += np.log1p(e["x"] / 100.0)
    phi = np.array(fit["phi"]); gsd = np.array(fit["gap_sd"]) * gap_mult
    gaps = np.zeros((rows, len(K.products)))
    eps = rng.normal(0, 1, (rows, len(K.products))) * gsd * np.sqrt(np.maximum(1 - phi ** 2, 1e-9))
    gaps[0] = rng.normal(0, 1, len(K.products)) * gsd
    for r in range(1, rows):
        gaps[r] = phi * gaps[r - 1] + eps[r]
    gaps[:, K.indep] = 0
    P = _formula_fill(K, L, gaps)
    P_sig = P if event_informed else _formula_fill(K, L_noev, gaps)
    S = Session()
    S.fair = P; S.events = ev; S.n_int = n_int; S.rows = rows; S.close_ticks = close_ticks; S.settle_delay = settle_delay
    ids = list(roster)
    acc = np.array([0.5 + (roster[c] - 0.5) * acc_mult for c in ids])
    S.orders = {}
    n = len(K.products)
    for k in range(1, n_int + 1):
        if rfq_mode == "uniform":
            m = int(rng.integers(0, rfq_max + 1))
        elif rfq_mode == "max":
            m = rfq_max
        elif rfq_mode == "zero":
            m = 0
        else:
            m = int(rfq_mode)
        r0 = TICKS * (k - 1)
        if m == 0:
            S.orders[k] = []
            continue
        cust = rng.integers(len(ids), size=m); prod = rng.integers(n, size=m)
        qty = np.array([2, 4, 10])[rng.integers(3, size=m)]
        move = np.sign(P_sig[r0 + TICKS * horizon, prod] - P_sig[r0, prod])
        move[move == 0] = 1
        right = rng.random(m) < acc[cust]
        side = np.where(right, move, -move)
        lim = rng.uniform(*limit_bps, size=m)
        S.orders[k] = [{"order_id": f"r{k}-{i + 1}", "customer_id": ids[cust[i]], "product_id": K.products[prod[i]],
                        "side": "BUY" if side[i] > 0 else "SELL", "quantity": float(qty[i]), "interval_id": k,
                        "limit_bps": float(lim[i])} for i in range(m)]
    return S


def replay_session(K, H, n_int=289, seed=0, limit_bps=(3.0, 25.0), close_ticks=4, settle_delay=1, events=None):
    """The history's fair path and RFQs. 3,001 rows = 300 intervals; n_int <= 289 leaves room for closing + delay."""
    rng = np.random.default_rng(seed)
    S = Session()
    S.fair = H.P.copy(); S.events = events or []; S.n_int = n_int; S.rows = len(H.P)
    S.close_ticks = close_ticks; S.settle_delay = settle_delay
    S.orders = {k: [] for k in range(1, n_int + 1)}
    for row in H.rfqs.itertuples(index=False):
        if row.interval_id <= n_int:
            S.orders[row.interval_id].append({"order_id": row.order_id, "customer_id": row.customer_id,
                                              "product_id": row.product_id, "side": row.side,
                                              "quantity": float(row.quantity), "interval_id": int(row.interval_id),
                                              "limit_bps": float(rng.uniform(*limit_bps))})
    for e in S.events:
        j = K.idx[e["public"]["product_id"]]
        r0 = TICKS * (e["interval"] - 1)
        S.fair[r0:, j] *= 1 + e["x"] / 100.0
    return S
