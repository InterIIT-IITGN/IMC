"""Price paths and customer RFQs for the fast simulator.

Prices (T x n arrays, one row per price version, 10 per interval):
    replay_prices(K, X, start, T)      a window of the history (rows held at the end, as the organisers' ReplayPrices)
    SynthPrices(K, params).path(T, rng) base random walks; formula = one-level rule on the other exchange prices
                                       + own AR(1) noise (this reproduces the gap sd growing with depth)
Customers (dict of arrays per interval):
    history_rfqs(rfq, start_interval, n_intervals)   the kit's RFQ history in step with replayed prices
    SynthRFQs(K, params).draw(path, n_intervals, rng) uniform products, 12 ids, sizes 2/4/10; smart / dumb ids pick
                                       their side from the next `horizon` ticks of the product's price with prob p(size)

fit(K, X, rfq, rows) estimates every parameter from history rows [rows[0], rows[1]) (train split by default).
"""
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TICKS = 10
# R5: from round5/EDA.md section 6 (not given by the organisers); R4: given in r4/r4_participant.py
TYPES = {"r5": {"TC8R": "smart", "BL2Y": "smart", "PG1H": "smart", "YK3S": "dumb", "VN9G": "dumb", "MW1V": "dumb"},
         "r4": {"AU3P": "smart", "WX2F": "smart", "ZE1K": "smart", "CJ4N": "dumb", "DQ2W": "dumb", "RT3B": "dumb"}}


def replay_prices(K, X, start, T):
    idx = np.minimum(np.arange(start, start + T), len(X) - 1)
    return X[idx]


def history_rfqs(rfq, start_interval, n_intervals):
    """{session interval (1-based): (customer[], product[], side[], qty[])}; session interval i = history i + start."""
    out = {}
    iv = rfq["interval"]
    for i in range(1, n_intervals + 1):
        m = iv == i + start_interval
        out[i] = (rfq["customer"][m], rfq["product"][m], rfq["side"][m], rfq["qty"][m])
    return out


def one_level_noise(K, X):
    """e = exchange price - one-level rule on the other exchange prices (rand at midpoint), formula products only."""
    mid = K.own_rand @ K.rand_mid
    return X - (X @ K.L.T + K.c1 + mid)


def fit(K, X, rfq, rows=(0, 1800), horizon=20, types=None):
    a, b = rows
    Y = X[a:b]
    d = np.diff(Y[:, K.base], axis=0)
    e = one_level_noise(K, Y)[:, K.formula]
    phi = np.array([np.corrcoef(e[1:, j], e[:-1, j])[0, 1] for j in range(e.shape[1])])
    phi = np.clip(phi, 0, 0.995)
    innov = (e[1:] - phi * e[:-1]).std(0)
    p = {"kit": K.name, "rows": [a, b], "base_sd": d.std(0).tolist(), "phi": phi.tolist(), "innov": innov.tolist(),
         "start": X[a].tolist(), "horizon": horizon}
    # customer informativeness: P(customer side == sign of the product's price move over `horizon` ticks), by id and size
    iv, prod, side, qty, cust = rfq["interval"], rfq["product"], rfq["side"], rfq["qty"], rfq["customer"]
    row = (iv - 1) * TICKS + TICKS - 1          # matching happens on the interval's last price
    ok = (row >= a) & (row + horizon < b)
    mv = X[row[ok] + horizon, prod[ok]] - X[row[ok], prod[ok]]
    hit = (np.sign(mv) == side[ok]).astype(float)
    types = types or TYPES.get(K.name, {})
    group = np.array([types.get(c, "normal") for c in cust[ok]])
    gacc = {g: {str(s): float(hit[(group == g) & (qty[ok] == s)].mean()) if ((group == g) & (qty[ok] == s)).any() else 0.5
                for s in (2, 4, 10)} for g in ("smart", "dumb", "normal")}
    gacc["normal"] = {"2": 0.5, "4": 0.5, "10": 0.5}     # normal customers carry no information by definition
    acc = {c: gacc[types.get(c, "normal")] for c in np.unique(cust)}
    p["accuracy"] = acc
    p["group_accuracy"] = gacc
    p["types"] = {c: types.get(c, "normal") for c in np.unique(cust)}
    p["customers"] = sorted(acc)
    p["rfqs_per_interval"] = int(round(len(iv) / iv.max()))
    return p


class SynthPrices:
    def __init__(self, K, params):
        self.K = K
        self.base_sd = np.array(params["base_sd"]); self.phi = np.array(params["phi"]); self.innov = np.array(params["innov"])
        self.start = np.array(params["start"])
        self.mid = K.own_rand @ K.rand_mid

    def path(self, T, rng, gap_mult=1.0, vol_mult=1.0, start=None):
        K = self.K
        X = np.zeros((T, K.n))
        s = self.start if start is None else start
        steps = rng.standard_normal((T - 1, len(K.base))) * self.base_sd * vol_mult
        X[0, K.base] = s[K.base]
        X[1:, K.base] = s[K.base] + np.cumsum(steps, axis=0)
        # keep base prices positive (reflect at 20% of start, never reached in practice)
        X[:, K.base] = np.maximum(X[:, K.base], 0.2 * s[K.base])
        nf = len(K.formula)
        sd0 = self.innov / np.sqrt(np.maximum(1e-6, 1 - self.phi ** 2))
        e = np.zeros((T, nf)); e[0] = rng.standard_normal(nf) * sd0 * gap_mult
        z = rng.standard_normal((T, nf)) * self.innov * gap_mult
        for t in range(1, T):
            e[t] = self.phi * e[t - 1] + z[t]
        E = np.zeros((T, K.n)); E[:, K.formula] = e
        for i in K.order:   # file order: legs first
            X[:, i] = X @ K.L[i] + K.c1[i] + self.mid[i] + E[:, i]
        return X


class SynthRFQs:
    """Synthetic customers: same ids as the history, informativeness from the fit (or overridden by `strength`)."""
    def __init__(self, K, params, strength=1.0, per_interval=None):
        self.K = K
        self.ids = np.array(params["customers"])
        self.acc = params["accuracy"]
        self.h = int(params["horizon"])
        self.per = int(per_interval or params["rfqs_per_interval"])
        self.strength = strength

    def draw(self, X, n_intervals, rng):
        K = self.K; out = {}
        acc = {c: {int(s): 0.5 + self.strength * (v - 0.5) for s, v in d.items()} for c, d in self.acc.items()}
        for i in range(1, n_intervals + 1):
            k = self.per
            cust = self.ids[rng.integers(0, len(self.ids), k)]
            prod = rng.integers(0, K.n, k)
            qty = np.array([2.0, 4.0, 10.0])[rng.integers(0, 3, k)]
            row = min(len(X) - 1, i * TICKS - 1)
            fut = X[min(len(X) - 1, row + self.h), prod] - X[row, prod]
            p = np.array([acc[c][int(q)] for c, q in zip(cust, qty)])
            informed = rng.random(k) < p
            side = np.where(informed, np.sign(fut), -np.sign(fut))
            side[side == 0] = 1
            out[i] = (cust, prod, side.astype(int), qty)
        return out


def save(p, path):
    Path(path).write_text(json.dumps(p))


def load(path):
    return json.loads(Path(path).read_text())


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(HERE.parents[1]))
    from round5.sim.kit import load_kit, load_history
    for name in ("r5", "r4"):
        K = load_kit(name); X, q = load_history(name)
        p = fit(K, X, q)
        save(p, HERE / f"synth_{name}.json")
        acc = p["accuracy"]
        print(name, "phi median %.3f innov median %.3f" % (np.median(p["phi"]), np.median(p["innov"])))
        for c in sorted(acc, key=lambda c: -acc[c]["10"]):
            print("  ", c, {s: round(v, 3) for s, v in acc[c].items()})
        # check: synthetic resolved-gap sd vs history
        P = SynthPrices(K, p).path(1800, np.random.default_rng(1))
        g_s = (P - K.fair(P))[:, K.formula].std(0); g_h = (X[:1800] - K.fair(X[:1800]))[:, K.formula].std(0)
        print("   resolved gap sd synth/history median ratio %.2f (by depth: %s)" % (
            np.median(g_s / g_h), {int(d): round(float(np.median((g_s / g_h)[K.depth[K.formula] == d])), 2)
                                    for d in np.unique(K.depth[K.formula])}))
