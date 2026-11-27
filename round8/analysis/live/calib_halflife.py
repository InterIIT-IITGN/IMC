"""Measure the live impact half-life (as a multiple of the kit's per-product mean) from the session logs.

    python round8/analysis/live/calib_halflife.py --round r7 --src /live/r7/unzipped/sessions --sessions 1,37

With the fitted cap range (extract.CAP_RANGE), rebuild the outstanding impact before every exchange trade for each half-life
multiplier m (half-life = m x PRODUCT_SPECS impact_half_life, one exponential) and score how well it predicts the fill price
(walk the book from the reconstructed impact). Fills are priced off the impacted screen, so the decay between trades is what
identifies the half-life: the best m per product, and overall.
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from calib_cap import run_product  # noqa: E402
from extract import CAP_RANGE, Src, load_specs  # noqa: E402

MULTS = [0.25, 0.4, 0.5, 0.65, 0.8, 1.0, 1.25, 1.6, 2.0, 3.0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", default="r7")
    ap.add_argument("--src", required=True)
    ap.add_argument("--sessions", default="1")
    ap.add_argument("--out", default="round8/analysis/live/summary_r7/impact_halflife.csv")
    a = ap.parse_args()
    specs, _ = load_specs(a.round)
    lks = np.log([s["liquidity"] for s in specs.values()])
    clo, chi = CAP_RANGE[a.round]
    src = Src(a.src)
    rows = []
    for sess in [int(x) for x in a.sessions.split(",")]:
        t = pd.read_csv(src.open(sess, "trades.csv"), usecols=["time_utc", "counterparty", "product_id", "side",
                                                               "quantity", "price", "reference_price", "price_version"])
        t = t[t.counterparty == "exchange"]
        t["ts"] = pd.to_datetime(t.time_utc, format="ISO8601").astype("int64") / 1e9
        t["ts"] -= t.ts.min()
        t = t.sort_values(["product_id", "ts", "price_version"])
        for p, g in t.groupby("product_id"):
            k = specs[p]["liquidity"]
            hl = specs[p]["impact_half_life"]
            cap = chi * (clo / chi) ** ((np.log(k) - lks.min()) / (lks.max() - lks.min()))
            base = (g.ts.tolist(), np.where(g.side == "BUY", 1, -1).tolist(), g.quantity.tolist(),
                    g.reference_price.tolist(), g.price.tolist(), k)
            errs = [run_product(*base, hl * m, cap) for m in MULTS]
            rows.append(dict(session=sess, product=p, k=k, hl_kit=hl, cap=cap, n=len(g),
                             best_mult=MULTS[int(np.argmin(errs))], **{f"m{m}": e for m, e in zip(MULTS, errs)}))
        print("session", sess, "done", flush=True)
    df = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    df.to_csv(a.out, index=False)
    mc = [f"m{m}" for m in MULTS]
    print("mean fill-price error (bps) by half-life multiplier:", df[mc].mean().round(4).to_dict())
    print("best multiplier per product: median", df.best_mult.median(), "share by value:",
          df.best_mult.value_counts(normalize=True).sort_index().round(3).to_dict())
    df["hlq"] = pd.qcut(df.hl_kit, 5)
    print(df.groupby("hlq", observed=True).agg(n=("n", "size"), best_med=("best_mult", "median"),
                                               best_mean=("best_mult", "mean")))
    # implied live half-life vs kit, per product (median over sessions)
    per = df.groupby("product").agg(hl_kit=("hl_kit", "first"), best_mult=("best_mult", "median"))
    per["hl_live"] = per.hl_kit * per.best_mult
    print("corr(kit, live) half-life over products:", round(np.corrcoef(per.hl_kit, per.hl_live)[0, 1], 3),
          "| median kit", per.hl_kit.median(), "median live", per.hl_live.median())


if __name__ == "__main__":
    main()
