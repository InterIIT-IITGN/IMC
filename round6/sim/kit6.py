"""Round 6 kit as arrays: specs, groups, formulas (direct and expanded to the 50 independent legs), history.

    K = load_kit()          # K.products (list), K.idx, K.indep (bool array), K.W (300 x 50 expanded weights), ...
    H = load_history(K)     # H.P (rows x 300 prices), H.rfqs (DataFrame)

The organisers' kit/round_kit.py is not in the R6 zip, so r6_exchange.py cannot be imported; its PRODUCT_SPECS,
PRODUCT_GROUPS and constants are parsed with ast instead.
"""
import ast
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
R6 = ROOT / "r6"
# Rounds 6-9 share the rules; each has its own kit folder, customer horizon (from the history, round7/EDA.md) and RFQ cap.
ROUNDS = {
    "r6": {"folder": ROOT / "r6", "prefix": "r6", "horizon": 5},
    "r7": {"folder": ROOT / "r7", "prefix": "r7", "horizon": 4},
    "r8": {"folder": ROOT / "r8", "prefix": "r8", "horizon": 6},   # round8/analysis/horizon_check.py: peak at 60 rows
}


def _literal(src, name):
    i = src.index(name + " = ") + len(name) + 3
    # the literal runs to the first line that closes it at column 0
    depth, j = 0, i
    while True:
        ch = src[j]
        if ch in "[{(":
            depth += 1
        elif ch in "]})":
            depth -= 1
            if depth == 0:
                return ast.literal_eval(src[i:j + 1])
        j += 1


def _constants(src):
    out = {}
    for name in ("NUM_INTERVALS", "NUM_SESSIONS", "MAX_RFQS_PER_INTERVAL", "MAX_BREACHES", "SETTLE_DELAY_INTERVALS"):
        m = re.search(rf"^{name} = (\d+)", src, re.M)
        out[name] = int(m.group(1))
    out["VARIABLE_RFQS"] = True
    return out


def parse_formula(text):
    terms = {}
    for t in text.split("+"):
        t = t.strip()
        m = re.match(r"(?:([\d.]+)\*)?([A-Z]\d+)$", t)
        if not m:
            raise ValueError(f"cannot parse term {t!r} in {text!r}")
        terms[m.group(2)] = terms.get(m.group(2), 0.0) + float(m.group(1) or 1)
    return terms


class Kit:
    pass


def load_kit(folder=R6, prefix="r6"):
    import csv
    src = (folder / f"{prefix}_exchange.py").read_text()
    K = Kit()
    K.specs = _literal(src, "PRODUCT_SPECS")
    K.groups = _literal(src, "PRODUCT_GROUPS")
    K.round = _constants(src)
    K.name = prefix
    K.horizon = ROUNDS.get(prefix, {}).get("horizon", 5)
    K.rfq_max = K.round["MAX_RFQS_PER_INTERVAL"]
    K.products = list(K.specs)
    K.idx = {p: i for i, p in enumerate(K.products)}
    n = len(K.products)
    with open(folder / f"{prefix}_settlement_rules.csv") as f:
        rules = {row["product"]: row["settlement"] for row in csv.DictReader(f)}
    K.form = {p: parse_formula(s) for p, s in rules.items() if s != "LAST_PRICE"}
    K.indep = np.array([p not in K.form for p in K.products])
    K.indep_ids = [p for p in K.products if p not in K.form]
    K.iidx = {p: k for k, p in enumerate(K.indep_ids)}
    depth = {}

    def dep(p):
        if p not in depth:
            depth[p] = 0 if p not in K.form else 1 + max(dep(q) for q in K.form[p])
        return depth[p]

    for p in K.products:
        dep(p)
    K.depth = np.array([depth[p] for p in K.products])
    K.order = sorted(range(n), key=lambda i: K.depth[i])   # evaluation order for recursive formulas
    # direct formula matrix D (n x n): fair_p = sum_q D[p,q] fair_q for formula p
    K.D = np.zeros((n, n))
    for p, terms in K.form.items():
        for q, w in terms.items():
            K.D[K.idx[p], K.idx[q]] = w
    # expanded weights W (n x 50) on independent legs
    W = np.zeros((n, len(K.indep_ids)))
    for i in sorted(range(n), key=lambda i: K.depth[i]):
        p = K.products[i]
        if p not in K.form:
            W[i, K.iidx[p]] = 1.0
        else:
            for q, w in K.form[p].items():
                W[i] += w * W[K.idx[q]]
    K.W = W
    f = lambda key, default=np.nan: np.array([float(K.specs[p].get(key, default)) for p in K.products])
    K.tick = f("tick_size"); K.lot = f("lot_size")
    K.max_long = f("max_long"); K.max_short = f("max_short")
    K.imax_long = f("interval_max_long"); K.imax_short = f("interval_max_short")
    K.pen = f("breach_penalty_per_unit"); K.fee_rate = f("fee_rate"); K.fee_unit = f("fee_per_unit", 0.0)
    K.liq = f("liquidity"); K.hl = f("impact_half_life")
    K.max_risk = f("max_risk"); K.mr_pen = f("max_risk_penalty_per_unit")
    # groups as matrix G (n_groups x n)
    K.G = np.zeros((len(K.groups), n))
    for g, grp in enumerate(K.groups):
        for p, w in grp["weights"].items():
            K.G[g, K.idx[p]] = w
    K.g_ilim = np.array([float(g["interval_limit"]) for g in K.groups])
    K.g_lim = np.array([float(g["limit"]) for g in K.groups])
    K.g_pen = np.array([float(g["breach_penalty_per_unit"]) for g in K.groups])
    K.g_mr = np.array([float(g["max_risk"]) for g in K.groups])
    K.g_mr_pen = np.array([float(g["max_risk_penalty_per_unit"]) for g in K.groups])
    return K


class History:
    pass


def load_round(name="r6"):
    """(kit, history) of a round by name ('r6', 'r7')."""
    c = ROUNDS[name]
    K = load_kit(c["folder"], c["prefix"])
    return K, load_history(K, c["folder"], c["prefix"])


def load_history(K, folder=R6, prefix="r6"):
    H = History()
    try:
        import pandas as pd
    except Exception:                       # pandas blocked on some machines: standard-library fallback
        import csv
        from collections import namedtuple

        class _Rows(list):
            def itertuples(self, index=False):
                return iter(self)
        with open(folder / f"{prefix}_data.csv", newline="") as f:
            rd = csv.reader(f)
            head = next(rd)
            cols = [head.index(p) for p in K.products]
            H.P = np.array([[float(r[c]) for c in cols] for r in rd], dtype=float)
        with open(folder / f"{prefix}_rfqs.csv", newline="") as f:
            rd = csv.DictReader(f)
            Row = namedtuple("Row", rd.fieldnames)
            conv = {"interval_id": int, "quantity": float}
            H.rfqs = _Rows(Row(**{k: conv.get(k, str)(v) for k, v in r.items()}) for r in rd)
        return H
    d = pd.read_csv(folder / f"{prefix}_data.csv")
    H.P = d[K.products].to_numpy(dtype=float)
    H.rfqs = pd.read_csv(folder / f"{prefix}_rfqs.csv")
    return H


def fit_synth(K, H, rows=slice(None)):
    """Per independent product: per-row log vol. Per formula product: AR(1) on the log gap vs direct legs."""
    P = H.P[rows]
    L = np.log(P)
    lr = np.diff(L, axis=0)
    vol = lr.std(0)
    direct = P @ K.D.T                     # formula on direct legs (zero for independent products)
    phi = np.zeros(len(K.products)); gsd = np.zeros(len(K.products))
    for i in np.where(~K.indep)[0]:
        g = np.log(P[:, i] / direct[:, i])
        g = g - g.mean()
        a = np.corrcoef(g[:-1], g[1:])[0, 1]
        phi[i] = a; gsd[i] = g.std()
    return {"vol": vol.tolist(), "phi": phi.tolist(), "gap_sd": gsd.tolist(), "p0": P[0].tolist()}


if __name__ == "__main__":
    import json
    import sys
    K, H = load_round(sys.argv[1] if len(sys.argv) > 1 else "r6")
    print(len(K.products), "products,", K.indep.sum(), "independent,", len(K.groups), "groups; round", K.round)
    print("depth counts", np.bincount(K.depth))
    # check: the expanded formula reproduces the history's formula prices to within the gap
    imp = H.P[:, K.indep] @ K.W[:, :].T if False else H.P[:, np.where(K.indep)[0]] @ K.W.T
    rel = np.abs(H.P / imp - 1)
    print("history |price/expanded formula - 1| bps: median %.2f max %.2f" % (np.median(rel[:, ~K.indep]) * 1e4, rel[:, ~K.indep].max() * 1e4))
    fit = fit_synth(K, H)
    (Path(__file__).with_name(f"synth_{K.name}.json")).write_text(json.dumps(fit))
    print(f"wrote synth_{K.name}.json; formula gap phi median %.3f sd median %.2f bps" % (np.median(np.array(fit["phi"])[~K.indep]),
                                                                            np.median(np.array(fit["gap_sd"])[~K.indep]) * 1e4))
