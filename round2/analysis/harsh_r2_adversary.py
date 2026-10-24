"""Research-only rivals: profitable arbitrage can subsidize tight customer flow.

This imports our neutral optimizer for adversarial testing. It is not a
competition submission and is deliberately simpler than the candidate.
"""
from round2.strategies.harsh_r2_v1 import Dealer as NeutralBook
from round2.strategies.harsh_r2_v1 import bounds, fair_values, tick_price


class Dealer(NeutralBook):
    def __init__(self, edge=0.0, frame='fair', per_order=0.0,
                 arb_fraction=1.0, hysteresis=2.5):
        super().__init__(arb_fraction=arb_fraction,hysteresis=hysteresis)
        self.fixed_edge,self.fixed_frame,self.per_order=edge,frame,per_order

    def quote(self,orders,market,portfolio):
        out={o['order_id']:None for o in orders}
        try:
            px=market['prices']
            fair=fair_values(px) if self.fixed_frame=='fair' else px
            room={}
            for o in sorted(orders,key=lambda o:o['quantity']):
                k,side,qty=o['product_id'],o['side'],o['quantity']
                spec=market['products'][k]
                key=(k,side)
                if key not in room:
                    hi,lo=bounds(spec)
                    pos=portfolio['positions'].get(k,0.)
                    room[key]=lo+pos if side=='BUY' else hi-pos
                if qty>room[key]:
                    continue
                room[key]-=qty
                s=1 if side=='BUY' else -1
                edge=self.fixed_edge+self.per_order/qty
                out[o['order_id']]=tick_price(fair[k]+s*edge,spec['tick_size'],side)
        except Exception:
            return {o['order_id']:None for o in orders}
        return out

    def on_customer_result(self,result):
        pass
