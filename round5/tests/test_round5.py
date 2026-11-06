import copy,json,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from round5.analysis.data import ROOT,prices,rfqs
from round5.sim.exchange import configuration
from round5.sim.arena import load,run_session
from round4.analysis.formulas import compile_rules,settle
from rfq.engine import increment_ok
from dataclasses import asdict
class R5Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config=configuration('train',0,19);cls.bot=load(ROOT/'round5/strategies/raj_r5_v1.py')
        cls.market={'prices':cls.config.price_model.rows[50],'price_version':50,'interval_id':5,'closing':False,'products':{p.product_id:asdict(p) for p in cls.config.products}}
        cls.pf={'positions':{},'pnl':0}
    def test_model_dimensions_and_shared_shocks(self):
        f=compile_rules(ROOT/'r5/r5_settlement_rules.csv');d=self.bot()
        self.assertEqual(d.w.shape,(300,50));np.testing.assert_allclose(d.w,f['W']);np.testing.assert_allclose(d.noise,f['N'])
        last=self.market['prices'];v=settle(f,last);recursive=dict((k,last[k]) for k in f['roots'])
        for k in f['ids'][50:]:recursive[k]=sum(x if r=='constant' else 0 if r.startswith('shock_') else x*recursive[r] for r,x in f['local'][k].items())
        np.testing.assert_allclose(list(v.values()),[recursive[k] for k in f['ids']])
    def test_prefix_reader_stops(self):
        class Lines:
            n=0
            def __enter__(s):return s
            def __exit__(s,*a):pass
            def __iter__(s):return s
            def __next__(s):
                s.n+=1
                if s.n==1:return 'time_s,round,price_version,P001\n'
                if s.n<=1802:return '0,0,0,100\n'
                raise AssertionError('suffix read')
        with patch('pathlib.Path.open',return_value=Lines()):self.assertEqual(len(prices()),1801)
        with self.assertRaises(KeyError):prices('holdout')
        self.assertEqual(len(rfqs()),18000)
    def test_quotes_unknown_customers_and_ticks(self):
        d=self.bot();self.assertEqual(d.types,{})
        orders=[{'order_id':str(i),'product_id':f'P{i+1:03d}','quantity':4,'side':'BUY','customer_id':'unknown'} for i in range(100)]
        q=d.quote(orders,self.market,self.pf);self.assertEqual(len(q),100)
        for k,v in q.items():
            if v is not None:self.assertTrue(increment_ok(v,.01));self.assertTrue(np.isfinite(v));self.assertGreater(v,0)
        json.dumps(q)
    def test_action_cap_prioritizes_penalty_repairs(self):
        m=copy.deepcopy(self.market);m['closing']=True
        pf={'positions':{k:100. for k in m['prices']},'pnl':0}
        d=self.bot();tr=d.hedge(m,pf);self.assertEqual(len(tr),200)
        high=max(m['products'],key=lambda k:m['products'][k]['breach_penalty_per_unit'])
        self.assertIn(high,[t[0] for t in tr])
        for k,side,q in tr:
            self.assertEqual(side,'SELL');self.assertTrue(increment_ok(q,1))
            self.assertLessEqual(100-q,m['products'][k]['max_long'])
    def test_missing_snapshot_and_nontradable(self):
        m=copy.deepcopy(self.market);del m['prices']['P001'];m['products']['P002']['tradable_against_exchange']=False
        tr=self.bot().hedge(m,{'positions':{'P002':10,'P300':3},'pnl':0});self.assertEqual(tr,[('P300','SELL',3)])
    def test_short_engine_and_split_guard(self):
        bots=[{'name':'port','path':'round5/strategies/raj_r5_v1.py'},{'name':'starter','path':'r5/r5_participant.py'}]
        r=run_session(bots,source='replay',split='dev',intervals=2,seed=981)
        for v in r['dealers'].values():self.assertIsNone(v['stopped']);self.assertFalse(v['rejects']);self.assertEqual(v['penalties_paid'],0)
        with self.assertRaises(ValueError):run_session(bots,source='replay',split='dev',intervals=100)
if __name__=='__main__':unittest.main()
