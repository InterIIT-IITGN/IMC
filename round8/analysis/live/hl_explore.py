"""Explore one R7 live session: price versions (clock vs impact-only), products changed per version, trade timing."""
import sys, zipfile, io
import numpy as np, pandas as pd
Z = "/live/r7/sessions.zip"
s = int(sys.argv[1]) if len(sys.argv) > 1 else 1
z = zipfile.ZipFile(Z)
px = pd.read_csv(z.open(f"sessions/session_{s}/exchange_prices.csv"))
tr = pd.read_csv(z.open(f"sessions/session_{s}/trades.csv"), usecols=["team","time_utc","interval_id","price_version","counterparty","product_id","side","quantity","price","reference_price"])
print("price rows", len(px), "versions", px.price_version.min(), px.price_version.max(), "intervals", px.interval_id.max())
P = px.drop(columns=["session","price_version","interval_id"]).to_numpy(float)
ch = (np.abs(np.diff(np.log(P), axis=0)) > 1e-12).sum(1)
print("products changed per version: quantiles", np.percentile(ch, [5,25,50,75,95,99]), "n=300")
print("histogram (0,1,2-5,6-50,51-250,251-300):", [(ch==0).sum(), (ch==1).sum(), ((ch>=2)&(ch<=5)).sum(), ((ch>=6)&(ch<=50)).sum(), ((ch>=51)&(ch<=250)).sum(), (ch>250).sum()])
per = px.groupby("interval_id").size(); print("versions per interval: median", per.median(), "min", per.min(), "max", per.max())
ex = tr[tr.counterparty=="exchange"]
print("exchange trades", len(ex), "customer", (tr.counterparty!="exchange").sum())
ex = ex.assign(t=pd.to_datetime(ex.time_utc))
g = ex.groupby("interval_id").t.agg(["min","max"]); print((g["max"]-g["min"]).dt.total_seconds().describe())
v = ex.price_version.to_numpy(); print("trade versions sample", v[:20])
