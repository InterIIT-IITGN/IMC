"""Fast Round 6 session engine (no websockets, no wall clock). Rules from r6/note.md; call order from the R5 engine.

Per interval k (rows r0 = 10(k-1) .. r0+9):
    row r0  : on_customer_result for the previous match -> quote(new orders) -> hedge
    rows 1-9: impact decays, fair moves -> [quote(active orders) on every row if quote_every='tick', else row 9 only]
              -> hedge
    end     : match on the FAIR price of row r0+9 (customers ignore dealers' impact), fills (max-risk check after each),
              interval checkpoint (product interval_max_long/short and group interval_limit)
After the final interval: `close_ticks` rows with market["closing"] = True (hedge only), then settlement on the fair
price `settle_delay` intervals after the last closing row (formulas on the settled legs, no gap), session checkpoint.

Exchange trades walk a shared book: lot i of n fills at S*e^(+-i/k), S = fair*e^I with I the outstanding log impact
(sum over all dealers' trades, capped at +-cap); the order fills at the average plus fee_rate x notional. Each trade's
impact decays with its own lognormal half-life (mean impact_half_life, sigma `hl_sigma`). Trading an independent product
moves formula products on it by `damping` x their log sensitivity x the move. Nothing is rejected for limits; every
trade/fill that leaves a product or group beyond max_risk is a breach (+ penalty per unit beyond); more than
MAX_BREACHES halts the dealer (quotes ignored, trades rejected, not called any more).

Rival field (`Field`): one best rival quote per RFQ, in bps through/away from fair by customer type.
"""
import math
import time

import numpy as np

TICKS = 10


class Field:
    """Best rival price per RFQ as fair x (1 +- b/1e4) for a customer BUY/SELL, b in bps (negative = through fair).
    `spec` maps customer type ('smart' / 'dumb' / 'neutral') -> (p_quote, lo_bps, hi_bps). Rivals know the types
    only if `informed`; otherwise every customer uses spec['neutral']."""
    SCENARIOS = {
        "none": {"smart": (0, 0, 0), "dumb": (0, 0, 0), "neutral": (0, 0, 0)},
        "naive": {"smart": (0.9, 4, 15), "dumb": (0.9, 4, 15), "neutral": (0.9, 4, 15)},
        "tight": {"smart": (0.9, 1, 8), "dumb": (0.9, 1, 8), "neutral": (0.9, 1, 8)},
        "informed": {"smart": (0.5, 10, 25), "dumb": (1.0, -10, 2), "neutral": (0.9, 1, 8)},
        "fierce": {"smart": (0.6, 4, 15), "dumb": (1.0, -18, -4), "neutral": (1.0, -3, 4)},
        "brutal": {"smart": (0.8, 0, 8), "dumb": (1.0, -25, -8), "neutral": (1.0, -6, 1)},
        # R5-like flow buyers: every RFQ quoted through fair (8914/8511/4389 won 30-40% of R5's RFQs this way)
        "war": {"smart": (1.0, -6, 4), "dumb": (1.0, -30, -10), "neutral": (1.0, -15, -3)},
    }

    def __init__(self, name="informed", types=None, seed=0, scale=1.0):
        self.spec = self.SCENARIOS[name] if isinstance(name, str) else name
        self.types = types or {}
        self.rng = np.random.default_rng(seed + 7919)
        self.scale = scale

    def best(self, order, fair):
        t = self.types.get(order["customer_id"], "neutral")
        pq, lo, hi = self.spec.get(t, self.spec["neutral"])
        if pq <= 0 or self.rng.random() >= pq:
            return None
        b = self.rng.uniform(lo, hi) * self.scale
        return fair * (1 + b / 1e4) if order["side"] == "BUY" else fair * (1 - b / 1e4)


def customer_types(roster, thr=0.02):
    return {c: ("smart" if x > 0.5 + thr else "dumb" if x < 0.5 - thr else "neutral") for c, x in roster.items()}


class Account:
    def __init__(self, n, ng):
        self.pos = np.zeros(n); self.cash = 0.0; self.fees = 0.0
        self.pen_int = 0.0; self.pen_end = 0.0; self.pen_mr = 0.0; self.gpen_int = 0.0; self.gpen_end = 0.0
        self.breaches = 0; self.halted = False; self.halt_interval = None
        self.n_fill = 0; self.notional = 0.0; self.units = 0.0; self.edge_fair = 0.0
        self.by_cust = {}            # customer -> [fills, units, notional, edge vs fair at match, markout 5 int]
        self.ex_units = 0.0; self.ex_notional = 0.0; self.impact_cost = 0.0; self.n_trades = 0
        self.errors = []; self.max_call = 0.0; self.calls = 0; self.slow = 0
        self.traded = set(); self.breach_log = []
        self.fills = []              # (interval, product idx, signed qty, price, fair)


class ImpactBook:
    """Outstanding log impact per product: one entry per trade (own random half-life), preallocated arrays.
    Cross-impact of an independent leg on its formula products (damping x sensitivity x move) is pooled per product
    and decays with that product's mean half-life (it is ~1% of the move)."""

    def __init__(self, K, rng, cap=(0.003, 0.012), hl_sigma=0.4, damping=0.01, cap_mult=1.0):
        self.K = K; self.rng = rng; self.hl_sigma = hl_sigma; self.damping = damping
        n = len(K.products)
        lk = np.log(K.liq)
        lo, hi = lk.min(), lk.max()
        # smaller cap for more liquid products (log-linear in k between the two ends)
        self.cap = (cap[1] + (cap[0] - cap[1]) * (lk - lo) / max(hi - lo, 1e-9)) * cap_mult
        self.cap_n = 1024
        self.amp = np.zeros(self.cap_n); self.dec = np.ones(self.cap_n); self.prod = np.zeros(self.cap_n, dtype=int)
        self.m = 0
        self.I = np.zeros(n)
        self.pool = np.zeros(n)                      # pooled cross-impact
        self.pool_dec = 0.5 ** (0.5 / K.hl)
        self.beta = None

    def step(self):
        m = self.m
        if m:
            a = self.amp[:m]; a *= self.dec[:m]
            keep = np.abs(a) > 1e-9
            if not keep.all():
                k = int(keep.sum())
                self.amp[:k] = a[keep]; self.dec[:k] = self.dec[:m][keep]; self.prod[:k] = self.prod[:m][keep]
                self.m = m = k
            I = np.bincount(self.prod[:m], self.amp[:m], minlength=len(self.I))
        else:
            I = np.zeros(len(self.I))
        if self.damping:
            self.pool *= self.pool_dec
            I = I + self.pool
        self.I = I

    def _add(self, i, a, hl_mean):
        s = self.hl_sigma
        hl = hl_mean * math.exp(self.rng.normal() * s - s * s / 2)
        if self.m >= self.cap_n:
            self.cap_n *= 2
            for name, fill in (("amp", 0.0), ("dec", 1.0), ("prod", 0)):
                old = getattr(self, name)
                new = np.full(self.cap_n, fill, dtype=old.dtype); new[:len(old)] = old
                setattr(self, name, new)
        self.amp[self.m] = a; self.dec[self.m] = 0.5 ** (0.5 / hl); self.prod[self.m] = i
        self.m += 1
        self.I[i] += a

    def execute(self, i, side, n, fair):
        """Walk the book for n lots of product i; returns (average price, new impact added)."""
        K = self.K
        k = K.liq[i]; cap = self.cap[i]; I0 = self.I[i]
        sgn = 1.0 if side == "BUY" else -1.0
        steps = I0 + sgn * np.arange(1, int(n) + 1) / k
        steps = np.clip(steps, -cap, cap)
        # lots beyond the cap fill at the capped price
        avg = fair * float(np.exp(steps).mean())
        added = float(steps[-1] - I0)
        if added != 0.0:
            self._add(i, added, K.hl[i])
            if K.indep[i] and self.damping and self.beta is not None:
                col = K.iidx[K.products[i]]
                b = self.beta[:, col].copy(); b[i] = 0.0
                d = self.damping * b * added
                self.pool += d; self.I += d
        return avg, added


def run_session(K, S, bots, field=None, seed=0, quote_every="last", cap=(0.003, 0.012), cap_mult=1.0, hl_sigma=0.4,
                damping=0.01, max_breaches=10, roster_types=None, record=False, horizon=5, rival_impact=None,
                time_calls=False, broadcast=True, cheat=False, version_on_trade=False, order_mode="random",
                latency=0.0, stale=0.0):
    """bots: list of (label, dealer). Returns {label: summary dict}.
    order_mode: 'random' = dealers are called and their trades arrive in a random order each row; 'fixed' = in the
    order of `bots` (the first is the fastest), e.g. to test a bot that is always last."""
    rng = np.random.default_rng(seed + 104729)
    tie_rng = np.random.default_rng(seed + 15485863)
    n = len(K.products); ng = len(K.groups)
    book = ImpactBook(K, rng, cap, hl_sigma, damping, cap_mult)
    fair0 = S.fair[0]
    book.beta = K.W * fair0[K.indep][None, :] / fair0[:, None]
    acc = {lab: Account(n, ng) for lab, _ in bots}
    dealers = dict(bots)
    products = {p: {**K.specs[p], "product_id": p, "tradable_against_exchange": True} for p in K.products}
    events_public = [e["public"] for e in S.events]
    round_info = dict(K.round); round_info["NUM_INTERVALS"] = S.n_int
    pending_results = {lab: [] for lab in dealers}
    pre_pos = {lab: None for lab in dealers}         # positions before the last match (what on_market() sees live)
    quotes = {}            # order_id -> {lab: price}
    types = roster_types or {}
    version = [0]
    screen = [None]

    def screen_prices(row):
        P = S.fair[row] * np.exp(book.I)
        return np.round(P / K.tick) * K.tick

    def prices_dict(row):
        if screen[0] is None:
            P = screen_prices(row)
            screen[0] = dict(zip(K.products, P.tolist()))
        return screen[0]

    def portfolio(lab, k):
        a = acc[lab]
        pos = {K.products[i]: float(a.pos[i]) for i in a.traded}
        return {"type": "portfolio", "positions": pos, "cash": a.cash, "breaches": a.breaches, "breach_count": a.breaches,
                "interval_id": k, "fees_paid": a.fees, "penalties_paid": a.pen_int + a.pen_end + a.pen_mr + a.gpen_int}

    def portfolio_pre(lab, k):
        a = acc[lab]
        pp = pre_pos[lab] if pre_pos[lab] is not None else a.pos
        pos = {K.products[i]: float(pp[i]) for i in a.traded}
        return {"type": "portfolio", "positions": pos, "cash": a.cash, "breaches": a.breaches, "breach_count": a.breaches,
                "interval_id": k, "fees_paid": a.fees, "penalties_paid": a.pen_int + a.pen_end + a.pen_mr + a.gpen_int}

    def market(row, k, orders, closing):
        return {"type": "market", "interval_id": k, "price_version": version[0], "prices": dict(prices_dict(row)),
                "closing": closing, "active_orders": orders, "products": products, "events": events_public,
                "round": round_info, "groups": K.groups, "interval_seconds": 5.0,
                "_fair_true": dict(zip(K.products, S.fair[row].tolist())) if cheat else None}

    def call(lab, method, *args):
        a = acc[lab]
        if a.halted:
            return None
        t0 = time.perf_counter() if time_calls else 0.0
        try:
            out = getattr(dealers[lab], method)(*args)
        except Exception as exc:  # a live exception disconnects the dealer; here we record and continue
            a.errors.append(f"{method}: {exc!r}")
            out = None
        if time_calls:
            dt = time.perf_counter() - t0
            a.max_call = max(a.max_call, dt); a.calls += 1; a.slow += dt > 1.0
        return out

    def max_risk_check(lab, i, src="?", k=0, row=0):
        a = acc[lab]
        hit = 0
        x = abs(a.pos[i]) - K.max_risk[i]
        if x > 1e-9:
            hit += 1; a.pen_mr += x * K.mr_pen[i]; a.cash -= x * K.mr_pen[i]
        gs = np.nonzero(K.G[:, i])[0]
        if len(gs):
            gp = K.G[gs] @ a.pos
            ex = np.abs(gp) - K.g_mr[gs]
            for g, e in zip(gs, ex):
                if e > 1e-9:
                    hit += 1; a.pen_mr += e * K.g_mr_pen[g]; a.cash -= e * K.g_mr_pen[g]
        if hit:
            a.breach_log.append((k, row, src, K.products[i], float(a.pos[i]), float(K.max_risk[i]),
                                 [int(g) for g in gs if abs(K.G[g] @ a.pos) > K.g_mr[g] + 1e-9]))
            a.breaches += hit
            if a.breaches > max_breaches and not a.halted:
                a.halted = True

    def do_trades(lab, trades, row, k):
        a = acc[lab]
        done = []
        if not trades or a.halted:
            return done
        for tr in trades:
            if a.halted:
                break
            try:
                if isinstance(tr, dict):
                    p, side, q, lim = tr.get("product_id"), tr.get("side"), tr.get("quantity"), tr.get("limit_price")
                else:
                    p, side, q = tr[0], tr[1], tr[2]; lim = tr[3] if len(tr) > 3 else None
                i = K.idx[p]; q = float(q)
                if q <= 0 or side not in ("BUY", "SELL") or abs(q - round(q)) > 1e-9:
                    continue
            except Exception as exc:
                a.errors.append(f"bad trade {tr!r}: {exc!r}")
                continue
            fair = S.fair[row, i]
            # limit price is compared with the average fill (simulate before committing)
            if lim is not None:
                kk = K.liq[i]; cp = book.cap[i]; sg = 1 if side == "BUY" else -1
                st = np.clip(book.I[i] + sg * np.arange(1, int(q) + 1) / kk, -cp, cp)
                avg_try = fair * float(np.exp(st).mean())
                if (side == "BUY" and avg_try > lim) or (side == "SELL" and avg_try < lim):
                    continue
            avg, _ = book.execute(i, side, q, fair)
            fee = K.fee_rate[i] * avg * q + K.fee_unit[i] * q
            sg = 1.0 if side == "BUY" else -1.0
            a.pos[i] += sg * q; a.cash -= sg * avg * q + fee; a.fees += fee; a.traded.add(i)
            a.ex_units += q; a.ex_notional += avg * q; a.n_trades += 1
            a.impact_cost += sg * (avg - fair) * q
            done.append({"product_id": p, "side": side, "quantity": q, "price": avg})
            max_risk_check(lab, i, "exchange", k, row)
            screen[0] = None
            if version_on_trade:
                version[0] += 1
        # live, every trade batch is acknowledged with its executions (the runner then calls on_ack)
        if hasattr(dealers[lab], "on_ack") and not a.halted:
            call(lab, "on_ack", {"type": "ack", "status": "accepted", "executions": done})
        return done

    def checkpoint(lab, final):
        a = acc[lab]
        if final:
            lo_l, lo_s, gl, pen_attr, gpen_attr = K.max_long, K.max_short, K.g_lim, "pen_end", "gpen_end"
        else:
            lo_l, lo_s, gl, pen_attr, gpen_attr = K.imax_long, K.imax_short, K.g_ilim, "pen_int", "gpen_int"
        ex = np.maximum(a.pos - lo_l, 0) + np.maximum(-a.pos - lo_s, 0)
        c = float(ex @ K.pen)
        gp = K.G @ a.pos
        gex = np.maximum(np.abs(gp) - gl, 0)
        gc = float(gex @ K.g_pen)
        setattr(a, pen_attr, getattr(a, pen_attr) + c); setattr(a, gpen_attr, getattr(a, gpen_attr) + gc)
        a.cash -= c + gc

    # latency model (live runner): the row-0 batch from on_market() lands after quote(); a hedge batch is late with
    # probability `latency` (lands on the next row, after that row's on_market()/quote(), before its hedge()); a late batch
    # is rejected whole (STALE_PRICE) with probability `stale`
    lat_rng = np.random.default_rng(seed + 424242)
    om_items = {}; deferred = {}

    def land_late(lab, row, k):
        if om_items.get(lab):
            do_trades(lab, om_items.pop(lab), row, k)
        if deferred.get(lab):
            tr = deferred.pop(lab)
            if lat_rng.random() < stale:
                if hasattr(dealers[lab], "on_ack") and not acc[lab].halted:
                    call(lab, "on_ack", {"type": "ack", "status": "rejected", "code": "STALE_PRICE"})
            else:
                do_trades(lab, tr, row, k)

    trace = [] if record else None
    for k in range(1, S.n_int + 1):
        r0 = TICKS * (k - 1)
        orders = S.orders.get(k, [])
        public = [{kk: v for kk, v in o.items() if kk != "limit_bps"} for o in orders]
        for row in range(r0, r0 + TICKS):
            if row > 0:
                # every new row (including the first row after a match) is a new tick: impact decays, version moves
                book.step(); screen[0] = None; version[0] += 1
            if rival_impact is not None:
                rival_impact(book, S, row, k, rng)
            # phase A: every dealer sees the pure tick (random order); its trades are collected, not executed yet
            order_labs = list(dealers)
            if len(order_labs) > 1 and order_mode == "random":
                order_labs = [order_labs[j] for j in rng.permutation(len(order_labs))]
            collected = []
            if row == r0:
                # the runner calls on_market() first on a new market (before quote(), the fills and the results), with
                # the portfolio from before the match; its trades go out at once, in arrival order
                for lab in order_labs:
                    if acc[lab].halted or not hasattr(dealers[lab], "on_market"):
                        continue
                    out = call(lab, "on_market", market(row, k, public, False), portfolio_pre(lab, k), None)
                    items = []
                    for act in out or []:
                        if isinstance(act, dict) and act.get("type") == "trades":
                            items += list(act.get("trades") or [])
                    if latency > 0:
                        om_items[lab] = items
                    else:
                        do_trades(lab, items, row, k)
                    pre_pos[lab] = None
            for lab in order_labs:
                if acc[lab].halted:
                    continue
                if row == r0:
                    for res in pending_results[lab]:
                        call(lab, "on_customer_result", res)
                    pending_results[lab] = []
                do_quote = (row == r0 and public) or (public and (quote_every == "tick" or row == r0 + TICKS - 1))
                if do_quote:
                    m = market(row, k, public, False)
                    out = call(lab, "quote", public, m, portfolio(lab, k))
                    if isinstance(out, dict):
                        for oid, px in out.items():
                            d = quotes.setdefault(oid, {})
                            if px is None:
                                d.pop(lab, None)
                            else:
                                try:
                                    px = float(px)
                                    if math.isfinite(px) and px > 0:
                                        d[lab] = px
                                except Exception:
                                    pass
                if latency > 0:
                    land_late(lab, row, k)
                m = market(row, k, public, False)
                collected.append((lab, call(lab, "hedge", m, portfolio(lab, k))))
            # phase B: trades arrive in random order; after each batch every other dealer gets the price update
            # (same price_version: impact updates do not count as new ticks) and may react once
            inflight = {lab for lab, trades in collected if trades}
            missed = set()          # in-flight dealers that saw an update they could not act on (runner: hedge_wanted)
            for lab, trades in collected:
                if not trades:
                    continue
                if latency > 0 and lat_rng.random() < latency:
                    deferred[lab] = trades; inflight.discard(lab)
                    continue
                do_trades(lab, trades, row, k)
                inflight.discard(lab)
                if len(dealers) > 1 and broadcast:
                    # the deferred hedge() of the runner: once its trades are acknowledged the dealer is called again
                    if lab in missed and not acc[lab].halted:
                        missed.discard(lab)
                        m = market(row, k, public, False)
                        do_trades(lab, call(lab, "hedge", m, portfolio(lab, k)), row, k)
                    for other in order_labs:
                        if other == lab or acc[other].halted:
                            continue
                        if other in inflight:
                            missed.add(other)
                            continue
                        m = market(row, k, public, False)
                        do_trades(other, call(other, "hedge", m, portfolio(other, k)), row, k)
        # ---- match on the fair price of the last row
        row = r0 + TICKS - 1
        results = []
        for lab in dealers:
            pre_pos[lab] = acc[lab].pos.copy()
        for o in orders:
            i = K.idx[o["product_id"]]; fair = S.fair[row, i]; buy = o["side"] == "BUY"
            lim = fair * (1 + o["limit_bps"] / 1e4) if buy else fair * (1 - o["limit_bps"] / 1e4)
            elig = {}
            for lab, px in quotes.get(o["order_id"], {}).items():
                if acc[lab].halted:
                    continue
                if (buy and px <= lim) or (not buy and px >= lim):
                    elig[lab] = px
            rival = field.best(o, fair) if field is not None else None
            if rival is not None and ((buy and rival <= lim) or (not buy and rival >= lim)):
                rival = round((math.ceil(rival / K.tick[i] - 1e-9) if buy else math.floor(rival / K.tick[i] + 1e-9)) * K.tick[i], 10)
                elig["__field__"] = rival
            winner, best = None, None
            if elig:
                best = min(elig.values()) if buy else max(elig.values())
                tied = sorted(lab for lab, px in elig.items() if px == best)
                winner = tied[int(tie_rng.integers(len(tied)))]
            if winner is not None and winner != "__field__":
                a = acc[winner]; q = o["quantity"]; sg = -1.0 if buy else 1.0
                a.pos[i] += sg * q; a.cash -= sg * best * q; a.traded.add(i)
                a.n_fill += 1; a.notional += best * q; a.units += q
                e = (best - fair) * q if buy else (fair - best) * q
                a.edge_fair += e
                fut = S.fair[min(r0 + TICKS * horizon, S.rows - 1), i]
                mk = sg * (fut - fair) * q
                c = a.by_cust.setdefault(o["customer_id"], [0, 0.0, 0.0, 0.0, 0.0])
                c[0] += 1; c[1] += q; c[2] += best * q; c[3] += e; c[4] += mk
                if record:
                    a.fills.append((k, i, sg * q, best, fair))
                max_risk_check(winner, i, "customer", k, row)
            for lab in dealers:
                pending_results[lab].append({"type": "customer_result", "order_id": o["order_id"], "interval_id": k,
                                             "product_id": o["product_id"], "customer_id": o["customer_id"],
                                             "side": o["side"], "quantity": o["quantity"],
                                             "price": best, "traded": winner == lab, "winner": winner,
                                             "status": "filled" if winner is not None else "expired"})
        quotes = {}
        for lab in dealers:
            checkpoint(lab, final=False)
        if record:
            trace.append({lab: acc[lab].pos.copy() for lab in dealers})
    # ---- closing window: hedge only
    last = TICKS * S.n_int
    for row in range(last, last + S.close_ticks):
        book.step(); screen[0] = None; version[0] += 1
        for lab in dealers:
            if acc[lab].halted:
                continue
            if row == last:
                for res in pending_results[lab]:
                    call(lab, "on_customer_result", res)
                pending_results[lab] = []
                if latency > 0:
                    land_late(lab, row, S.n_int)
            m = market(row, S.n_int, [], True)
            do_trades(lab, call(lab, "hedge", m, portfolio(lab, S.n_int)), row, S.n_int)
    srow = min(last + S.close_ticks - 1 + TICKS * S.settle_delay, S.rows - 1)
    settle_ind = S.fair[srow, K.indep]
    settle = K.W @ settle_ind
    out = {}
    for lab in dealers:
        a = acc[lab]
        checkpoint(lab, final=True)
        pnl = a.cash + float(a.pos @ settle)
        # decomposition: customer edge vs fair at match, fees, penalties; the rest is inventory P&L (mark to settlement)
        pen = a.pen_int + a.pen_end + a.pen_mr + a.gpen_int + a.gpen_end
        out[lab] = {"pnl": pnl, "n_fill": a.n_fill, "notional": a.notional, "units": a.units, "edge_fair": a.edge_fair,
                    "fees": a.fees, "impact_cost": a.impact_cost, "pen_int": a.pen_int + a.gpen_int,
                    "pen_end": a.pen_end + a.gpen_end, "pen_mr": a.pen_mr, "breaches": a.breaches, "breach_log": a.breach_log, "halted": a.halted,
                    "inventory_pnl": pnl - a.edge_fair + a.fees + pen + a.impact_cost,
                    "ex_units": a.ex_units, "ex_notional": a.ex_notional, "n_trades": a.n_trades,
                    "by_cust": a.by_cust, "errors": a.errors[:5], "n_errors": len(a.errors),
                    "max_call": a.max_call, "slow": a.slow, "end_pos_abs": float(np.abs(a.pos).sum())}
        if record:
            out[lab]["trace"] = trace; out[lab]["fills"] = a.fills
    return out
