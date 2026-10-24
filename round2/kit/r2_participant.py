"""Round 2 starter submission (products A-E): copy it, rename it <team>_round2.py, and fill in the logic.

Test it end to end against the Round 2 demo exchange (from the kit folder, venv active):

    python r2/r2_demo.py                                  # this file vs 2 example dealers
    python r2/r2_demo.py --bot myteam_round2.py --intervals 12
    python r2/r2_demo.py --bot myteam_round2.py --check-only

Round 2 settlement (r2_settlement_rules.csv): A and B settle at their last price, C at 2*A, D at 2*B,
E at C + D. On the exchange, C, D and E trade NEAR those values, with a gap that reverts to zero.

Two position limits per product, both in market["products"][product_id]:
    interval_max_long / interval_max_short   during the session, checked at every interval
                                             boundary; exchange trades beyond them are rejected
    max_long / max_short                     at the end of the session (settlement), half as large
Units beyond a limit at a checkpoint cost breach_penalty_per_unit each.

Allowed imports: Python standard library, numpy, rfq.sdk. Every method must return within one
second and must never raise; an exception or timeout disconnects your dealer for the session.
Submissions may not read files: put numbers you estimate offline into the constructor defaults.
"""
from rfq.sdk import round_lot, round_quote

# Settlement value of each product in terms of the others (from r2_settlement_rules.csv).
SETTLES_AS = {"C": {"A": 2.0}, "D": {"B": 2.0}, "E": {"C": 1.0, "D": 1.0}}


def limit_pair(product, closing):
    """(long, short) limit that binds now: end-of-session in the final window, else during-session."""
    if closing:
        return product.get("max_long"), product.get("max_short")
    long_ = product.get("interval_max_long", product.get("max_long"))
    short = product.get("interval_max_short", product.get("max_short"))
    return long_, short


class Dealer:
    def __init__(self, base_edge=0.10, settlement_weight=0.0, inventory_fraction=0.0, closing_fraction=0.0):
        # Every parameter needs a default; override with --params '{"base_edge": 0.08}'.
        # Edges are in price units: an ask is fair + edge, a bid is fair - edge.
        self.base_edge = base_edge
        # 0 = fair is the exchange price; 1 = fair is the settlement formula on other exchange prices.
        self.settlement_weight = settlement_weight
        # Inventory kept during the session, as a fraction of the during-session limit (0 = flatten).
        self.inventory_fraction = inventory_fraction
        # Inventory kept into settlement, as a fraction of the end-of-session limit (0 = flatten).
        self.closing_fraction = closing_fraction
        self.wins = self.losses = self.expired = 0

    # ------------------------------------------------------------------------------------------
    # 1. FAIR VALUE
    # ------------------------------------------------------------------------------------------
    def fair_value(self, product_id, market, portfolio):
        # === YOUR LOGIC HERE ===
        prices = market["prices"]
        price = prices[product_id]
        formula = SETTLES_AS.get(product_id)
        if not formula or not self.settlement_weight or not all(k in prices for k in formula):
            return price
        implied = sum(weight * prices[k] for k, weight in formula.items())
        return (1 - self.settlement_weight) * price + self.settlement_weight * implied

    # ------------------------------------------------------------------------------------------
    # 2. QUOTING
    # ------------------------------------------------------------------------------------------
    def quote_price(self, order, fair, market, portfolio):
        # === YOUR LOGIC HERE ===
        # Decline an order that would take us past the during-session limit if we won it.
        product = market["products"][order["product_id"]]
        position = portfolio["positions"].get(order["product_id"], 0.0)
        after = position - order["quantity"] if order["side"] == "BUY" else position + order["quantity"]
        long_, short = limit_pair(product, closing=False)
        if (long_ is not None and after > long_) or (short is not None and after < -short):
            return None
        # Baseline: the same fixed markup on every order.
        return fair + self.base_edge if order["side"] == "BUY" else fair - self.base_edge

    def quote(self, orders, market, portfolio):
        """Called each new interval and after every price move. Return {order_id: price or None}."""
        quotes = {}
        for order in orders:
            fair = self.fair_value(order["product_id"], market, portfolio)
            price = self.quote_price(order, fair, market, portfolio)
            if price is None or price <= 0:
                quotes[order["order_id"]] = None    # None withdraws; leaving it out keeps an old quote
                continue
            tick = market["products"][order["product_id"]]["tick_size"]
            quotes[order["order_id"]] = round_quote(price, tick, order["side"])
        return quotes

    # ------------------------------------------------------------------------------------------
    # 3. HEDGING
    # ------------------------------------------------------------------------------------------
    def hedge(self, market, portfolio):
        """Return [(product_id, "BUY" | "SELL", quantity), ...] at the latest exchange prices.

        During the session, trade each position back inside inventory_fraction of its during-session
        limit; in the final window (market["closing"]), inside closing_fraction of its end-of-session
        limit. With both fractions 0 (the default) this flattens every position.
        """
        closing = bool(market.get("closing"))
        fraction = self.closing_fraction if closing else self.inventory_fraction
        trades = []
        for product_id, position in portfolio["positions"].items():
            product = market["products"][product_id]
            if not product["tradable_against_exchange"]:
                continue
            # === YOUR LOGIC HERE ===
            long_, short = limit_pair(product, closing)
            keep_long = position if long_ is None else min(position, fraction * long_)
            keep_short = position if short is None else max(position, -fraction * short)
            target = keep_long if position > 0 else keep_short
            quantity = round_lot(abs(position - target), product["lot_size"])
            if quantity:
                trades.append((product_id, "SELL" if position > target else "BUY", quantity))
        return trades

    # ------------------------------------------------------------------------------------------
    # 4. RESULTS (optional)
    # ------------------------------------------------------------------------------------------
    def on_customer_result(self, result):
        if result["status"] == "expired":
            self.expired += 1
        elif result["traded"]:
            self.wins += 1
        else:
            self.losses += 1
