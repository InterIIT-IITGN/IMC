"""Fit a compact, reproducible model using only data.prices('train')."""
import hashlib
import json
from pathlib import Path

import numpy as np

from round4.analysis.data import ROOT, prices, rfqs
from round4.analysis.formulas import compile_rules
from r4.r4_participant import CUSTOMER_TYPES


def fit():
    f = compile_rules()
    ids = f["ids"]
    x = np.array([[r[k] for k in ids] for r in prices("train")])
    root = x[:, :30]
    logret = np.diff(np.log(root), axis=0)
    sigma = np.maximum(logret.std(axis=0), 1e-5)
    covariance = np.cov(logret.T)
    covariance = .5 * covariance + .5 * np.diag(np.diag(covariance))
    local, gaps = [], np.zeros_like(x)
    for i, k in enumerate(ids):
        d = f["local"][k]
        parents = [(ids.index(j), v) for j, v in d.items() if j in ids and j != k]
        own = [(int(j.split("_")[1]), v) for j, v in d.items() if j.startswith("shock_")]
        local.append([d.get("constant", 0), parents, own])
        if i >= 30:
            gaps[:, i] = x[:, i] - d.get("constant", 0) - sum(v * x[:, j] for j, v in parents)
    g0, g1 = gaps[:-1], gaps[1:]
    ar = np.sum(g0*g1, axis=0) / np.maximum(np.sum(g0*g0, axis=0), 1e-12)
    ar = np.clip(.8 * ar + .2 * .94, .5, .995)
    ar[:30] = 1
    gap_var = np.maximum(np.var(gaps, axis=0), .0001)
    # Train-only blocked sign check; no endpoint crosses either block boundary.
    momentum = np.zeros_like(root)
    lam = .5 ** (1 / 15)
    for t in range(1, len(x)):
        momentum[t] = lam * momentum[t-1] + (1-lam) * logret[t-1]
    betas = []
    for lo, hi in [(100, 850), (950, 1750)]:
        a = momentum[lo:hi]
        b = np.log(root[lo+10:hi+10] / root[lo:hi]) / 10
        betas.append(np.sum(a*b, axis=0) / np.maximum(np.sum(a*a, axis=0), 1e-12))
    b0, b1 = betas
    beta = np.where(b0*b1 > 0, .5*np.sign(b0)*np.minimum(abs(b0), abs(b1)), 0)
    beta = np.clip(beta, -.4, .5)
    # A type-weighted count impulse, spread across the traded basket's root risks.
    impulses = np.zeros_like(root)
    per_type = {k: {"n": 0, "markout_1": [], "markout_10": []} for k in ["smart", "dumb", "normal"]}
    ticksd = np.maximum(np.diff(x, axis=0).std(axis=0), .01)
    for o in rfqs("train"):
        i = ids.index(o["product_id"])
        t = (int(o["interval_id"]) - 1)*10
        typ = CUSTOMER_TYPES[o["customer_id"]]
        side = 1 if o["side"] == "BUY" else -1
        sign = {"smart": 1, "dumb": -1, "normal": 0}[typ]*side
        v = f["W"][i]*root[t]*sigma
        impulses[t] += sign*v/max(np.linalg.norm(v), .01)
        for h in [1, 10]:
            tm = t+9
            if tm+h < len(x):
                per_type[typ][f"markout_{h}"].append(side*(x[tm+h, i]-x[tm, i])/ticksd[i])
        per_type[typ]["n"] += 1
    flow = np.zeros_like(root)
    for t in range(len(x)):
        flow[t] = (flow[t-1]*.5**(1/20) if t else 0) + impulses[t]
    # Pool over factors, and shrink heavily; direction is fixed by published types.
    pooled = []
    for lo, hi in [(100,850), (950,1750)]:
        residual = np.log(root[lo+10:hi+10]/root[lo:hi])/10 - momentum[lo:hi]*beta
        z = flow[lo:hi]
        pooled.append(float(np.sum(z*residual/sigma)/max(np.sum(z*z), 1)))
    flow_beta = max(0, min(.02, .5*min(pooled)))
    shock_sd = [(hi-lo)/12**.5 for _, lo, hi in f["shocks"]]
    model = {"ids": ids, "roots": f["roots"], "local": local,
             "shock_sd": shock_sd, "sigma": sigma.tolist(),
             "covariance": covariance.tolist(), "beta": beta.tolist(),
             "flow_beta": flow_beta, "phi": ar.tolist(), "gap_var": gap_var.tolist(),
             "types": CUSTOMER_TYPES}
    report = {"training_price_rows": [0,1800], "training_rfqs": 9000,
              "products": len(ids), "root_factors": 30, "primitive_random_factors": len(shock_sd),
              "momentum_beta": dict(zip(f["roots"], beta.tolist())),
              "flow_beta_blocks": pooled, "flow_beta_shrunk": flow_beta,
              "variance_ratio_root_median": {}, "customer_markouts": {},
              "settlement_shock_sd_P132": float(np.linalg.norm(f["N"][131])),
              "training_values_sha256": hashlib.sha256(x.tobytes()).hexdigest()}
    for h in [10,50,100]:
        report["variance_ratio_root_median"][h] = float(np.median(
            np.var(np.log(root[h:]/root[:-h]),axis=0)/(h*np.var(logret,axis=0))))
    for typ, val in per_type.items():
        report["customer_markouts"][typ] = {k: float(np.mean(v)) if isinstance(v,list) else v for k,v in val.items()}
    return model, report


def main():
    model, report = fit()
    output = ROOT / "round4/reports"
    output.mkdir(parents=True,exist_ok=True)
    (output / "training.json").write_text(json.dumps(report, indent=2)+"\n")
    (output / "model.json").write_text(json.dumps(model, separators=(",", ":"))+"\n")
    print(json.dumps({k:report[k] for k in ["training_price_rows","products","flow_beta_blocks","flow_beta_shrunk"]}))


if __name__ == "__main__":
    main()
