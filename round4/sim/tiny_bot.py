"""A tiny reference bot for the simulator tests: quotes the exchange price +- edge on every RFQ, optionally flattens every position.

    python r4/r4_demo.py --bot round4/sim/tiny_bot.py --check-only --rules <rules file with rand() replaced by its mean>
"""
from rfq.sdk import round_quote


class Dealer:
    def __init__(self, edge=0.05, flatten=False):
        self.edge = edge
        self.flatten = flatten

    def quote(self, orders, market, portfolio):
        out = {}
        prices, prods = market["prices"], market["products"]
        for o in orders:
            pid = o["product_id"]
            px = prices[pid] + self.edge if o["side"] == "BUY" else prices[pid] - self.edge
            out[o["order_id"]] = round_quote(px, prods[pid]["tick_size"], o["side"]) if px > 0 else None
        return out

    def hedge(self, market, portfolio):
        if not self.flatten:
            return []
        return [(p, "SELL" if q > 0 else "BUY", abs(q)) for p, q in portfolio["positions"].items() if q]
