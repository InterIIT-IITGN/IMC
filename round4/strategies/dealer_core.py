"""Round 4 factor dealer. MODEL is prepended by analysis/build.py for submission.

Only numpy, math and rfq.sdk are used at runtime. No I/O or external state.
"""
import math
import numpy as np
from rfq.sdk import round_quote, round_lot


class Dealer:
    def __init__(self, risk_aversion=.003, horizon=6., basis_weight=1.,
                 trend_weight=1., flow_weight=1., subsidy_order=.5,
                 subsidy_volume=.00002, subsidy_fraction=.12, seed_budget=2.,
                 noise_weight=.05, gross_limit=180000., sweeps=5, learn=True,
                 quote_edge=.02, smart_charge=.02, band=2., book=True):
        self.ids = MODEL["ids"]
        self.idx = {k:i for i,k in enumerate(self.ids)}
        self.n = len(self.ids)
        self.local = MODEL["local"]
        self.types = MODEL["types"]
        self.w = np.zeros((self.n, 30)); self.w[:30] = np.eye(30)
        self.noise = np.zeros((self.n, len(MODEL["shock_sd"])))
        self.constants = np.zeros(self.n)
        for i in range(30, self.n):
            c, parents, shocks = self.local[i]
            self.constants[i] = c
            for j,v in parents:
                self.w[i] += v*self.w[j]
                self.noise[i] += v*self.noise[j]
                self.constants[i] += v*self.constants[j]
            for j,v in shocks:
                self.noise[i,j] += v*MODEL["shock_sd"][j]
        self.noise_cov = self.noise @ self.noise.T
        self.cov = np.array(MODEL["covariance"])
        self.sigma = np.array(MODEL["sigma"])
        self.beta = np.array(MODEL["beta"])
        self.phi = np.array(MODEL["phi"])
        self.gap_var = np.array(MODEL["gap_var"])
        self.flow_beta = MODEL["flow_beta"]
        self.risk = max(.00001, float(risk_aversion))
        self.horizon = max(1.,float(horizon))
        self.basis_weight, self.trend_weight, self.flow_weight = basis_weight, trend_weight, flow_weight
        self.subsidy_order, self.subsidy_volume = subsidy_order, subsidy_volume
        self.subsidy_fraction, self.seed_budget = subsidy_fraction, seed_budget
        self.noise_weight, self.gross_limit = max(0,noise_weight), max(0,gross_limit)
        self.sweeps, self.learn = max(1,min(20,int(sweeps))), learn
        self.quote_edge, self.smart_charge, self.band, self.book = quote_edge, smart_charge, band, book
        self.pv = None; self.previous = None; self.mom = np.zeros(30)
        self.flow = np.zeros(30); self.iv = None; self.seen = set()
        self.last = None; self.cache = None; self.quote_info = {}; self.clearing = {}
        self.spent = 0.; self.wins = {}; self.notional = {}; self.level = .5
        self.control_iv = None

    def _observe(self, market):
        px = market.get("prices", {})
        # Require all published roots; a partial snapshot must not reuse stale values.
        if not all(k in px and math.isfinite(px[k]) and px[k] > 0 for k in self.ids):
            self.cache = None
            return False
        pv = market.get("price_version")
        if pv != self.pv or self.last is None:
            p = np.array([px[k] for k in self.ids], dtype=float)
            n = max(1,min(100,pv-self.pv)) if isinstance(pv,int) and isinstance(self.pv,int) else 1
            if self.previous is not None:
                lam = .5**(n/15)
                self.mom = lam*self.mom+(1-lam)*np.log(p[:30]/self.previous)/n
                self.flow *= .5**(n/20)
            self.previous = p[:30].copy(); self.last = p; self.pv = pv; self.cache = None
        return True

    def _orders(self, orders, market):
        iv = market.get("interval_id")
        if iv != self.iv:
            self.iv = iv; self.seen.clear()
            # Outcomes usually arrive just after the new-interval quote.
            self.quote_info = {k:v for k,v in self.quote_info.items() if v[-1] == iv or v[-1] == iv-1} if isinstance(iv,int) else {}
        changed = False
        for o in orders:
            oid = o.get("order_id")
            if oid in self.seen: continue
            self.seen.add(oid)
            i = self.idx.get(o.get("product_id"))
            typ = self.types.get(o.get("customer_id"), "normal")
            if i is None or typ == "normal" or o.get("side") not in ("BUY","SELL"): continue
            sign = (1 if o["side"] == "BUY" else -1)*(1 if typ == "smart" else -1)
            v = self.w[i]*self.last[:30]*self.sigma
            self.flow += sign*v/max(float(np.linalg.norm(v)), .01)
            changed = True
        if changed: self.cache = None

    def _forecast(self, horizon, terminal=False):
        p = self.last
        mu = (self.trend_weight*self.beta*self.mom +
              self.flow_weight*self.flow_beta*np.clip(self.flow,-8,8)*self.sigma)*p[:30]
        mu = np.clip(mu, -.3*self.sigma*p[:30], .3*self.sigma*p[:30])
        future = np.zeros(self.n); future[:30] = p[:30]+horizon*mu
        for i in range(30,self.n):
            c,parents,_ = self.local[i]
            local_fair = c+sum(v*p[j] for j,v in parents)
            future[i] = c+sum(v*future[j] for j,v in parents)
            residual = p[i]-local_fair
            # Without basis, preserve residuals even in the terminal ablation.
            decay = 0. if terminal else self.phi[i]**horizon
            future[i] += residual*(1-self.basis_weight*(1-decay))
        return future-p

    def _limits(self, market, closing):
        lo=np.zeros(self.n);hi=np.zeros(self.n);lots=np.ones(self.n);fees=np.zeros(self.n);mult=np.ones(self.n)
        specs=market.get("products",{})
        for i,k in enumerate(self.ids):
            s=specs.get(k,{})
            prefix="" if closing else "interval_"
            a=s.get(prefix+"max_long");b=s.get(prefix+"max_short")
            if a is None:a=s.get("max_long",0)
            if b is None:b=s.get("max_short",0)
            hi[i]=max(0,float(a or 0));lo[i]=-max(0,float(b or 0))
            lots[i]=max(.000001,float(s.get("lot_size",1)))
            mult[i]=max(.000001,float(s.get("multiplier",1)))
            fees[i]=max(0,float(s.get("fee_per_unit",0) or 0))+max(0,float(s.get("fee_rate",0) or 0))*self.last[i]*mult[i]
        return lo,hi,lots,fees,mult

    def _target(self, market, portfolio):
        closing=bool(market.get("closing"))
        pos=np.array([float(portfolio.get("positions",{}).get(k,0)) for k in self.ids])
        lo,hi,lots,fees,mult=self._limits(market,closing)
        frozen=np.array([not market.get("products",{}).get(k,{}).get("tradable_against_exchange",False) for k in self.ids])
        lo[frozen]=pos[frozen];hi[frozen]=pos[frozen]
        q=np.clip(pos,lo,hi)
        if not self.book:
            q=np.where(frozen,pos,0.)
            return q, (lo,hi,lots,fees,mult), None
        h=2. if closing else self.horizon
        alpha=self._forecast(h,terminal=closing)*mult
        # Covariance is in PnL units; include propagated random risks at settlement.
        exposure=self.w*self.last[:30]
        cov=h*(exposure@self.cov@exposure.T)
        cov+=(1. if closing else self.noise_weight)*self.noise_cov
        cov+=np.diag(np.maximum(.0025,self.gap_var*(1 if closing else .2)))
        cov*=mult[:,None]*mult[None,:]
        r=self.risk*cov
        diag=np.maximum(np.diag(r),1e-8)
        gradient=alpha-r@q
        # Cyclic coordinate minimization with an L1 turnover penalty.
        for _ in range(self.sweeps):
            for i in range(self.n):
                if frozen[i]:continue
                centre=q[i]+gradient[i]/diag[i]
                delta=centre-pos[i]
                target=pos[i]+math.copysign(max(0,abs(delta)-fees[i]/diag[i]),delta)
                target=min(hi[i],max(lo[i],target))
                change=target-q[i]
                if abs(change)>1e-10:
                    q[i]=target;gradient-=change*r[:,i]
        gross=float(np.sum(abs(q)*self.last*mult))
        fixed=float(np.sum(abs(q[frozen])*self.last[frozen]*mult[frozen]))
        if gross>self.gross_limit and gross>fixed:
            q[~frozen]*=max(0,self.gross_limit-fixed)/(gross-fixed)
        q=np.trunc(q/lots)*lots
        q[frozen]=pos[frozen]
        # Truncating every leg independently can reintroduce large shared-shock
        # exposure (e.g. a .25-unit hedge of P132). Optimize on the legal lot
        # grid after rounding; the final decision is about executable holdings.
        gradient=alpha-r@q
        gross=float(np.sum(abs(q)*self.last*mult))
        for _ in range(3):
            for i in range(self.n):
                if frozen[i]:continue
                centre=q[i]+gradient[i]/diag[i]
                delta=centre-pos[i]
                continuous=pos[i]+math.copysign(max(0,abs(delta)-fees[i]/diag[i]),delta)
                continuous=min(hi[i],max(lo[i],continuous))
                options=(math.floor(continuous/lots[i])*lots[i],math.ceil(continuous/lots[i])*lots[i])
                best=q[i];gain=0.
                for trial in options:
                    if trial<lo[i]-1e-9 or trial>hi[i]+1e-9:continue
                    next_gross=gross+(abs(trial)-abs(q[i]))*self.last[i]*mult[i]
                    if next_gross>max(self.gross_limit,gross)+1e-8:continue
                    move=trial-q[i]
                    value=gradient[i]*move-.5*diag[i]*move*move-fees[i]*(abs(trial-pos[i])-abs(q[i]-pos[i]))
                    if value>gain+1e-10:gain=value;best=trial
                change=best-q[i]
                if change:
                    gross+=(abs(best)-abs(q[i]))*self.last[i]*mult[i]
                    q[i]=best;gradient-=change*r[:,i]
        return q,(lo,hi,lots,fees,mult),r

    def quote(self, orders, market, portfolio):
        out={o["order_id"]:None for o in orders if "order_id" in o}
        if not self._observe(market):return out
        self._orders(orders,market)
        iv=market.get("interval_id")
        if self.control_iv!=iv:
            self.control_iv=iv
            rivals=[k for k in self.wins if k!="us"]
            if rivals:
                ratio=min(self.wins.get("us",0)/max(self.wins[k] for k in rivals),
                          self.notional.get("us",0)/max(1,max(self.notional[k] for k in rivals)))
                self.level=float(np.clip(self.level+(.1 if ratio<.9 else -.1 if ratio>1.2 else 0),.1,1))
        alpha=self._forecast(1)
        lo,hi,lots,fees,mult=self._limits(market,False)
        pos=np.array([portfolio.get("positions",{}).get(k,0) for k in self.ids],dtype=float)
        expected=self.w@self.last[:30]+self.constants
        pnl=float(portfolio.get("pnl",0) or 0)+float(np.dot(pos*mult,expected-self.last))
        # Deduct uncertainty in random settlement payoff before spending apparent profit.
        conservative=pnl-float(np.linalg.norm(self.noise.T@(pos*mult)))
        budget=max(0,self.seed_budget+self.subsidy_fraction*max(0,conservative)-self.spent)
        records=[]
        for o in orders:
            i=self.idx.get(o.get("product_id"));side=o.get("side");oid=o.get("order_id")
            if i is None or side not in ("BUY","SELL") or not oid:continue
            q=float(o.get("quantity",0) or 0)
            if q<=0 or not math.isfinite(q):continue
            s=market.get("products",{}).get(o["product_id"],{})
            if not s.get("tradable_against_exchange",False):continue
            tick=float(s.get("tick_size",.01))
            if tick<=0:continue
            sign=1 if side=="BUY" else -1
            typ=self.types.get(o.get("customer_id"),"normal")
            riskvol=float(np.linalg.norm(self.w[i]*self.last[:30]*self.sigma))
            charge=self.smart_charge*min(3.,riskvol)*(1 if typ=="smart" else -.5 if typ=="dumb" else 0)
            edge=fees[i]/mult[i]+self.quote_edge+charge
            desired=self.level*(self.subsidy_order/q+self.subsidy_volume*self.last[i])
            bucket=(i<30,typ,side,q<=4)
            if self.learn and bucket in self.clearing:
                learned,count=self.clearing[bucket]
                if count>=3:desired=min(desired,max(0,edge-learned+tick))
            # Bound same-side batch sizes, including the one tick before hedging.
            records.append([oid,i,side,q,tick,sign,edge,max(0,desired),bucket])
        cost=sum(v[7]*v[3]*mult[v[1]] for v in records)
        scale=min(1.,budget/max(cost,1e-12))
        buy_units={};sell_units={}
        for oid,i,side,q,tick,sign,edge,desired,bucket in records:
            bucket_units=sell_units if side=="BUY" else buy_units
            new=bucket_units.get(i,0)+q
            # Allow a bounded temporary breach; it is hedged after the complete batch.
            cap=max(10.,2*max(hi[i],-lo[i]))
            if new>cap:continue
            bucket_units[i]=new
            edge-=scale*desired
            ref=self.last[i]+alpha[i]
            price=ref+sign*edge
            if price>0 and math.isfinite(price):
                price=float(round_quote(price,tick,side))
                out[oid]=price
                self.quote_info[oid]=(sign,ref,bucket,mult[i],iv)
        return out

    def hedge(self, market, portfolio):
        if not self._observe(market):
            # Missing data: still reduce tradable positions within known current limits.
            trades=[]
            for k,position in portfolio.get("positions",{}).items():
                s=market.get("products",{}).get(k,{})
                if not s.get("tradable_against_exchange",False):continue
                lot=float(s.get("lot_size",1));q=round_lot(abs(position)+1e-10,lot)
                if q:trades.append((k,"SELL" if position>0 else "BUY",q))
            return trades[:200]
        target,limits,r=self._target(market,portfolio)
        lo,hi,lots,fees,mult=limits
        trades=[]
        closing=bool(market.get("closing"))
        for i,k in enumerate(self.ids):
            s=market.get("products",{}).get(k,{})
            if not s.get("tradable_against_exchange",False):continue
            pos=float(portfolio.get("positions",{}).get(k,0))
            delta=target[i]-pos
            qty=round_lot(abs(delta)+1e-10,float(lots[i]))
            breach=pos>hi[i]+1e-9 or pos<lo[i]-1e-9
            # Never let a no-trade band postpone a required limit correction.
            if qty and (closing or breach or qty>=max(lots[i],self.band)):
                priority=(2 if breach else 1 if abs(target[i])<abs(pos) else 0,qty*self.last[i])
                trades.append((priority,(k,"BUY" if delta>0 else "SELL",float(qty))))
        trades.sort(key=lambda v:v[0],reverse=True)
        return [v[1] for v in trades[:200]]

    def on_customer_result(self,result):
        info=self.quote_info.pop(result.get("order_id"),None)
        winner="us" if result.get("traded") else result.get("winner")
        price=result.get("price")
        if not winner or price is None or not info:return
        sign,ref,bucket,mult,_=info
        q=float(result.get("quantity",0) or 0)
        edge=sign*(float(price)-ref)
        self.wins[winner]=self.wins.get(winner,0)+1
        self.notional[winner]=self.notional.get(winner,0)+q*float(price)*mult
        if winner=="us":self.spent+=max(0,-edge)*q*mult
        else:
            old,count=self.clearing.get(bucket,(edge,0))
            self.clearing[bucket]=(.8*old+.2*max(-2,min(2,edge)),count+1)
