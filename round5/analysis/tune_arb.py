"""Threshold sweep for the formula-gap book on R5 TRAIN rows (0-1800) only. Settlement = formula at the last tick (rand at mean)."""
import sys, importlib, numpy as np, pandas as pd
sys.path.insert(0, ".")
sys.path.insert(0, "round5/strategies")
b = importlib.import_module("bhavay_r5_v1")
D = b.Dealer()
PS = importlib.import_module("r5.r5_exchange").PRODUCT_SPECS
ids = D.ids; fee = np.array([PS[k]["fee_per_unit"] for k in ids]); Li = np.array([PS[k]["interval_max_long"] for k in ids], float); Le = np.array([PS[k]["max_long"] for k in ids], float)
X = pd.read_csv("r5/r5_data.csv")[ids].values[:1801]
f_ = D.is_form
def run(start, T, th, kfee, ckf=1.2):
    ex = X[start:start + T]; base = ex[:, D.base_idx]
    fair = base @ D.W.T + D.C; fair[:, ~f_] = ex[:, ~f_]
    gap = fair - ex
    S = fair[-1].copy(); S[~f_] = ex[-1, ~f_]
    pos = np.zeros(len(ids)); cash = 0.0; fees = 0.0; units = 0.0
    thr = th * D.gsd + kfee * fee
    for t in range(T):
        closing = t >= T - 3
        hi = Le if closing else Li
        g = gap[t]; tt = ckf * fee if closing else thr
        up = f_ & (g > tt); dn = f_ & (g < -tt)
        tgt = np.where(up, hi, np.where(dn, -hi, np.clip(pos, -hi, hi))); tgt[~f_] = 0
        d = tgt - pos; cash -= (d * ex[t]).sum(); fees += (np.abs(d) * fee).sum(); units += np.abs(d).sum(); pos = tgt
    return cash + (pos * S).sum() - fees, units
for th in (0.15, 0.3, 0.45, 0.6, 0.9):
    for kf in (0.5, 1.0, 2.0):
        r = np.array([run(s, 1000, th, kf) for s in (0, 400, 800)])
        print(f"th {th} kfee {kf}: pnl {r[:,0].mean():9.0f} units {r[:,1].mean():9.0f}", flush=True)
