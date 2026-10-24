"""Dataset statistics for the dashboard's Dataset tab: prices, formula gaps, moves, volatility, correlations."""
import csv
import re
from pathlib import Path

import numpy as np


# --------------------------------------------------------------------------------------------
# Dataset statistics
# --------------------------------------------------------------------------------------------
def load_rules(path):
    rules = {}
    if path and Path(path).is_file():
        with open(path, newline="", encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                if row.get("product"):
                    rules[row["product"].strip()] = row["settlement"].strip()
    return rules


def parse_formula(text):
    """Return {product or '': coefficient} for a settlement formula, or None for LAST_PRICE."""
    if text.upper() == "LAST_PRICE":
        return None
    terms = {}
    for sign, body in re.findall(r"([+-]?)\s*([^+-]+)", text.replace(" ", "")):
        sign = -1.0 if sign == "-" else 1.0
        if "*" in body:
            a, b = body.split("*")
            number, name = (a, b) if re.fullmatch(r"[\d.]+", a) else (b, a)
            terms[name] = terms.get(name, 0.0) + sign * float(number)
        elif re.fullmatch(r"[\d.]+", body):
            terms[""] = terms.get("", 0.0) + sign * float(body)
        else:
            terms[body] = terms.get(body, 0.0) + sign
    return terms


def dataset_summary(data_path, rules_path=None):
    with open(data_path, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    meta = {"time_s", "round", "price_version"}
    products = [c for c in rows[0] if c not in meta]
    prices = {p: [float(r[p]) for r in rows] for p in products}
    out = {
        "products": products,
        "ticks": [int(r["price_version"]) for r in rows],
        "time_s": [float(r["time_s"]) for r in rows],
        "interval": [int(r["round"]) for r in rows],
        "prices": prices,
        "rules": load_rules(rules_path),
    }
    arr = {p: np.array(v) for p, v in prices.items()}
    logret = {p: np.diff(np.log(a)) for p, a in arr.items()}
    absret = {p: np.diff(a) for p, a in arr.items()}
    # Per interval (10 ticks) price changes are what a hedge after a fill risks.
    stats = {}
    for p in products:
        r, d = logret[p], absret[p]
        stats[p] = {
            "start": float(arr[p][0]), "end": float(arr[p][-1]),
            "min": float(arr[p].min()), "max": float(arr[p].max()),
            "vol_per_tick_pct": float(r.std() * 100),
            "abs_move_per_tick": float(d.std()),
            "abs_move_per_interval": float((arr[p][10::10] - arr[p][:-10:10]).std()) if len(arr[p]) > 20 else None,
            "mean_return_per_tick_pct": float(r.mean() * 100),
            "autocorr_lag1": float(np.corrcoef(r[:-1], r[1:])[0, 1]) if len(r) > 3 else None,
        }
    out["stats"] = stats
    out["returns"] = {p: [round(float(x), 6) for x in absret[p]] for p in products}
    if len(products) > 1:
        corr = np.corrcoef(np.vstack([logret[p] for p in products]))
        out["correlation"] = {"products": products, "matrix": [[round(float(x), 4) for x in row] for row in corr]}
    # Settlement-formula residuals: trading price minus the value its formula implies.
    residuals = {}
    for product, formula in out["rules"].items():
        terms = parse_formula(formula)
        if terms is None or product not in arr:
            continue
        implied = np.full(len(rows), terms.get("", 0.0))
        try:
            for name, coef in terms.items():
                if name:
                    implied = implied + coef * arr[name]
        except KeyError:
            continue
        residuals[product] = {"formula": formula, "values": [round(float(x), 4) for x in arr[product] - implied]}
    out["residuals"] = residuals
    return out


# --------------------------------------------------------------------------------------------
# Session analysis
# --------------------------------------------------------------------------------------------
