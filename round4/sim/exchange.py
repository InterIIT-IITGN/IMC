"""Local R4 compatibility config. Unchanged organiser Engine, explicit random law.

This is not a new organiser release. Distinct rand() terms are assumed independent;
each is drawn once/session and is shared through all descendant formulas.
Always uses the bounded train/dev loader, never the original whole-file loader.
RFQ_R4_SPLIT selects train or dev. RFQ_DEMO_START is relative to that split.
"""
import os
import random

import numpy as np

from rfq.models import HostConfig, Product, ReplayCustomers
from r4.r4_exchange import PRODUCT_SPECS
from round4.analysis.data import BOUNDS, prices, rfqs
from round4.analysis.formulas import compile_rules


class SettlementPrices:
    def __init__(self, rows, seed=1, noise_scale=1.):
        self.rows=self.all_rows=rows
        self.f=compile_rules()
        # Expected rules are used only by organiser preflight's fair-value display.
        self.settlements={}
        for key,rule in self.f["rules"].items():
            self.settlements[key]="LAST_PRICE" if rule=="LAST_PRICE" else {
                ("CONSTANT" if k=="constant" else k):v for k,v in self.f["local"][key].items()
                if not k.startswith("shock_")}
        rng=random.Random(seed*100003+419)
        self.hidden=np.array([rng.uniform(-3**.5,3**.5) for _ in self.f["shocks"]])*noise_scale

    def initialise(self,products,rng):
        return 0,dict(self.rows[0])

    def step(self,state,dt_seconds,rng):
        if state+1>=len(self.rows):
            raise ValueError("Replay would exceed its allowed data split")
        return state+1,dict(self.rows[state+1])

    def settle(self,state):
        f=self.f
        value=f["W"]@np.array([self.rows[state][k] for k in f["roots"]])+f["c"]+f["N"]@self.hidden
        if np.any(value<=0):raise ValueError("Nonpositive synthetic settlement; model assumptions invalid")
        return dict(zip(f["ids"],value.tolist()))


def configuration(split="dev",start=0,seed=1,noise_scale=1.,limit_offset=(.05,.25)):
    rows=prices(split)
    if start<0 or start%10 or start>=len(rows):raise ValueError("Start must be an interval-aligned row inside split")
    orders=rfqs(split)
    offset=BOUNDS[split][0]//10
    orders=[{**o,"interval_id":int(o["interval_id"])-offset} for o in orders]
    pm=SettlementPrices(rows[start:],seed,noise_scale)
    products=[Product(k,v,**PRODUCT_SPECS[k]) for k,v in pm.rows[0].items()]
    customers=ReplayCustomers(orders,start_interval=start//10,limit_offset=limit_offset)
    return HostConfig(products,pm,customers,seed=seed)


def build():
    if os.environ.get('RFQ_R4_SOURCE')=='synth':
        from round4.sim.synthetic import configuration as synthetic_configuration
        return synthetic_configuration(seed=int(os.environ.get('RFQ_DEMO_SEED','1')),
                                       intervals=int(os.environ.get('RFQ_R4_INTERVALS','100')),
                                       scenario=os.environ.get('RFQ_R4_SCENARIO','fit'),
                                       rfq_count=int(os.environ.get('RFQ_DEMO_RFQS','50')))
    return configuration(os.environ.get("RFQ_R4_SPLIT","dev"),
                         int(os.environ.get("RFQ_DEMO_START","0")),
                         int(os.environ.get("RFQ_DEMO_SEED","1")))
