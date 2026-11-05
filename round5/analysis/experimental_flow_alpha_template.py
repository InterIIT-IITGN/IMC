"""iit_3089 Round 5 dealer (bhavay_r5_v1).

Three parts, all numpy/stdlib only, no file access:
 1. Formula-gap book. Fair value of every formula product = its settlement formula resolved down to the
    base (LAST_PRICE) products, rand() at its mean. Hold the full during-session limit in the direction
    of the gap once it exceeds a threshold (hysteresis: keep the side until the opposite threshold is
    crossed). In the closing window go to the end-of-session limit on the sign of the gap.
 2. Base-product flow book. Smart-minus-dumb signed customer flow, mapped through the resolved formulas
    onto the base products and decayed, sets a +-limit position on each base product. Customer types
    are learned online from 30-tick markouts (prior from the training history).
 3. Selective customer-flow buying under a budget. Winning prices are public after each RFQ, so the cost of
    winning is learned online (recursive least squares on log cost per order). RFQs are ranked by
    (1/O + notional/V) / cost and only the efficient ones are bid, at a self-tuned multiple of the
    predicted winning cost, while total giveaway stays below a fraction of the profit made so far.
"""
import math
import re
import numpy as np
from rfq.sdk import round_quote, round_lot

CONST = __CONST__


def _parse(rules_text):
    rules = {}
    for item in rules_text.split(";"):
        if "=" not in item:
            continue
        prod, s = item.split("=", 1)
        s = s.strip()
        rnd = 0.0
        m = re.search(r'rand\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)', s)
        if m:
            rnd = (float(m.group(1)) + float(m.group(2))) / 2.0
            s = s.replace(m.group(0), '0')
        terms = {}
        const = 0.0
        for sign, num, p in re.findall(r'([+-]?)\s*([\d.]+)\s*\*\s*(P\d{3})', s):
            terms[p] = terms.get(p, 0.0) + (-1.0 if sign == '-' else 1.0) * float(num)
        s2 = re.sub(r'[+-]?\s*[\d.]+\s*\*\s*P\d{3}', ' ', s)
        for sign, p in re.findall(r'([+-]?)\s*(P\d{3})', s2):
            terms[p] = terms.get(p, 0.0) + (-1.0 if sign == '-' else 1.0)
        s3 = re.sub(r'[+-]?\s*P\d{3}', ' ', s2)
        for tok in re.findall(r'[+-]?\s*[\d.]+', s3):
            const += float(tok.replace(' ', ''))
        rules[prod] = (terms, const + rnd)
    return rules


class Dealer:
    def __init__(self, th=0.6, kfee=1.0, close_kfee=1.2, base_book=True, base_frac=1.0, flow_hl=8.0,
                 spend_frac=0.45, seed_budget=200.0, target_wr=0.3, order_ref=900.0, vol_ref=1.0e7,
                 sel_start=0.35, type_hl=1.0, max_trades=600, gcoef=0.873, fcoef=0.0004, flow_mult=0.7):
        self.ids = ["P%03d" % i for i in range(1, len(CONST["gsd"]) + 1)]
        self.n = len(self.ids)
        self.idx = {k: i for i, k in enumerate(self.ids)}
        rules = _parse(CONST["rules"])
        self.is_form = np.array([k in rules for k in self.ids])
        self.base_idx = np.where(~self.is_form)[0]
        self.nb = len(self.base_idx)
        bpos = {int(j): c for c, j in enumerate(self.base_idx)}
        cache = {}

        def go(k):
            if k in cache:
                return cache[k]
            if k not in rules:
                cache[k] = ({bpos[self.idx[k]]: 1.0}, 0.0)
                return cache[k]
            terms, c = rules[k]
            legs = {}
            for q, w in terms.items():
                lq, cq = go(q)
                for a, x in lq.items():
                    legs[a] = legs.get(a, 0.0) + w * x
                c += w * cq
            cache[k] = (legs, c)
            return cache[k]

        self.W = np.zeros((self.n, self.nb))
        self.C = np.zeros(self.n)
        for k in self.ids:
            legs, c = go(k)
            i = self.idx[k]
            for a, x in legs.items():
                self.W[i, a] = x
            self.C[i] = c
        self.gsd = np.array(CONST["gsd"], dtype=float)
        self.psd = np.array(CONST["psd"], dtype=float)
        self.gcoef, self.fcoef, self.flow_mult = gcoef, fcoef, flow_mult
        self.n_ref = None
        self.th, self.kfee, self.close_kfee = th, kfee, close_kfee
        self.base_book, self.base_frac, self.flow_hl = base_book, base_frac, flow_hl
        self.spend_frac, self.seed_budget, self.target_wr = spend_frac, seed_budget, target_wr
        self.order_ref, self.vol_ref, self.max_trades = order_ref, vol_ref, max_trades
        self.spec = None
        self.p = None
        self.nobs = 0
        self.pv = None
        # customer type weights (+1 smart, -1 dumb), prior from training markouts
        self.cstat = {}
        for c, t in CONST["cust_t"].items():
            self.cstat[c] = [(t * 1.1 / math.sqrt(1500.0)) * 300.0, 300.0]
        self.pending = []          # [due_obs, customer, product index, side sign, fair at quote]
        self.pend_seen = set()
        self.flow = np.zeros(self.nb)
        self.iv = None
        # cost model: log cost per order = theta . [1, log price, log qty, is_base]
        self.theta = np.array([0.507, 0.394, 0.341, 0.267])
        self.Pm = np.eye(4) * 2.0
        self.lm = 0.0              # log multiplier on predicted cost
        self.flow_scale = 1.0
        self.info = {}             # order_id -> (idx, cs, ref0, qty, x(features), bid_cost or None)
        self.spent = 0.0
        self.sel = sel_start
        self.effs = []
        self.wins = 0
        self.bids = 0
        self.econ = 0.0

    # ---------------------------------------------------------------- helpers
    def _specs(self, market):
        if self.spec is not None:
            return self.spec
        pr = market.get("products", {})
        n = self.n
        hi_i = np.zeros(n); lo_i = np.zeros(n); hi_e = np.zeros(n); lo_e = np.zeros(n)
        fee = np.zeros(n); tick = np.full(n, 0.01); lot = np.ones(n); ok = np.zeros(n, bool); mult = np.ones(n)
        for i, k in enumerate(self.ids):
            s = pr.get(k, {})
            hi_e[i] = float(s.get("max_long", 0) or 0)
            lo_e[i] = -float(s.get("max_short", 0) or 0)
            hi_i[i] = float(s.get("interval_max_long", s.get("max_long", 0)) or 0)
            lo_i[i] = -float(s.get("interval_max_short", s.get("max_short", 0)) or 0)
            fee[i] = float(s.get("fee_per_unit", 0.01) or 0.0)
            tick[i] = float(s.get("tick_size", 0.01) or 0.01)
            lot[i] = float(s.get("lot_size", 1) or 1)
            mult[i] = float(s.get("multiplier", 1) or 1)
            ok[i] = bool(s.get("tradable_against_exchange", False))
        self.spec = (hi_i, lo_i, hi_e, lo_e, fee, tick, lot, ok, mult)
        return self.spec

    def _observe(self, market):
        px = market.get("prices", {})
        try:
            p = np.array([px[k] for k in self.ids], dtype=float)
        except KeyError:
            return False
        if not np.all(np.isfinite(p)) or np.any(p <= 0):
            return False
        pv = market.get("price_version")
        if pv != self.pv or self.p is None:
            self.pv = pv
            self.nobs += 1
        self.p = p
        self.fair = self.W @ p[self.base_idx] + self.C
        self.fair[~self.is_form] = p[~self.is_form]
        self.gap = self.fair - p
        return True

    def _cweight(self, c):
        st = self.cstat.get(c)
        if not st or st[1] <= 0:
            return 0.0
        m = st[0] / st[1]
        return float(np.clip(m / 0.06, -1.0, 1.0))

    def _resolve_pending(self):
        keep = []
        for rec in self.pending:
            due, c, i, sg, f0 = rec
            if self.nobs >= due:
                mv = sg * math.log(max(self.fair[i], 1e-9) / max(f0, 1e-9)) / (0.0033 * math.sqrt(30.0))
                mv = max(-4.0, min(4.0, mv))
                st = self.cstat.setdefault(c, [0.0, 0.0])
                st[0] += mv
                st[1] += 1.0
            else:
                keep.append(rec)
        self.pending = keep

    # ---------------------------------------------------------------- quoting
    def quote(self, orders, market, portfolio):
        out = {}
        try:
            for o in orders:
                if "order_id" in o:
                    out[o["order_id"]] = None
            if not self._observe(market):
                return out
            hi_i, lo_i, hi_e, lo_e, fee, tick, lot, ok, mult = self._specs(market)
            iv = market.get("interval_id")
            if iv != self.iv:
                if self.iv is not None:
                    self.flow *= 0.5 ** (1.0 / self.flow_hl)
                    self._control()
                self.iv = iv
                self.info = {k: v for k, v in self.info.items() if v[6] >= (iv - 2 if isinstance(iv, int) else 0)}
            self._resolve_pending()
            if self.n_ref is None and len(orders) > 0:
                self.n_ref = float(len(orders))
            self.flow_scale = 50.0 / max(self.n_ref or 50.0, 1.0)
            # learn types / flow from new orders
            for o in orders:
                oid = o.get("order_id")
                i = self.idx.get(o.get("product_id"))
                if i is None or oid in self.pend_seen:
                    continue
                self.pend_seen.add(oid)
                side = o.get("side")
                if side not in ("BUY", "SELL"):
                    continue
                cs = 1.0 if side == "BUY" else -1.0
                c = o.get("customer_id")
                self.pending.append([self.nobs + 30, c, i, cs, float(self.fair[i])])
                w = self._cweight(c)
                if w != 0.0:
                    self.flow += cs * w * self.W[i] * self.flow_scale
            if len(self.pend_seen) > 200000:
                self.pend_seen = set(list(self.pend_seen)[-50000:])
            # budget
            try:
                pos = np.array([float(portfolio.get("positions", {}).get(k, 0) or 0) for k in self.ids])
                self.econ = float(portfolio.get("pnl", 0) or 0) + float(np.dot(pos, self.gap))
            except Exception:
                self.econ = 0.0
            allowed = self.seed_budget + self.spend_frac * max(0.0, self.econ) - self.spent
            m = math.exp(self.lm)
            cand = []
            for o in orders:
                oid = o.get("order_id")
                i = self.idx.get(o.get("product_id"))
                side = o.get("side")
                if oid is None or i is None or side not in ("BUY", "SELL") or not ok[i]:
                    continue
                q = float(o.get("quantity", 0) or 0)
                if q <= 0 or not math.isfinite(q):
                    continue
                cs = 1.0 if side == "BUY" else -1.0
                ref0 = float(self.p[i])
                x = np.array([1.0, math.log(ref0), math.log(q), 0.0 if self.is_form[i] else 1.0])
                chat = math.exp(float(self.theta @ x))
                bid = m * chat
                gapc = cs * self.gap[i] * q                     # favourable if negative
                true_cost = max(bid + gapc, 0.15 * bid)
                notional = ref0 * q
                eff = (1.0 / self.order_ref + notional / self.vol_ref) / max(true_cost, 1e-6)
                # inventory guard: skip if the fill would take us far past the limit
                pos_i = float(portfolio.get("positions", {}).get(self.ids[i], 0) or 0)
                after = pos_i - cs * q
                if after > 2.0 * max(hi_i[i], 1.0) or after < 2.0 * min(lo_i[i], -1.0):
                    self.info[oid] = (i, cs, ref0, q, x, None, iv if isinstance(iv, int) else 0)
                    continue
                self.info[oid] = (i, cs, ref0, q, x, None, iv if isinstance(iv, int) else 0)
                cand.append((eff, oid, i, cs, ref0, q, x, bid, o.get("customer_id")))
            for c_ in cand:
                self.effs.append(c_[0])
            if len(self.effs) > 4000:
                self.effs = self.effs[-3000:]
            if cand and len(self.effs) >= 50 and allowed > 0:
                thr = float(np.quantile(self.effs, 1.0 - self.sel))
                cand.sort(key=lambda r: -r[0])
                plan = 0.0
                for eff, oid, i, cs, ref0, q, x, bid, cust in cand:
                    if eff < thr:
                        break
                    if plan + bid * self.target_wr > allowed:
                        continue
                    w = self._cweight(cust)
                    adj = 0.0
                    if w > 0:     # smart customer: price tends to move their way
                        adj = 0.05 * 0.0033 * math.sqrt(30.0) * ref0 * q * w
                    price = ref0 - cs * (bid + adj) / q
                    if price <= 0:
                        continue
                    price = float(round_quote(price, float(tick[i]), "BUY" if cs > 0 else "SELL"))
                    out[oid] = price
                    plan += bid * self.target_wr
                    self.info[oid] = (i, cs, ref0, q, x, bid + adj, iv if isinstance(iv, int) else 0)
        except Exception:
            pass
        return out

    def _control(self):
        # adapt selectivity to the budget and the bid multiplier to the target win rate
        allowed = self.seed_budget + self.spend_frac * max(0.0, self.econ)
        if self.spent < 0.8 * allowed:
            self.sel = min(1.0, self.sel * 1.06)
        elif self.spent > 0.98 * allowed:
            self.sel = max(0.03, self.sel * 0.9)

    def on_customer_result(self, result):
        try:
            oid = result.get("order_id")
            rec = self.info.get(oid)
            if rec is None:
                return
            i, cs, ref0, q, x, bidc, _ = rec
            price = result.get("price")
            traded = bool(result.get("traded"))
            if bidc is not None:
                self.bids += 1
                step = 0.02
                if traded:
                    self.wins += 1
                    self.lm += -step * (1.0 - self.target_wr) * 2.0
                    if price is not None:
                        self.spent += max(0.0, cs * (ref0 - float(price)) * q)
                else:
                    self.lm += step * self.target_wr * 2.0
                self.lm = max(-2.0, min(2.0, self.lm))
            if price is None or traded:
                return
            cost = cs * (ref0 - float(price)) * q
            if cost <= 0.01:
                return
            y = math.log(cost)
            # RLS with forgetting
            lam = 0.9995
            Px = self.Pm @ x
            k = Px / (lam + x @ Px)
            self.theta = self.theta + k * (y - float(self.theta @ x))
            self.Pm = (self.Pm - np.outer(k, Px)) / lam
            self.theta = np.clip(self.theta, [-3.0, 0.0, 0.0, -1.0], [6.0, 1.2, 1.2, 2.0])
            self.info.pop(oid, None)
        except Exception:
            pass

    # ---------------------------------------------------------------- hedging / books
    def hedge(self, market, portfolio):
        try:
            if not self._observe(market):
                return []
            hi_i, lo_i, hi_e, lo_e, fee, tick, lot, ok, mult = self._specs(market)
            closing = bool(market.get("closing"))
            hi, lo = (hi_e, lo_e) if closing else (hi_i, lo_i)
            pos = np.array([float(portfolio.get("positions", {}).get(k, 0) or 0) for k in self.ids])
            cur = np.clip(pos, lo, hi)
            tgt = cur.copy()
            f = self.is_form
            thr = self.th * self.gsd + self.kfee * fee
            if closing:
                thr = self.close_kfee * fee
            g = self.gap
            drift = self.fcoef * self.psd * (self.W @ self.flow)      # flow-implied expected move (price units)
            al = g if closing else self.gcoef * g + self.flow_mult * drift
            up = f & (al > thr)
            dn = f & (al < -thr)
            tgt[up] = hi[up]
            tgt[dn] = lo[dn]
            if self.base_book:
                b = self.base_idx
                ab = drift[b]
                bt = np.where(ab > 0.02 * self.psd[b], 1.0, np.where(ab < -0.02 * self.psd[b], -1.0, 0.0))
                if closing:
                    bt = np.zeros(len(b))
                tgt[b] = np.where(bt > 0, hi[b], np.where(bt < 0, lo[b], cur[b] if closing else 0.0))
                if closing:
                    tgt[b] = cur[b]
            else:
                tgt[self.base_idx] = np.clip(pos[self.base_idx], lo[self.base_idx], hi[self.base_idx])
            tgt = np.where(ok, tgt, pos)
            delta = tgt - pos
            trades = []
            for i in np.nonzero(np.abs(delta) > 1e-9)[0]:
                qty = round_lot(abs(float(delta[i])) + 1e-10, float(lot[i]))
                if not qty:
                    continue
                breach = pos[i] > hi[i] + 1e-9 or pos[i] < lo[i] - 1e-9
                pr = (2 if breach else 1, abs(float(g[i])) * qty)
                trades.append((pr, (self.ids[i], "BUY" if delta[i] > 0 else "SELL", float(qty))))
            trades.sort(key=lambda r: r[0], reverse=True)
            return [t for _, t in trades[: self.max_trades]]
        except Exception:
            return []
