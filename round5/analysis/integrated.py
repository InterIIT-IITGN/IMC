"""Integrated backtest of the bot template on REAL R4 live sessions (organiser files): real prices, real winning RFQ prices
(win = our quote strictly better than the field's winner; rivals do not react), positions/fills/limits/fees, true settlement.
Reports PnL, orders, notional and quadratic points vs the actual R4 field (team 3089 replaced by this bot).
Usage: python round5/analysis/integrated.py [sessions] ; params via PARAMS='{"th":0.5}'"""
import sys, os, json, csv, importlib, importlib.util, numpy as np, pandas as pd
sys.path.insert(0, "."); sys.path.insert(0, "round4/analysis")
import rules as R
PS = importlib.import_module("r4.r4_exchange").PRODUCT_SPECS
P = [f"P{i:03d}" for i in range(1, 201)]
def build_module():
    rules = R.parse_rules("r4/r4_settlement_rules.csv"); res = R.resolve(rules)
    X = pd.read_csv("r4/r4_data.csv")[P].values[:1801]; idx = {p: i for i, p in enumerate(P)}
    gsd = []
    for p in P:
        if p in rules:
            legs, c, v = res[p]; f = c + sum(w * X[:, idx[k]] for k, w in legs.items()); gsd.append(round(float((X[:, idx[p]] - f).std()), 4))
        else: gsd.append(0.0)
    ct = {c: 4.0 for c in "AU3P WX2F ZE1K".split()}; ct.update({c: -4.0 for c in "CJ4N DQ2W RT3B".split()})
    rt = ";".join(f"{r['product']}={r['settlement']}" for r in csv.DictReader(open("r4/r4_settlement_rules.csv")) if r['settlement'] != "LAST_PRICE")
    s = open(os.environ.get("TEMPLATE", "round5/strategies/bhavay_r5_v1.template.py")).read().replace("__CONST__", json.dumps({"gsd": gsd, "psd": [round(float(np.diff(X[:, i]).std()), 5) for i in range(200)], "cust_t": ct, "rules": rt}, separators=(",", ":")))
    spec = importlib.util.spec_from_file_location("botr4", "round5/analysis/tmp/bot_r4flavour.py")
    open("round5/analysis/tmp/bot_r4flavour.py", "w").write(s)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
prods = {k: dict(PS[k], tradable_against_exchange=True) for k in P}
fee = np.array([PS[k]["fee_per_unit"] for k in P]); Li = np.array([PS[k]["interval_max_long"] for k in P], float); Le = np.array([PS[k]["max_long"] for k in P], float)
def session(bm, s, **kw):
    ex = pd.read_csv(f"r4/sessions/session_{s}/exchange_prices.csv")[P].values
    sv = pd.read_csv(f"r4/sessions/session_{s}/settlement_value.csv").drop_duplicates("product_id").set_index("product_id").settlement_price.loc[P].values
    rq = pd.read_csv(f"r4/sessions/session_{s}/rfq.csv"); rq = rq[rq.interval_id <= 100]
    D = bm.Dealer(**kw); T = len(ex); pos = np.zeros(200); cash = 0.0; fees = 0.0; orders = 0; notional = 0.0; give = 0.0
    byint = {k: g for k, g in rq.groupby("interval_id")}
    for t in range(T):
        k = t // 10 + 1; closing = t >= T - 3
        market = {"prices": dict(zip(P, ex[t])), "price_version": t, "interval_id": k, "products": prods, "closing": closing}
        port = {"positions": {p: float(v) for p, v in zip(P, pos)}, "pnl": cash + float(pos @ ex[t]) - fees}
        if t % 10 == 0 and k in byint:
            g = byint[k]
            od = [dict(order_id=r.order_id, product_id=r.product_id, side=r.customer_side, quantity=float(r.quantity), customer_id=r.customer_id) for r in g.itertuples()]
            q = D.quote(od, market, port)
            for r in g.itertuples():
                pq = q.get(r.order_id); i = int(r.product_id[1:]) - 1
                won = pq is not None and ((pq < r.fill_price) if r.customer_side == "BUY" else (pq > r.fill_price))
                if won:
                    sg = -1 if r.customer_side == "BUY" else 1       # dealer position change sign
                    pos[i] += sg * r.quantity; cash -= sg * pq * r.quantity; orders += 1; notional += pq * r.quantity
                    give += (ex[t, i] - pq if r.customer_side == "BUY" else pq - ex[t, i]) * r.quantity
                    D.on_customer_result(dict(order_id=r.order_id, traded=True, price=pq, winner="us", quantity=r.quantity))
                else:
                    D.on_customer_result(dict(order_id=r.order_id, traded=False, price=r.fill_price, winner="rival", quantity=r.quantity))
            port = {"positions": {p: float(v) for p, v in zip(P, pos)}, "pnl": cash + float(pos @ ex[t]) - fees}
        for pid, side, qty in D.hedge(market, port):
            i = int(pid[1:]) - 1; sg = 1 if side == "BUY" else -1; hi = Le[i] if closing else Li[i]
            new = pos[i] + sg * qty
            if abs(new) > hi and abs(new) > abs(pos[i]): continue
            pos[i] = new; cash -= sg * qty * ex[t, i]; fees += qty * fee[i]
    pnl = cash + float(pos @ sv) - fees
    pen = float((np.maximum(np.abs(pos) - Le, 0) * np.array([PS[k]["breach_penalty_per_unit"] for k in P])).sum())
    return pnl - pen, orders, notional, give, fees, pen
def points(pnl, notional, orders):
    d = pd.read_csv("r4/scoring.csv"); o = d[d.team != 3089]; N = 23
    f = lambda vals, x: ((N - sum(1 for v in set(vals) if v > x)) / N) ** 2
    a = f(o.mean_pnl, pnl); e = pnl > 0
    return 1000 * a + 500 * f(o.customer_notional, notional) * e + 500 * f(o.customer_orders, orders) * e
if __name__ == "__main__":
    ss = [int(x) for x in sys.argv[1].split(",")] if len(sys.argv) > 1 else [1, 6, 7, 8, 9, 10]
    kw = json.loads(os.environ.get("PARAMS", "{}"))
    if os.environ.get("BOT"):
        sp = importlib.util.spec_from_file_location("extbot", os.environ["BOT"]); bm = importlib.util.module_from_spec(sp); sp.loader.exec_module(bm); kw = kw
    else:
        bm = build_module()
    r = np.array([session(bm, s, **kw) for s in ss]); m = r.mean(axis=0)
    print(kw, "PnL %.0f orders %.0f notional %.2fM give %.0f fees %.0f pen %.0f" % (m[0], m[1], m[2] / 1e6, m[3], m[4], m[5]),
          "| PnL sd %.0f | points vs R4 field: %.0f" % (r[:, 0].std(), points(m[0], m[2] * 100, m[1] * 100)), flush=True)
