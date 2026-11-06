"""Offline check of the quoting/budget logic against the REAL R4 winning prices (organiser session files).
A win = our quote strictly better for the customer than the field's winning price. Rivals do not react to us
(optimistic). Positions are not simulated: PnL is a mock accrual so the budget controller sees ~PNL per session."""
import sys, importlib.util, numpy as np, pandas as pd, importlib
sys.path.insert(0, ".")
PS = importlib.import_module("r4.r4_exchange").PRODUCT_SPECS
spec = importlib.util.spec_from_file_location("botmod", "round5/analysis/tmp/bot_r4flavour.py"); bm = importlib.util.module_from_spec(spec); spec.loader.exec_module(bm)
P = [f"P{i:03d}" for i in range(1, 201)]
def run(sessions, pnl_total=150000.0, **kw):
    out = []
    for s in sessions:
        ex = pd.read_csv(f"r4/sessions/session_{s}/exchange_prices.csv")[P].values
        rq = pd.read_csv(f"r4/sessions/session_{s}/rfq.csv")
        D = bm.Dealer(**kw); orders_won = 0; notional = 0.0; spent_true = 0.0
        prods = {k: dict(PS[k], tradable_against_exchange=True) for k in P}
        for k, g in rq.groupby("interval_id"):
            if k > 100: break
            t = min(len(ex) - 1, (k - 1) * 10)
            market = {"prices": dict(zip(P, ex[t])), "price_version": t, "interval_id": int(k), "products": prods, "closing": False}
            port = {"positions": {}, "pnl": pnl_total * k / 100.0}
            orders = [dict(order_id=r.order_id, product_id=r.product_id, side=r.customer_side, quantity=float(r.quantity), customer_id=r.customer_id) for r in g.itertuples()]
            q = D.quote(orders, market, port)
            for r in g.itertuples():
                pq = q.get(r.order_id)
                won = pq is not None and ((pq < r.fill_price) if r.customer_side == "BUY" else (pq > r.fill_price))
                ref = ex[t][int(r.product_id[1:]) - 1]
                if won:
                    orders_won += 1; notional += pq * r.quantity
                    spent_true += (ref - pq if r.customer_side == "BUY" else pq - ref) * r.quantity
                    D.on_customer_result(dict(order_id=r.order_id, traded=True, price=pq, winner="us", quantity=r.quantity))
                else:
                    D.on_customer_result(dict(order_id=r.order_id, traded=False, price=r.fill_price, winner="rival", quantity=r.quantity))
        out.append((orders_won, notional, spent_true, D.sel, np.exp(D.lm)))
    return np.array(out)
if __name__ == "__main__":
    ss = [1, 6, 7, 8, 9]
    for kw in [dict(), dict(spend_frac=0.12), dict(spend_frac=0.3), dict(target_wr=0.45), dict(target_wr=0.75)]:
        r = run(ss, **kw); m = r.mean(axis=0)
        print(kw, "orders %.0f notional %.2fM spend %.0f | sel %.2f mult %.2f" % (m[0], m[1] / 1e6, m[2], m[3], m[4]), flush=True)
