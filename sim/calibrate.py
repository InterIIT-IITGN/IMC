"""Fit simulator parameters to a real round release, so presets track the organisers' model.

Reads data_round_x.csv + settlement_rules_round_x.csv (and optionally the product specs) and
estimates what the world generator needs:
  * per-update relative vol range of LAST_PRICE products (5%-95% quantiles)
  * variance share of the first principal component (market factor) and of sector blocks
  * published formula products: multiples vs baskets, component counts, gap AR(1) phi, gap sd / value,
    gap mean (premium) / value
  * unpublished structure hints: products whose returns are strongly (|corr| > 0.9) tied to another
    product (coint/cross/power candidates), lag-1..4 cross-correlations above 0.2 (lead-lag), Ornstein-
    Uhlenbeck-looking products (lag-1 autocorr of returns < -0.1 or price variance ratio << 1)
  * jump products (return kurtosis > 8)
Prints a JSON of preset overrides ("sc.<field>": value) to pass to sim.runner --override /
sim.release --override, plus a structure summary.  The world's *products* stay synthetic: we match
the statistics, not the exact universe.
Usage: python -m sim.calibrate --data data_round_2.csv --rules settlement_rules_round_2.csv
"""
import argparse, csv, json, re
import numpy as np


def load(data, rules):
    with open(data, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        prods = [c for c in rd.fieldnames if c not in ("time_s", "round", "price_version")]
        P = np.array([[float(r[p]) for p in prods] for r in rd])
    R = {}
    with open(rules, newline="", encoding="utf-8-sig") as f:
        rd = csv.reader(f)
        next(rd)
        for row in rd:
            if row and row[0].strip():
                R[row[0].strip()] = row[1].strip()
    return prods, P, R


def parse(text):
    text = text.replace(" ", "")
    if text.upper() == "LAST_PRICE":
        return None
    out = {}
    for sign, body in re.findall(r"([+-]?)([^+-]+)", text):
        k = -1.0 if sign == "-" else 1.0
        if "*" in body:
            a, b = body.split("*", 1)
            num, name = (a, b) if re.fullmatch(r"[\d.]+", a) else (b, a)
            out[name] = out.get(name, 0.0) + k * float(num)
        elif re.fullmatch(r"[\d.]+", body):
            out[""] = out.get("", 0.0) + k * float(body)
        else:
            out[body] = out.get(body, 0.0) + k
    return out


def ar1(x):
    x = x - x.mean()
    d = x[:-1] @ x[:-1]
    return float(x[:-1] @ x[1:] / d) if d > 0 else 0.0


def calibrate(prods, P, R):
    idx = {p: i for i, p in enumerate(prods)}
    rules = {p: parse(R.get(p, "LAST_PRICE")) for p in prods}
    base = [p for p in prods if rules[p] is None]
    form = [p for p in prods if rules[p] is not None]
    lr = np.diff(np.log(P), axis=0)
    vol = lr.std(axis=0)
    bvol = np.array([vol[idx[p]] for p in base])
    out = {"n_products": len(prods), "n_last_price": len(base), "n_formula": len(form)}
    ov = {"sc.rel_vol": [float(np.quantile(bvol, 0.05)), float(np.quantile(bvol, 0.95))],
          "sc.price_range": [float(np.quantile(P[0, [idx[p] for p in base]], 0.05)),
                             float(np.quantile(P[0, [idx[p] for p in base]], 0.95))]}
    # factor structure of LAST_PRICE returns
    if len(base) >= 3:
        Z = lr[:, [idx[p] for p in base]]
        Z = (Z - Z.mean(0)) / np.maximum(Z.std(0), 1e-12)
        C = np.corrcoef(Z.T)
        ev = np.sort(np.linalg.eigvalsh(C))[::-1]
        out["pc1_share"] = float(ev[0] / len(base))
        out["pc2_5_share"] = float(ev[1:5].sum() / len(base))
        ov["sc.market_share"] = [0.0, float(min(0.9, 2 * max(out["pc1_share"] - 1.0 / len(base), 0.0)))]
        # strongly tied pairs (candidates for unpublished relationships)
        np.fill_diagonal(C, 0)
        out["tied_pairs_corr_gt_0.9"] = int((np.abs(C) > 0.9).sum() // 2)
        lead = 0
        for L in (1, 2, 3, 4):
            Cl = (Z[:-L].T @ Z[L:]) / (len(Z) - L)
            lead += int((np.abs(Cl) > 0.2).sum())
        out["leadlag_links_corr_gt_0.2"] = lead
    ac1 = np.array([np.corrcoef(lr[:-1, i], lr[1:, i])[0, 1] for i in range(len(prods))])
    kurt = ((lr - lr.mean(0)) ** 4).mean(0) / np.maximum(lr.var(0) ** 2, 1e-24)
    out["mean_reverting_candidates"] = [p for p in base if ac1[idx[p]] < -0.1]
    out["jump_candidates"] = [p for p in base if kurt[idx[p]] > 8]
    # published formulas
    gphi, gsd, gprem, ncomp, mult = [], [], [], [], 0
    for p in form:
        r = rules[p]
        comps = [k for k in r if k]
        ncomp.append(len(comps))
        mult += len(comps) == 1
        val = np.full(len(P), r.get("", 0.0))
        try:
            for k in comps:
                val = val + r[k] * P[:, idx[k]]   # (nested formulas: uses components' exchange prices)
        except KeyError:
            continue
        g = P[:, idx[p]] - val
        v = float(np.mean(val))
        gphi.append(ar1(g))
        gsd.append(float(g.std() / v))
        gprem.append(float(abs(g.mean()) / v))
    if form:
        ov["sc.gap_phi"] = [float(np.quantile(gphi, 0.1)), float(np.quantile(gphi, 0.9))]
        ov["sc.gap_sd_rel"] = [float(np.quantile(gsd, 0.1)), float(np.quantile(gsd, 0.9))]
        ov["sc.gap_premium_rel"] = [0.0, float(np.quantile(gprem, 0.9))]
        bk = [n for n in ncomp if n > 1]
        if bk:
            ov["sc.basket_size"] = [int(min(bk)), int(max(bk))]
        out["formula_multiples"], out["formula_baskets"] = mult, len(form) - mult
    out["suggested_counts"] = {"sc.n_free": len(base) - len(out["mean_reverting_candidates"]) - len(out["jump_candidates"]),
                               "sc.n_meanrev": len(out["mean_reverting_candidates"]),
                               "sc.n_jumpy": len(out["jump_candidates"]),
                               "sc.n_multiple": out.get("formula_multiples", 0),
                               "sc.n_basket": out.get("formula_baskets", 0)}
    return out, ov


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--rules", required=True)
    a = ap.parse_args()
    prods, P, R = load(a.data, a.rules)
    summary, overrides = calibrate(prods, P, R)
    overrides.update(summary.pop("suggested_counts"))
    print(json.dumps({"summary": summary, "overrides": overrides}, indent=1))
