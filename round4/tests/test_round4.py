import copy
from dataclasses import asdict
import json
import math
from pathlib import Path
import random
import tempfile
import time
import unittest
from unittest.mock import patch

import numpy as np

from rfq.engine import Engine,increment_ok
from rfq.models import Product
from round4.analysis.data import ROOT,BOUNDS,prices
from round4.analysis.formulas import compile_rules,settle
from round4.sim.arena import Store,load,run_session,scores
from round4.sim.exchange import configuration,SettlementPrices


class Round4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dealer=load(ROOT/'round4/strategies/raj_r4_v4.py')
        cls.config=configuration('train',0,9)
        cls.market={'prices':cls.config.price_model.rows[30], 'price_version':31,
                    'products':{p.product_id:asdict(p) for p in cls.config.products},
                    'interval_id':4,'closing':False}
        cls.pf={'positions':{k:0. for k in cls.market['prices']},'pnl':0.}

    def test_graph_matches_independent_recursive_evaluation(self):
        f=compile_rules();last=self.market['prices'];means=settle(f,last)
        recursive={k:last[k] for k in f['roots']}
        for k in f['ids'][30:]:
            recursive[k]=sum(v if r=='constant' else 0 if r.startswith('shock_') else v*recursive[r]
                             for r,v in f['local'][k].items())
        np.testing.assert_allclose(list(means.values()),list(recursive.values()))
        bot=self.dealer()
        np.testing.assert_allclose(bot.w,f['W']);np.testing.assert_allclose(bot.noise,f['N'])

    def test_inherited_shock_is_shared_not_independently_redrawn(self):
        f=compile_rules();last=self.market['prices'];rng=random.Random(19)
        for _ in range(100):
            s=settle(f,last,rng)
            self.assertAlmostEqual(s['P034'],2*s['P031'])
            self.assertAlmostEqual(s['P115'],2*s['P032'])
            self.assertAlmostEqual(s['P175'],1.5*s['P077'])
        self.assertAlmostEqual(np.linalg.norm(f['N'][131]),448.3333952911977)
        q=np.zeros(200);q[33]=1;q[30]=-2
        self.assertLess(np.linalg.norm(q@f['N']),1e-10)

    def test_rand_draw_once_per_session_and_hidden(self):
        pm=SettlementPrices(self.config.price_model.rows[:110],seed=1)
        self.assertEqual(pm.settle(10),pm.settle(10))
        other=SettlementPrices(self.config.price_model.rows[:110],seed=2)
        self.assertNotEqual(pm.settle(10),other.settle(10))
        self.assertNotIn('hidden',self.market)

    def test_parser_rejects_executable_expressions_and_cycles(self):
        for expression in ["__import__('os').system('echo no')",'P001*P001','P002+1']:
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/'rules.csv';p.write_text('product,settlement\nP001,LAST_PRICE\nP002,'+expression+'\n')
                with self.assertRaises(ValueError):compile_rules(p)

    def test_train_loader_stops_before_development_or_holdout(self):
        self.assertEqual(BOUNDS['train'],(0,1801))
        # A sentinel stream raises if a consumer asks for any later CSV row.
        class Lines:
            def __enter__(self):return self
            def __exit__(self,*a):pass
            def __iter__(self):return self
            def __next__(self):
                self.n+=1
                if self.n==1:return 'time_s,round,price_version,P001\n'
                if self.n<=1802:return '0,0,0,100\n'
                raise AssertionError('read beyond training prefix')
            n=0
        with patch('pathlib.Path.open',return_value=Lines()):self.assertEqual(len(prices('train')),1801)
        with self.assertRaises(KeyError):prices('holdout')

    def test_no_duplicate_flow_on_requotes_or_hedges(self):
        d=self.dealer();m=copy.deepcopy(self.market)
        o=[{'order_id':'x','product_id':'P031','customer_id':'AU3P','quantity':2,'side':'BUY'}]
        d.quote(o,m,self.pf);f=d.flow.copy();mom=d.mom.copy()
        for _ in range(5):d.quote(o,m,self.pf);d.hedge(m,self.pf)
        np.testing.assert_array_equal(f,d.flow);np.testing.assert_array_equal(mom,d.mom)
        self.assertGreater(np.linalg.norm(f),0)

    def test_unknown_order_explicitly_withdrawn_and_partial_market_flattens(self):
        d=self.dealer();m=copy.deepcopy(self.market)
        orders=[{'order_id':'bad','product_id':'unknown','quantity':2,'side':'BUY','customer_id':'AU3P'}]
        self.assertEqual(d.quote(orders,m,self.pf),{'bad':None})
        del m['prices']['P001'];pf=copy.deepcopy(self.pf);pf['positions']['P002']=7
        self.assertEqual(d.hedge(m,pf),[('P002','SELL',7.)])

    def test_tick_rounding_fees_and_no_io_contract(self):
        m=copy.deepcopy(self.market);m['products']['P001']['tick_size']=.05
        orders=[{'order_id':s,'product_id':'P001','customer_id':'notlisted','quantity':4,'side':s} for s in ['BUY','SELL']]
        for funded in [False,True]:
            d=self.dealer(seed_budget=300 if funded else 0,subsidy_fraction=0)
            result=d.quote(orders,m,self.pf)
            for value in result.values():
                self.assertTrue(increment_ok(value,.05));self.assertTrue(math.isfinite(value))
            if not funded:self.assertGreaterEqual(result['BUY'],result['SELL'])
            else:self.assertLess(result['BUY'],result['SELL'])
            json.dumps(result)

    def test_asymmetric_fractional_limits_multiplers_and_closing(self):
        d=self.dealer();m=copy.deepcopy(self.market);m['closing']=True
        pf=copy.deepcopy(self.pf)
        for i,k in enumerate(m['products']):
            s=m['products'][k];s.update(lot_size=.1,max_long=3.7,max_short=2.3,multiplier=2.5)
            pf['positions'][k]=10. if i%2 else -10.
        actions=d.hedge(m,pf)
        self.assertLessEqual(len(actions),200)
        after=pf['positions'].copy()
        for k,side,q in actions:
            self.assertTrue(increment_ok(q,.1),(k,q));after[k]+=q if side=='BUY' else -q
        for k,q in after.items():self.assertLessEqual(q,3.7+1e-8);self.assertGreaterEqual(q,-2.3-1e-8)

    def test_nontradable_product_preserved_not_silently_hedged(self):
        d=self.dealer();m=copy.deepcopy(self.market);pf=copy.deepcopy(self.pf)
        m['products']['P031']['tradable_against_exchange']=False;pf['positions']['P031']=2
        actions=d.hedge(m,pf)
        self.assertNotIn('P031',[a[0] for a in actions])

    def test_scoring_ties_eligibility_and_two_interpretations(self):
        data={'a':{'mean_pnl':5.,'customer_trades':2,'customer_notional':20.},
              'b':{'mean_pnl':5.,'customer_trades':0,'customer_notional':0.},
              'c':{'mean_pnl':0.,'customer_trades':100,'customer_notional':100.}}
        squared=scores(data);linear=scores(data,'linear_eligible')
        self.assertAlmostEqual(squared['a']['points_pnl'],(1000+1000*(2/3)**2)/2)
        self.assertEqual(linear['a']['points_pnl'],750)
        self.assertEqual(linear['a']['points_volume'],500)
        self.assertEqual(squared['b']['points_orders'],0);self.assertEqual(squared['c']['total_points'],0)

    def test_paired_engine_session_and_endpoint_guard(self):
        bots=[{'name':'candidate','path':'round4/strategies/raj_r4_v4.py'}]
        a=run_session(bots,seed=411,start=0,intervals=2,split='train')
        b=run_session(bots,seed=411,start=0,intervals=2,split='train')
        x=a['dealers']['candidate'];y=b['dealers']['candidate']
        self.assertEqual(x['pnl'],y['pnl']);self.assertEqual(x['customer_trades'],y['customer_trades'])
        self.assertIsNone(x['stopped']);self.assertEqual(x['rejects'],{});self.assertEqual(x['penalties_paid'],0)
        self.assertLess(x['max_call_ms'],1000)
        with self.assertRaises(ValueError):run_session(bots,start=400,intervals=10)

    def test_synthetic_full_session_length_and_causal_prefix(self):
        from round4.sim.synthetic import configuration as synthetic
        a=synthetic(seed=51999,intervals=100)
        b=synthetic(seed=51999,intervals=10)
        self.assertEqual(len(a.price_model.rows),1004)
        # At row100 the long session emits another RFQ batch, while the short
        # one enters its final hedge window. Prices may diverge from row101.
        self.assertEqual(a.price_model.rows[:101],b.price_model.rows[:101])
        self.assertEqual(sum(len(v) for v in a.customer_model.by_interval.values()),5000)
        self.assertTrue(all(len(v)==50 for v in a.customer_model.by_interval.values()))
        self.assertEqual(a.price_model.settle(1003),a.price_model.settle(1003))


    def test_total_formula_gap_ignores_intermediate_exchange_basis(self):
        import numpy as np
        d=self.dealer(flow_weight=0,trend_weight=0)
        m=copy.deepcopy(self.market)
        d._observe(m)
        expected=(d.w@d.last[:30]+d.constants-d.last)*(1-.93**6)
        np.testing.assert_allclose(d._forecast(6),expected)
        np.testing.assert_allclose(d._forecast(2,terminal=True),d.w@d.last[:30]+d.constants-d.last)

    def test_kalp_adapter_refuses_whole_history(self):
        from round4.sim import r4sim
        with self.assertRaises(RuntimeError):r4sim.history()


if __name__=='__main__':unittest.main()
