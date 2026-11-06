"""Round kit as numpy arrays: product specs, settlement rules resolved to base legs, settlement.

    K = load_kit("r5")          # or "r4"
    K.ids, K.n, K.base (indices of LAST_PRICE products), K.W (n x n_base), K.c, K.R (n x n_rand), K.rand_lo/hi
    K.settle(last_prices, draws) -> settlement prices (organisers' order: rules top to bottom, legs at their settled value)

Rules are parsed with the organisers' parser (rfq.settlement.parse_settlement). Each rule's rand(lo, hi) is one
uniform draw per session; a product that uses another product inherits that draw with its weight (R tracks each
draw separately, so P264 = P142 - P154 + c has P154's draw with weight -1).
"""
import csv
import importlib
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rfq.models import CONSTANT, LAST_PRICE, RANDOM  # noqa: E402
from rfq.settlement import parse_settlement  # noqa: E402


class Kit:
    def __init__(self, name):
        self.name = name
        folder = ROOT / name
        specs = importlib.import_module(f"{name}.{name}_exchange").PRODUCT_SPECS
        with open(folder / f"{name}_settlement_rules.csv", newline="", encoding="utf-8-sig") as f:
            rows = [r for r in csv.reader(f)][1:]
        self.rules_text = {r[0].strip(): r[1].strip() for r in rows if r and r[0].strip()}
        self.ids = list(specs)
        self.n = len(self.ids)
        self.idx = {p: i for i, p in enumerate(self.ids)}
        self.specs = specs
        g = lambda k, d=None: np.array([float(specs[p].get(k, d) if specs[p].get(k, d) is not None else np.inf)
                                        for p in self.ids])
        self.tick, self.lot, self.fee, self.pen = g("tick_size"), g("lot_size"), g("fee_per_unit"), g("breach_penalty_per_unit")
        self.end_long, self.end_short = g("max_long"), g("max_short")
        self.int_long, self.int_short = g("interval_max_long"), g("interval_max_short")
        self.rules = {p: parse_settlement(self.rules_text.get(p, LAST_PRICE)) for p in self.ids}
        self.base = np.array([i for i, p in enumerate(self.ids) if self.rules[p] == LAST_PRICE])
        self.formula = np.array([i for i, p in enumerate(self.ids) if self.rules[p] != LAST_PRICE])
        self.is_base = np.zeros(self.n, bool); self.is_base[self.base] = True
        self.order = [self.idx[p] for p in self.rules_text if p in self.idx and self.rules[p] != LAST_PRICE]
        self._resolve()
        self._depth()

    def _resolve(self):
        nb = len(self.base); bpos = {b: k for k, b in enumerate(self.base)}
        rand_owner = [i for i in self.order if RANDOM in self.rules[self.ids[i]]]
        rpos = {i: k for k, i in enumerate(rand_owner)}
        self.rand_lo = np.array([self.rules[self.ids[i]][RANDOM][0] for i in rand_owner], float)
        self.rand_hi = np.array([self.rules[self.ids[i]][RANDOM][1] for i in rand_owner], float)
        W = np.zeros((self.n, nb)); c = np.zeros(self.n); R = np.zeros((self.n, len(rand_owner)))
        for b in self.base:
            W[b, bpos[b]] = 1.0
        # one level: L[i, j] weight of product j in rule i (formula products only)
        L = np.zeros((self.n, self.n)); c1 = np.zeros(self.n); own = np.zeros((self.n, len(rand_owner)))
        for i in self.order:
            rule = self.rules[self.ids[i]]
            for k, w in rule.items():
                if k == CONSTANT:
                    c1[i] += w
                elif k == RANDOM:
                    own[i, rpos[i]] = 1.0
                else:
                    L[i, self.idx[k]] += w
        for i in self.order:  # file order: legs are resolved before use
            W[i] = L[i] @ W
            c[i] = c1[i] + L[i] @ c
            R[i] = own[i] + L[i] @ R
        self.L, self.c1, self.own_rand = L, c1, own
        self.W, self.R = W, R
        self.rand_mid = (self.rand_lo + self.rand_hi) / 2
        self.rand_sd = (self.rand_hi - self.rand_lo) / np.sqrt(12)
        self.c = c                                  # constant without rand
        self.c_mid = c + R @ self.rand_mid          # constant with every rand at its midpoint
        self.settle_sd = np.sqrt((R ** 2) @ (self.rand_sd ** 2))   # settlement sd per unit from rand draws

    def _depth(self):
        d = np.zeros(self.n, int)
        for i in self.order:
            legs = np.nonzero(self.L[i])[0]
            d[i] = 1 + (d[legs].max() if len(legs) else 0)
        self.depth = d

    def fair(self, prices, mid=True):
        """Resolved formula on the base prices (rand at midpoint by default). prices: (..., n)."""
        return prices[..., self.base] @ self.W.T + (self.c_mid if mid else self.c)

    def draw(self, rng):
        return rng.uniform(self.rand_lo, self.rand_hi) if len(self.rand_lo) else np.zeros(0)

    def settle(self, last, draws):
        """Settlement prices from the last exchange prices and the session's rand draws."""
        return last[self.base] @ self.W.T + self.c + self.R @ draws if len(draws) else last[self.base] @ self.W.T + self.c

    def limits(self, closing):
        return (self.end_long, self.end_short) if closing else (self.int_long, self.int_short)


@lru_cache(maxsize=4)
def load_kit(name="r5"):
    return Kit(name)


@lru_cache(maxsize=4)
def load_history(name="r5"):
    """(prices T x n in kit order, rfq records as dict of arrays) from the kit's history files."""
    K = load_kit(name)
    folder = ROOT / name
    with open(folder / f"{name}_data.csv", newline="") as f:
        r = csv.reader(f); head = next(r); rows = [list(map(float, x)) for x in r]
    A = np.array(rows); cols = {h: j for j, h in enumerate(head)}
    X = A[:, [cols[p] for p in K.ids]]
    with open(folder / f"{name}_rfqs.csv", newline="") as f:
        q = list(csv.DictReader(f))
    rfq = {"interval": np.array([int(x["interval_id"]) for x in q]),
           "customer": np.array([x["customer_id"] for x in q]),
           "product": np.array([K.idx[x["product_id"]] for x in q]),
           "side": np.array([1 if x["side"] == "BUY" else -1 for x in q]),   # customer side
           "qty": np.array([float(x["quantity"]) for x in q])}
    return X, rfq


if __name__ == "__main__":
    for name in ("r4", "r5"):
        K = load_kit(name); X, q = load_history(name)
        gap = X[:, K.formula] - K.fair(X)[:, K.formula]
        print(name, "products", K.n, "base", len(K.base), "rands", len(K.rand_lo), "max depth", K.depth.max(),
              "| history", X.shape, "rfqs", len(q["qty"]), "| median |gap mean|", np.round(np.median(np.abs(gap.mean(0))), 3),
              "median gap sd", np.round(np.median(gap.std(0)), 3), "| max settle sd", np.round(K.settle_sd.max(), 1))
