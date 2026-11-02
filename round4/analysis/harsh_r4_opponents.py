"""Independent, fast, aggressive basis-arbitrage rivals for the 23-team league.

Every dollar of PnL is executed on the same engine as the candidate. No side
income, oracle prices, settlement draw access, or test-set-derived parameters.
Uses public rule matrices and the simulator's train-only volatility estimates.
The simple barrier book is independent of the candidate's portfolio optimizer.
"""
import math
import numpy as np
from round4.sim import r4sim as S
from rfq.sdk import round_quote


class BasisRival(S.RivalDealer):
    def __init__(self, scale=None, entry_fee=2., entry_z=.05, capacity=1.,
                 order_bonus=3., volume_bonus=.5, ref_mix=.5,
                 spend_fraction=.5, factor_hedge=True, seed=0):
        self.ids=S.PIDS;self.index=S.IDX;self.w=S.W;self.c=S.CVEC
        self.sig=np.array(S.params()['sig']);self.gsd=np.r_[np.zeros(30),np.array(S.params()['gap_inn'])/np.sqrt(1-.93**2)]
        self.entry_fee=entry_fee;self.entry_z=entry_z;self.capacity=capacity
        self.order_bonus=order_bonus;self.volume_bonus=volume_bonus;self.ref_mix=ref_mix
        self.spend_fraction=spend_fraction;self.factor_hedge=factor_hedge
        self.side_income=(0.,0.);self.setup=False

    def observe(self,market):
        self.p=np.array([market['prices'][k] for k in self.ids])
        self.f=self.w@self.p[:30]+self.c
        if not self.setup:
            specs=market['products']
            self.hi=np.array([specs[k]['interval_max_long'] for k in self.ids])*self.capacity
            self.lo=-np.array([specs[k]['interval_max_short'] for k in self.ids])*self.capacity
            self.fee=np.array([specs[k]['fee_per_unit'] for k in self.ids])
            self.lot=np.array([specs[k]['lot_size'] for k in self.ids])
            self.tick=np.array([specs[k]['tick_size'] for k in self.ids])
            self.ok=np.array([specs[k]['tradable_against_exchange'] for k in self.ids])
            self.setup=True

    def quote(self,orders,market,portfolio):
        self.observe(market)
        sd=np.maximum(.01,np.sqrt((self.w**2)@(self.sig*self.p[:30])**2))
        pos=np.array([portfolio.get('positions',{}).get(k,0.) for k in self.ids])
        economic=float(portfolio.get('pnl',0.) or 0.)+float(pos@(self.f-self.p))
        iv=max(1,int(market.get('interval_id',1)))
        allowance=self.spend_fraction*max(0.,economic)/(iv*50*5.)
        quotes={}
        for o in orders:
            i=self.index[o['product_id']];sign=1 if o['side']=='BUY' else -1
            # Compete on BOTH exchange and fundamental references.
            ref=self.ref_mix*self.f[i]+(1-self.ref_mix)*self.p[i]
            subsidy=min(allowance,(self.order_bonus/max(1.,o['quantity'])+self.volume_bonus)*sd[i])
            price=ref+sign*(self.fee[i]+.01-subsidy)
            quotes[o['order_id']]=float(round_quote(price,self.tick[i],o['side'])) if price>0 else None
        return quotes

    def hedge(self,market,portfolio):
        self.observe(market)
        pos=np.array([portfolio.get('positions',{}).get(k,0.) for k in self.ids])
        if market.get('closing'):
            target=np.zeros(200)
        else:
            entry=self.entry_fee*self.fee+self.entry_z*self.gsd
            gap=self.f-self.p
            target=np.where(gap>entry,self.hi,np.where(gap<-entry,self.lo,np.clip(pos,self.lo,self.hi)))
            target[:30]=0.
            if self.factor_hedge:
                exposure=self.w.T@target
                target[:30]=np.clip(-exposure,self.lo[:30],self.hi[:30])
        target=np.trunc(target/self.lot)*self.lot
        delta=target-pos;units=np.floor((abs(delta)+1e-8)/self.lot)*self.lot
        return [(self.ids[i],'BUY' if delta[i]>0 else 'SELL',float(units[i]))
                for i in np.flatnonzero((units>0)&self.ok)]
