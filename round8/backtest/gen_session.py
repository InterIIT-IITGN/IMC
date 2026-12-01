"""Live-like Round 8 session files in the kit's format (data.csv, rfqs.csv), for the kit's own exchange to replay.

    python -m round8.backtest.gen_session --seed 7 --out OUT [--intervals 400] [--hidden '{"HORIZON_INTERVALS": 5}']

The live exchange generates every session afresh; the kit only replays its history. So this writes one fresh session per seed,
fitted on the published history (r8/r8_data.csv), and the kit's ReplayPrices / ReplayCustomers play it, unchanged:

  prices     independent legs: Gaussian log random walks, per-product row (0.5 s) vol from the history, no drift
             (EDA: kurtosis 3, lag-1 ~ 0, no cross-correlation). Opening levels: one random row of the history (keeps
             its cross-section of levels). Formula products: their formula on the direct legs times exp(gap), gap an
             AR(1) per product fitted on the history (mean |gap| ~1.8 bps). These rows are the FAIR path; dealer impact
             and price events are the kit's overlay on top, as in the live price model.
  customers  RFQs per interval uniform 0..MAX_RFQS_PER_INTERVAL, customer, product and size (2/4/10) uniform; side =
             the sign of the product's own fair move over HORIZON_INTERVALS (from the interval's first row) with
             probability ROSTER[customer], else the opposite (pure sign model). Price events are applied later by the
             kit's PriceEvents, so customers do not foresee them (R6 live finding). Limits: the kit's LIMIT_BPS draw.
"""
import argparse
import csv
import json
from itertools import islice
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
TICKS = 10
SIZES = (2, 4, 10)


def read_rules(path):
    """{product: {leg: weight}} for formula products, in file order (formulas only use products listed above)."""
    rules = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row["settlement"].strip() == "LAST_PRICE":
                continue
            legs = {}
            for term in row["settlement"].split("+"):
                w, _, leg = term.strip().rpartition("*")
                legs[leg.strip()] = legs.get(leg.strip(), 0.0) + float(w or 1.0)
            rules[row["product"]] = legs
    return rules


def read_history(path, max_rows=None):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = next(reader)
        products = header[3:]
        selected = reader if max_rows is None else islice(reader, max_rows)
        rows = np.array([[float(x) for x in r[3:]] for r in selected])
    return products, rows


class Fit:
    def __init__(self, rn="r8", max_history_rows=None):
        self.rn = rn
        self.products, self.H = read_history(ROOT / rn / f"{rn}_data.csv", max_history_rows)
        self.rules = read_rules(ROOT / rn / f"{rn}_settlement_rules.csv")
        self.col = {p: i for i, p in enumerate(self.products)}
        self.indep = [p for p in self.products if p not in self.rules]
        self.ii = np.array([self.col[p] for p in self.indep])
        L = np.log(self.H)
        self.vol = np.diff(L[:, self.ii], axis=0).std(axis=0)
        self.legs = {f: (np.array([self.col[q] for q in legs]), np.array(list(legs.values()))) for f, legs in self.rules.items()}
        self.gap = {}
        for f, (idx, w) in self.legs.items():
            g = L[:, self.col[f]] - np.log(self.H[:, idx] @ w)
            mu = g.mean(); x = g - mu
            phi = float(np.clip((x[1:] @ x[:-1]) / (x[:-1] @ x[:-1]), 0.0, 0.999))
            eps = x[1:] - phi * x[:-1]
            self.gap[f] = (mu, phi, float(eps.std()), float(x.std()))


def generate(fit, seed, n_int, horizon, roster, rfq_max, settle_delay=1):
    rng = np.random.default_rng(seed)
    rows = TICKS * (n_int + horizon + settle_delay + 3)
    start = int(rng.integers(len(fit.H)))
    n = len(fit.products)
    L = np.empty((rows, n))
    inc = rng.normal(0.0, 1.0, (rows, len(fit.ii))) * fit.vol
    inc[0] = 0.0
    L[:, fit.ii] = np.log(fit.H[start, fit.ii]) + np.cumsum(inc, axis=0)
    P = np.empty((rows, n))
    P[:, fit.ii] = np.exp(L[:, fit.ii])
    for f, (idx, w) in fit.legs.items():          # file order: legs are always filled first
        mu, phi, sd, sd0 = fit.gap[f]
        e = rng.normal(0.0, 1.0, rows) * sd
        g = np.empty(rows); g[0] = rng.normal(0.0, sd0)
        for r in range(1, rows):
            g[r] = phi * g[r - 1] + e[r]
        P[:, fit.col[f]] = (P[:, idx] @ w) * np.exp(mu + g)
    ids = sorted(roster)
    acc = np.array([roster[c] for c in ids])
    orders = []
    for k in range(1, n_int + 1):
        m = int(rng.integers(0, rfq_max + 1))
        if not m:
            continue
        r0 = TICKS * (k - 1)
        cust = rng.integers(len(ids), size=m); prod = rng.integers(n, size=m)
        qty = np.array(SIZES)[rng.integers(len(SIZES), size=m)]
        move = np.sign(P[r0 + TICKS * horizon, prod] - P[r0, prod]); move[move == 0] = 1
        side = np.where(rng.random(m) < acc[cust], move, -move)
        for i in range(m):
            orders.append((k, f"r{k}-{i + 1}", ids[cust[i]], fit.products[prod[i]], "BUY" if side[i] > 0 else "SELL", int(qty[i])))
    return P, orders, start


def write_session(out, seed, n_int, hidden, rn="r8", fit=None, max_history_rows=None):
    fit = fit or Fit(rn, max_history_rows)
    import importlib
    info = importlib.import_module(f"{rn}.{rn}_exchange").ROUND_INFO
    P, orders, start = generate(fit, seed, n_int, int(hidden["HORIZON_INTERVALS"]), hidden["ROSTER"], info["MAX_RFQS_PER_INTERVAL"],
                                info["SETTLE_DELAY_INTERVALS"])
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    with open(out / "data.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", "round", "price_version"] + fit.products)
        for i, row in enumerate(P):
            w.writerow([f"{0.5 * i:.1f}", i // TICKS + 1, i + 1] + [f"{v:.4f}" for v in row])
    with open(out / "rfqs.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["interval_id", "order_id", "customer_id", "product_id", "side", "quantity"])
        w.writerows(orders)
    truth = {"seed": seed, "intervals": n_int, "history_start_row": start, "rows": len(P), "rfqs": len(orders),
             "horizon": hidden["HORIZON_INTERVALS"], "roster": hidden["ROSTER"]}
    (out / "truth.json").write_text(json.dumps(truth, indent=1))
    return truth


def main():
    from round8.backtest.hidden_live import settings
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--intervals", type=int, default=400)
    p.add_argument("--hidden", default="{}", help="JSON overrides of round8/backtest/hidden_live.py")
    p.add_argument("--round", default="r9")
    a = p.parse_args()
    print(json.dumps(write_session(a.out, a.seed, a.intervals, settings(json.loads(a.hidden)), a.round)))


if __name__ == "__main__":
    main()
