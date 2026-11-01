"""Simple transparent R4 benchmark: fixed exchange edge and immediate flattening."""
import math
from rfq.sdk import round_quote


class Dealer:
    def __init__(self,edge=.02):self.edge=edge
    def quote(self,orders,market,portfolio):
        return {o["order_id"]:round_quote(market["prices"][o["product_id"]]+(self.edge if o["side"]=="BUY" else -self.edge),
                                         market["products"][o["product_id"]]["tick_size"],o["side"]) for o in orders}
    def hedge(self,market,portfolio):
        out=[]
        for k,q in portfolio["positions"].items():
            s=market["products"][k];lot=s["lot_size"]
            qty=math.floor(abs(q)/lot+1e-9)*lot
            if qty and s["tradable_against_exchange"]:out.append((k,"SELL" if q>0 else "BUY",qty))
        return out
