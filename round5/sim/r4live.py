"""R4 live sessions (organisers' logs) as simulator inputs: exchange price paths, real RFQs and real winning prices.

    sessions = load_r4live(R4)      # R4 = unzipped .../IMC/r4 folder; only sessions with exchange_prices.csv
    s["X"] (rows x 200, kit order), s["S"] settlement prices (if settlement_value.csv exists), s["rfqs"], s["win"]
"""
import glob
import os

import numpy as np
import pandas as pd


def load_r4live(R4, K, need_settle=False):
    out = []
    for f in sorted(glob.glob(os.path.join(R4, "sessions", "*", "exchange_prices.csv"))):
        d = os.path.dirname(f)
        e = pd.read_csv(f)
        s = {"name": os.path.basename(d), "X": e[K.ids].values.astype(float), "n_int": int(e.interval_id.max())}
        sv = os.path.join(d, "settlement_value.csv")
        if os.path.exists(sv):
            v = pd.read_csv(sv).groupby("product_id").settlement_price.first()
            s["S"] = v.reindex(K.ids).values
        elif need_settle:
            continue
        rq = os.path.join(d, "rfq.csv")
        if os.path.exists(rq):
            r = pd.read_csv(rq)
            s["rfq_table"] = r
        out.append(s)
    return out
