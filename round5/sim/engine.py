"""Fast "virtual" session engine for R4/R5 bots: same call order and accounting as the organisers' engine + runner
(rfq/engine.py, rfq/runner.py), no websockets, no wall clock, no 1 s timing (time limits are checked separately).

    res = run_session(K, X, rfqs, bots=[("me", dealer)], field=Field(...), n_int=100, seed=1)

Per interval k (10 price rows):
    row 0: after the previous match: on_market -> quote(new orders) -> on_fill (each customer fill) ->
           on_customer_result (each RFQ) -> hedge                                     [runner.accept_market after_match]
    rows 1..9: quote(active orders) -> hedge                                           [runner.quote_and_hedge]
    end:   interval penalties (during-session limits) -> match RFQs on the row-9 price -> prices step
Final interval: same match, then `close_ticks` closing rows (market["closing"] = True; hedge only), then settlement
penalties (end limits) and settlement at the rand draws.

Exchange trades execute at the current row's price (or the next row's with probability `lag_prob`), fee per unit,
rejected when they take a position further beyond its during-session limit (organisers' worsens_breach).
Customers' hidden limits: U(limit_lo, limit_hi) price units from the reference price at matching.
Rivals: one best-rival price per RFQ from `field` (round5/sim/field.py); the winner among rivals is drawn from the
field's R4 win shares. Several bots in the same session compete with each other and with the field.
"""
import math
import time

import numpy as np

try:
    from rfq.sdk import Exchange
except Exception:  # pragma: no cover
    Exchange = None

TICKS = 10


class Account:
    __slots__ = ("pos", "cash", "fees", "pen", "pen_int", "pen_end", "ct", "cn", "et", "en", "edge_ref", "rejects",
                 "errors", "stopped", "calls", "slow", "cust_by_type", "cust_units", "max_call", "ex_units")

    def __init__(self, n, cash):
        self.pos = np.zeros(n); self.cash = cash; self.fees = 0.0; self.pen = 0.0; self.pen_int = 0.0; self.pen_end = 0.0
        self.ct = 0; self.cn = 0.0; self.et = 0; self.en = 0.0; self.edge_ref = 0.0; self.rejects = 0
        self.errors = []; self.stopped = False; self.calls = 0; self.slow = 0; self.cust_by_type = {}
        self.cust_units = 0.0; self.max_call = 0.0; self.ex_units = 0.0


def _products(K):
    out = {}
    for i, p in enumerate(K.ids):
        s = K.specs[p]
        out[p] = {"product_id": p, "initial_price": None, "tick_size": s["tick_size"], "lot_size": s["lot_size"],
                  "multiplier": 1.0, "tradable_against_exchange": True,
                  "max_long": s.get("max_long"), "max_short": s.get("max_short"),
                  "interval_max_long": s.get("interval_max_long"), "interval_max_short": s.get("interval_max_short"),
                  "breach_penalty_per_unit": s.get("breach_penalty_per_unit", 0.0),
                  "fee_per_unit": s.get("fee_per_unit", 0.0), "fee_rate": 0.0}
    return out


def _excess(pos, lo_long, lo_short):
    return np.maximum(0.0, np.maximum(pos - lo_long, -lo_short - pos))


def run_session(K, X, rfqs, bots, field=None, n_int=100, seed=0, close_ticks=4, cash=100000.0, limit_lo=0.05,
                limit_hi=0.25, lag_prob=0.0, quote_every="tick", time_limit=None, draws=None, types=None,
                detail=False):
    """bots: list of (label, dealer). X: price rows (>= n_int*10 + close_ticks). rfqs: {interval: (cust, prod, side, qty)}
    with customer side +1 BUY / -1 SELL. quote_every: "tick" (as live) or "last" (only on row 9 and row 0: faster,
    equivalent for bots whose quote does not depend on the tick within the interval)."""
    rng = np.random.default_rng(seed)
    tie = np.random.default_rng(seed + 2)
    n = K.n; ids = K.ids
    products = _products(K)
    for i, p in enumerate(ids):
        products[p]["initial_price"] = float(X[0, i])
    acc = {lab: Account(n, cash) for lab, _ in bots}
    dealers = dict(bots)
    names = {lab: f"dealer_{lab}" for lab, _ in bots}
    if draws is None:
        draws = K.draw(rng)
    rows_total = n_int * TICKS + close_ticks
    X = X[:rows_total] if len(X) >= rows_total else np.vstack([X, np.repeat(X[-1:], rows_total - len(X), 0)])
    int_long, int_short = K.int_long, K.int_short
    tick = K.tick
    rival_tally = {}          # team -> [orders, notional, subsidy cost]
    log = [] if detail else None
    field_cost = 0.0

    def call(lab, method, *args):
        a = acc[lab]
        if a.stopped:
            return None
        f = getattr(dealers[lab], method, None)
        if f is None:
            return None
        t0 = time.perf_counter()
        try:
            out = f(*args)
        except Exception as exc:  # the live runner disconnects the dealer
            a.stopped = True; a.errors.append(f"{method}: {type(exc).__name__}: {exc}")
            return None
        dt = time.perf_counter() - t0
        a.calls += 1; a.max_call = max(a.max_call, dt)
        if time_limit and dt > time_limit:
            a.slow += 1
        return out

    def portfolio(lab, row, k):
        a = acc[lab]
        eq = a.cash + float(a.pos @ X[row])
        return {"type": "portfolio", "cash": a.cash, "positions": dict(zip(ids, a.pos.tolist())),
                "customer_trades": a.ct, "exchange_trades": a.et, "customer_notional": a.cn,
                "exchange_notional": a.en, "fees_paid": a.fees, "penalties_paid": a.pen,
                "equity": eq, "pnl": eq - cash, "interval_id": k, "price_version": row + 1}

    def market(row, k, orders, closing):
        return {"type": "market", "interval_id": k, "price_version": row + 1,
                "prices": dict(zip(ids, X[row].tolist())), "interval_seconds": 5.0, "closes_at": None,
                "closing": closing, "active_orders": orders, "products": products}

    def do_trades(lab, trades, row):
        a = acc[lab]
        if not trades:
            return
        price_row = row
        if lag_prob and rng.random() < lag_prob and row + 1 < rows_total:
            price_row = row + 1
        for tr in trades:
            try:
                if isinstance(tr, dict):
                    pid, side, q = tr.get("product_id"), tr.get("side"), tr.get("quantity")
                    lim = tr.get("limit_price")
                else:
                    pid, side, q = tr[0], tr[1], tr[2]
                    lim = tr[3] if len(tr) > 3 else None
                q = float(q)
                if not q:
                    continue
                i = K.idx[str(pid)]
            except Exception:
                a.rejects += 1; continue
            if side not in ("BUY", "SELL") or not (q > 0) or not math.isfinite(q) or abs(q / K.lot[i] - round(q / K.lot[i])) > 1e-9:
                a.rejects += 1; continue
            sg = q if side == "BUY" else -q
            p0 = a.pos[i]
            ex0 = max(0.0, p0 - int_long[i], -int_short[i] - p0)
            ex1 = max(0.0, p0 + sg - int_long[i], -int_short[i] - p0 - sg)
            if ex1 > ex0 + 1e-12:
                a.rejects += 1; continue
            px = X[price_row, i]
            if lim is not None and (px > lim if side == "BUY" else px < lim):
                a.rejects += 1; continue
            fee = q * K.fee[i]
            a.cash -= sg * px + fee; a.pos[i] = p0 + sg; a.fees += fee; a.et += 1; a.en += q * px; a.ex_units += q
            if log is not None:
                log.append(("ex", lab, row, i, sg, px, fee))

    def orders_public(k):
        cust, prod, side, qty = rfqs.get(k, ((), (), (), ()))
        return [{"order_id": f"r{k}-{j+1}", "customer_id": str(cust[j]), "product_id": ids[prod[j]],
                 "side": "BUY" if side[j] > 0 else "SELL", "quantity": float(qty[j]), "expires_interval": k}
                for j in range(len(qty))]

    def collect_quotes(lab, out, quotes, valid):
        if not out or not isinstance(out, dict):
            return
        q = quotes.setdefault(lab, {})
        for oid, pr in out.items():
            j = valid.get(oid)
            if j is None:
                continue
            if pr is None:
                q.pop(oid, None); continue
            try:
                pr = float(pr)
            except Exception:
                continue
            if not (pr > 0) or not math.isfinite(pr):
                continue
            i = prod_k[j]
            t = tick[i]
            if abs(pr / t - round(pr / t)) > 1e-6:
                acc[lab].rejects += 1; continue
            q[oid] = pr

    def handle_call(lab, method, row, *args):
        if not hasattr(dealers[lab], method):
            return
        actions = []
        call(lab, method, *args, Exchange(actions) if Exchange else None)
        tr = [(x["product_id"], x["side"], x["quantity"]) for x in actions if x.get("type") == "trade"]
        if tr:
            do_trades(lab, tr, row)

    # ---------------- session loop ----------------
    k = 1
    orders = orders_public(1)
    prod_k = rfqs.get(1, ((), (), (), ()))[1]
    valid = {o["order_id"]: j for j, o in enumerate(orders)}
    quotes = {}
    row = 0
    m = market(row, k, orders, False)
    for lab, _ in bots:
        pf = portfolio(lab, row, k)
        handle_call(lab, "on_market", row, m, pf)
        if orders:
            collect_quotes(lab, call(lab, "quote", orders, m, pf), quotes, valid)
        do_trades(lab, call(lab, "hedge", m, portfolio(lab, row, k)), row)
    while True:
        for j in range(1, TICKS):
            row = (k - 1) * TICKS + j
            m = market(row, k, orders, False)
            for lab, _ in bots:
                if acc[lab].stopped:
                    continue
                if orders and (quote_every == "tick" or j == TICKS - 1):
                    collect_quotes(lab, call(lab, "quote", orders, m, portfolio(lab, row, k)), quotes, valid)
                do_trades(lab, call(lab, "hedge", m, portfolio(lab, row, k)), row)
        # ---- advance: penalties at the boundary (during-session limits), then matching on the current price
        row = k * TICKS - 1
        for lab, _ in bots:
            a = acc[lab]
            ex = _excess(a.pos, int_long, int_short)
            ch = float(ex @ K.pen)
            if ch:
                a.cash -= ch; a.pen += ch; a.pen_int += ch
        ref = X[row]
        cust, prod, side, qty = rfqs.get(k, ((), (), (), ()))
        nq = len(qty)
        fills = {lab: [] for lab, _ in bots}
        results = []
        if nq:
            off = rng.uniform(limit_lo, limit_hi, nq)
            rp, rteam, rsub = field.best(ref[prod], prod, qty, side, k, rng) if field is not None else (None, None, None)
            for jj, o in enumerate(orders):
                i = prod[jj]; buy = side[jj] > 0
                best, who = None, []
                for lab, _ in bots:
                    pr = quotes.get(lab, {}).get(o["order_id"])
                    if pr is None:
                        continue
                    lim = ref[i] + off[jj] if buy else ref[i] - off[jj]
                    if (pr > lim) if buy else (pr < lim):
                        continue
                    if best is None or (pr < best if buy else pr > best):
                        best, who = pr, [lab]
                    elif pr == best:
                        who.append(lab)
                rival = None
                if rp is not None:
                    r = rp[jj]
                    lim = ref[i] + off[jj] if buy else ref[i] - off[jj]
                    if not ((r > lim) if buy else (r < lim)):
                        rival = r
                win_lab = None
                if best is not None and (rival is None or (best < rival if buy else best > rival)):
                    win_lab = who[0] if len(who) == 1 else who[int(tie.integers(len(who)))]
                elif best is not None and rival is not None and best == rival:
                    pool = who + ["__field__"]
                    w = pool[int(tie.integers(len(pool)))]
                    win_lab = None if w == "__field__" else w
                if win_lab is not None:
                    fills[win_lab].append((jj, best))
                    results.append((o, names[win_lab], best))
                elif rival is not None:
                    t = rteam[jj]
                    tl = rival_tally.setdefault(t, [0, 0.0, 0.0])
                    tl[0] += 1; tl[1] += qty[jj] * rival; tl[2] += qty[jj] * rsub[jj]
                    field_cost += qty[jj] * rsub[jj]
                    results.append((o, f"dealer_{t}", rival))
                else:
                    results.append((o, None, None))
        final = k == n_int
        # ---- prices step; fills at quote prices (customer trades: no fee)
        row += 1
        for lab, _ in bots:
            a = acc[lab]
            for jj, pr in fills[lab]:
                i = prod[jj]; q = qty[jj]; sg = -q if side[jj] > 0 else q      # customer BUY -> dealer sells
                a.cash -= sg * pr; a.pos[i] += sg; a.ct += 1; a.cn += q * pr; a.cust_units += q
                a.edge_ref += -sg * (pr - ref[i])
                ty = (types or {}).get(str(cust[jj]), "normal")
                b = a.cust_by_type.setdefault(ty, [0, 0.0, 0.0])
                b[0] += 1; b[1] += q; b[2] += -sg * (pr - ref[i])
                if log is not None:
                    log.append(("cu", lab, row, i, sg, pr, str(cust[jj])))
        if not final:
            k += 1
            orders = orders_public(k)
            prod_k = rfqs.get(k, ((), (), (), ()))[1]
            valid = {o["order_id"]: j for j, o in enumerate(orders)}
            quotes = {}
        else:
            orders = []
        m = market(row, k, orders, final)
        for lab, _ in bots:
            if acc[lab].stopped:
                continue
            pf = portfolio(lab, row, k)
            handle_call(lab, "on_market", row, m, pf)
            if orders:
                collect_quotes(lab, call(lab, "quote", orders, m, pf), quotes, valid)
            for jj, pr in fills[lab]:
                fill = {"type": "fill", "dealer_id": names[lab], "product_id": ids[prod[jj]],
                        "side": "SELL" if side[jj] > 0 else "BUY", "quantity": float(qty[jj]), "price": pr, "fee": 0.0,
                        "source": "customer", "counterparty": "customer", "interval_id": k - (0 if final else 1),
                        "price_version": row + 1, "order_id": f"r{k - (0 if final else 1)}-{jj+1}",
                        "customer_id": str(cust[jj])}
                handle_call(lab, "on_fill", row, fill, portfolio(lab, row, k))
            if hasattr(dealers[lab], "on_customer_result"):
                for o, w, pr in results:
                    call(lab, "on_customer_result", {"type": "customer_result", "order_id": o["order_id"],
                                                     "interval_id": o["expires_interval"], "winner": w, "price": pr,
                                                     "quantity": o["quantity"], "product_id": o["product_id"],
                                                     "status": "filled" if w else "expired", "traded": w == names[lab]})
            do_trades(lab, call(lab, "hedge", m, portfolio(lab, row, k)), row)
        if final:
            break
    # ---- closing window: hedge only, closing = True
    for j in range(1, close_ticks):
        row = n_int * TICKS + j
        m = market(row, k, [], True)
        for lab, _ in bots:
            if not acc[lab].stopped:
                do_trades(lab, call(lab, "hedge", m, portfolio(lab, row, k)), row)
    last = X[row]
    S = K.settle(last, draws)
    out = {}
    for lab, _ in bots:
        a = acc[lab]
        ex = _excess(a.pos, K.end_long, K.end_short)
        ch = float(ex @ K.pen)
        a.cash -= ch; a.pen += ch; a.pen_end += ch
        value = float(a.pos @ S)
        pnl = a.cash + value - cash
        out[lab] = {"pnl": pnl, "fees": a.fees, "penalties": a.pen, "pen_interval": a.pen_int, "pen_end": a.pen_end,
                    "cust_trades": a.ct, "cust_notional": a.cn, "cust_units": a.cust_units, "edge_ref": a.edge_ref,
                    "ex_trades": a.et, "ex_units": a.ex_units, "rejects": a.rejects, "errors": a.errors,
                    "stopped": a.stopped, "calls": a.calls, "max_call": a.max_call, "slow": a.slow,
                    "by_type": a.cust_by_type, "final_pos": a.pos.copy(),
                    "settle_rand": float(a.pos @ (S - K.settle(last, K.rand_mid))) if len(draws) else 0.0}
    res = {"dealers": out, "rivals": rival_tally, "draws": draws, "settle": S, "field_cost": field_cost,
           "n_rfq": sum(len(v[3]) for v in rfqs.values() if v is not None)}
    if log is not None:
        res["log"] = log
    return res
