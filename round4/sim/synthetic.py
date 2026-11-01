"""Explicit fitted-model sensitivity scenarios, NOT the hidden organiser generator.

Thirty correlated root returns, local AR residuals and optional causal type flow.
Only training-fitted model.json and the first training row are used. Future
prices and settlement draws are confined to the simulator, never dealer inputs.
"""
import json

import numpy as np

from rfq.models import HostConfig,Product,ReplayCustomers
from r4.r4_exchange import PRODUCT_SPECS
from round4.analysis.data import ROOT,prices
from round4.sim.exchange import SettlementPrices


def configuration(seed=1,intervals=10,scenario='fit',rfq_count=50,noise_scale=1.):
    if scenario not in ('fit','no_signal','volatile','basis_walk'):raise ValueError('Unknown synthetic scenario')
    model=json.loads((ROOT/'round4/reports/model.json').read_text())
    ids=model['ids'];n=intervals*10+4
    sigma=np.array(model['sigma']);cov=np.array(model['covariance'])
    chol=np.linalg.cholesky(cov+np.eye(30)*1e-15)
    phi=np.array(model['phi']);variance=np.array(model['gap_var'])
    beta=np.array(model['beta']) if scenario!='no_signal' else np.zeros(30)
    flow_coef=model['flow_beta'] if scenario!='no_signal' else 0.
    rng=np.random.default_rng(seed*100003+971)
    initial=prices('train')[0]
    root=np.array([initial[k] for k in ids[:30]])
    rows=[];orders=[];flow=np.zeros(30);momentum=np.zeros(30);gap=np.zeros(200)
    w=np.zeros((200,30));w[:30]=np.eye(30)
    for i in range(30,200):
        for j,v in model['local'][i][1]:w[i]+=v*w[j]
    customers=list(model['types']);vol=2. if scenario=='volatile' else 1.
    for t in range(n):
        if t:
            ret=vol*(chol@rng.normal(size=30))+beta*momentum+flow_coef*flow*sigma
            root*=np.exp(ret)
            momentum=.5**(1/15)*momentum+(1-.5**(1/15))*ret
            flow*=.5**(1/20)
            persistence=np.ones_like(phi) if scenario=='basis_walk' else phi
            gap=persistence*gap+vol*np.sqrt(variance*(1-phi**2))*rng.normal(size=200)
        p=np.zeros(200);p[:30]=root
        for i in range(30,200):
            c,parents,_=model['local'][i]
            p[i]=c+sum(v*p[j] for j,v in parents)+gap[i]
        if np.any(p<=0):raise ValueError('Synthetic path gave nonpositive product; do not silently clip')
        rows.append(dict(zip(ids,p.tolist())))
        if t%10==0 and t<intervals*10:
            iv=t//10+1
            for j in range(rfq_count):
                i=int(rng.integers(200));cid=str(rng.choice(customers));side=str(rng.choice(['BUY','SELL']))
                orders.append({'interval_id':iv,'order_id':f'r{iv}-{j+1}','customer_id':cid,
                               'product_id':ids[i],'side':side,'quantity':int(rng.choice([2,4,10]))})
                sign=(1 if side=='BUY' else -1)*{'smart':1,'dumb':-1,'normal':0}[model['types'][cid]]
                exposure=w[i]*root*sigma
                flow+=sign*exposure/max(float(np.linalg.norm(exposure)),.01)
    pm=SettlementPrices(rows,seed,noise_scale)
    products=[Product(k,v,**PRODUCT_SPECS[k]) for k,v in rows[0].items()]
    return HostConfig(products,pm,ReplayCustomers(orders,limit_offset=(.05,.25)),seed=seed)
