"""R4 live: does a slowly decaying smart-minus-dumb flow signal (Bhavay: half-life ~8 intervals) explain the leaders' base positions, and does it
predict base moves?  python -I decayed_flow.py REPO R4   (R4 = unzipped organisers' .../IMC/r4)"""
import glob, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, sys.argv[1])
from round5.sim.kit import load_kit
from round5.sim.market import TYPES
K = load_kit("r4"); B = K.base; T4 = TYPES["r4"]; R4 = sys.argv[2]
res = {hl: [] for hl in (1, 4, 8, 16)}; posc = {hl: [] for hl in (1, 4, 8, 16)}
for d in sorted(glob.glob(os.path.join(R4, "sessions", "*", ""))):
    if not (os.path.exists(d + "exchange_prices.csv") and os.path.exists(d + "rfq.csv")):
        continue
    X = pd.read_csv(d + "exchange_prices.csv")[K.ids].values; q = pd.read_csv(d + "rfq.csv")
    w = q.customer_id.map(lambda c: 1.0 if T4.get(c) == "smart" else (-1.0 if T4.get(c) == "dumb" else 0.0)).values
    D = np.zeros((102, len(B)))
    np.add.at(D, q.interval_id.values, (w * np.where(q.customer_side == "BUY", 1, -1) * q.quantity.values)[:, None]
              * K.W[q.product_id.map(K.idx).values])
    P = None
    if os.path.exists(d + "trades.csv"):
        t = pd.read_csv(d + "trades.csv", usecols=["team", "price_version", "counterparty", "product_id", "side", "quantity"])
        x = t[(t.team == 7669) & (t.counterparty == "exchange")]
        P = np.zeros((len(X) + 1, K.n))
        np.add.at(P, (x.price_version.values - 1, x.product_id.map(K.idx).values), np.where(x.side == "BUY", 1, -1) * x.quantity.values)
        P = np.cumsum(P, 0)[:len(X)]
    tsd = np.diff(X, axis=0).std(0)[B]
    for hl in res:
        a = 0.5 ** (1 / hl); F = np.zeros_like(D)
        for k in range(1, 101):
            F[k] = a * F[k - 1] + D[k]
        for k in range(2, 99):
            r0 = (k - 1) * 10 + 9           # last row of interval k (signal known), move over next 10 rows
            mv = (X[r0 + 10, B] - X[r0, B]) / tsd
            res[hl].append(np.c_[F[k] / (F[1:100].std(0) + 1e-9), mv])
            if P is not None:
                posc[hl].append(np.c_[F[k], P[r0, B] + (P[r0] @ K.W)])   # base position incl. formula legs
for hl in res:
    A = np.vstack(res[hl]); c = np.corrcoef(A[:, 0], A[:, 1])[0, 1]; n = len(A)
    s = f"half-life {hl:2d} intervals: corr(signal, next-10-tick base move) {c:+.4f} (t {c * np.sqrt(n):+.1f}, n {n})"
    if posc[hl]:
        Bm = np.vstack(posc[hl]); s += f" | corr(signal, 7669 total base exposure) {np.corrcoef(Bm[:, 0], Bm[:, 1])[0, 1]:+.3f}"
    print(s)
