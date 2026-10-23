"""PERSONA: formula-tight - a smart rival: prices off the settlement formula, tight, hedges factor risk.

Fair value: A, B at the exchange price; C = 2A, D = 2B, E = 2A + 2B. Edge 0.02 x product volatility.
Hedging: keeps C, D, E (they settle on A and B) and offsets their factor exposure with A and B, so
A -> -(2C + 2E) and B -> -(2D + 2E), clamped to the binding limit. C, D, E beyond the binding limit are
trimmed on the exchange. In the closing window the end-of-session limits bind, so it trims to those.
"""
from rfq.sdk import round_lot, round_quote

VOL = {"A": 1.0, "B": 0.62, "C": 2.0, "D": 1.24, "E": 2.33}


def fair_values(prices):
    a, b = prices["A"], prices["B"]
    return {"A": a, "B": b, "C": 2 * a, "D": 2 * b, "E": 2 * a + 2 * b}


def limit(spec, closing):
    if closing:
        return spec.get("max_long"), spec.get("max_short")
    return (spec.get("interval_max_long", spec.get("max_long")),
            spec.get("interval_max_short", spec.get("max_short")))


def clamp(x, spec, closing):
    hi, lo = limit(spec, closing)
    if hi is not None:
        x = min(x, hi)
    if lo is not None:
        x = max(x, -lo)
    return x


class Dealer:
    def __init__(self, edge=0.02):
        self.edge = edge

    def quote(self, orders, market, portfolio):
        try:
            fair = fair_values(market["prices"])
            pos = portfolio["positions"]
            quotes = {}
            for o in orders:
                oid, p = o["order_id"], o["product_id"]
                spec = market["products"][p]
                after = pos.get(p, 0.0) + (-o["quantity"] if o["side"] == "BUY" else o["quantity"])
                if clamp(after, spec, False) != after:
                    quotes[oid] = None
                    continue
                e = self.edge * VOL.get(p, 1.0)
                price = fair[p] + e if o["side"] == "BUY" else fair[p] - e
                quotes[oid] = None if price <= 0 else round_quote(price, spec["tick_size"], o["side"])
            return quotes
        except Exception:
            return {}

    def hedge(self, market, portfolio):
        try:
            closing = bool(market.get("closing"))
            prods = market["products"]
            pos = dict(portfolio["positions"])
            target = {}
            for p in ("C", "D", "E"):
                if p in pos:
                    target[p] = clamp(pos[p], prods[p], closing)
            c, d, e = target.get("C", 0.0), target.get("D", 0.0), target.get("E", 0.0)
            if "A" in pos:
                target["A"] = clamp(-(2 * c + 2 * e), prods["A"], closing)
            if "B" in pos:
                target["B"] = clamp(-(2 * d + 2 * e), prods["B"], closing)
            trades = []
            for p, t in target.items():
                spec = prods[p]
                if not spec.get("tradable_against_exchange", True):
                    continue
                q = round_lot(abs(t - pos[p]), spec["lot_size"])
                if q:
                    trades.append((p, "BUY" if t > pos[p] else "SELL", float(q)))
            # reduce positions first so no trade is rejected for going further beyond a limit
            trades.sort(key=lambda tr: 0 if (tr[1] == "SELL") == (pos[tr[0]] > 0) else 1)
            return trades
        except Exception:
            return []
