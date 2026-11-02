"""Contract and accounting regressions; synthetic/training inputs exclusively."""
import ast
import builtins
import copy
from dataclasses import asdict
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from round4.sim import r4sim as S
from eval.points.official_points import score_round

PATH=ROOT/'round4/strategies/harsh_r4_v1.py'
spec=importlib.util.spec_from_file_location('harsh_r4_contract',PATH)
M=importlib.util.module_from_spec(spec);spec.loader.exec_module(M)


class Contract(unittest.TestCase):
    def setUp(self):
        self.bot=M.Dealer()
        self.prices=S.SynthPrices(909,intervals=100)._row(80)
        self.market=dict(prices=self.prices,price_version=80,interval_id=8,closing=False,
                         products={p.product_id:asdict(p) for p in S.make_products(self.prices)})
        self.pf=dict(positions={},pnl=10000.)
        self.orders=[dict(order_id=str(i),product_id=k,customer_id='AU3P',side='BUY',quantity=10.) for i,k in enumerate(S.PIDS)]

    def test_exact_rules_and_shared_draws(self):
        b=self.bot;b._observe(self.market)
        np.testing.assert_allclose(b.w,S.W,atol=1e-12)
        np.testing.assert_allclose(b.c,S.CVEC,atol=1e-12)
        np.testing.assert_allclose(b.fair,[S.formula_fair(self.prices,k) for k in S.PIDS],atol=1e-9)
        np.testing.assert_allclose(b.noise[33],2*b.noise[30],atol=1e-12)
        np.testing.assert_allclose(b.noise[49],-b.noise[30],atol=1e-12)
        rng=np.random.default_rng(19)
        for _ in range(4):
            z=rng.uniform(-3**.5,3**.5,30);draws={};j=0
            for k,(_,_,terms) in S.RULE_TEXT.items():
                if terms:
                    draws[k]=[]
                    for lo,hi in terms:
                        draws[k].append((lo+hi)/2+(hi-lo)/12**.5*z[j]);j+=1
            settle=S.settle({k:self.prices[k] for k in S.PIDS[:30]},draws)
            np.testing.assert_allclose([settle[k] for k in S.PIDS],b.fair+b.noise@z,atol=1e-8)

    def test_live_limits_lots_and_no_mutation(self):
        m=copy.deepcopy(self.market);pf=copy.deepcopy(self.pf)
        pf['positions']={k:200. if i%2 else -200. for i,k in enumerate(S.PIDS)}
        m['products']['P031']['lot_size']=2.
        for closing in (False,True):
            m['closing']=closing
            before=copy.deepcopy((m,pf));trades=self.bot.hedge(m,pf)
            self.assertEqual((m,pf),before);self.assertLessEqual(len(trades),200)
            after=pf['positions'].copy()
            for k,side,q in trades:
                s=m['products'][k];self.assertGreater(q,0)
                self.assertAlmostEqual(q/s['lot_size'],round(q/s['lot_size']))
                after[k]+=q*(1 if side=='BUY' else -1)
            for k,p in after.items():
                s=m['products'][k];prefix='' if closing else 'interval_'
                self.assertLessEqual(p,s[prefix+'max_long']+1e-8)
                self.assertGreaterEqual(p,-s[prefix+'max_short']-1e-8)
        # A live spec update must replace cached limits.
        m['closing']=False;m['products']['P031']['interval_max_long']=2.
        self.bot._observe(m);q,_,hi=self.bot._target(m,self.bot._position(pf))
        self.assertEqual(hi[30],2.);self.assertLessEqual(q[30],2.)

    def test_quotes_and_callback_order(self):
        q=self.bot.quote(self.orders,self.market,self.pf)
        for o in self.orders:
            v=q[o['order_id']]
            if v is not None:
                self.assertTrue(np.isfinite(v));self.assertGreater(v,0)
                self.assertAlmostEqual(v/.01,round(v/.01),places=5)
        old=self.orders[0];self.market['interval_id']=9
        self.bot.quote([dict(self.orders[1],order_id='next')],self.market,self.pf)
        self.bot.on_customer_result(dict(order_id=old['order_id'],price=q[old['order_id']],quantity=10,traded=True))
        self.assertEqual(self.bot.wins.get('us'),1)
        self.bot.on_customer_result(dict(order_id=old['order_id'],price=q[old['order_id']],quantity=10,traded=True))
        self.assertEqual(self.bot.wins.get('us'),1)

    def test_missing_data_withdraws_and_reduces(self):
        self.bot.quote(self.orders,self.market,self.pf)
        del self.market['prices']['P001']
        self.assertTrue(all(v is None for v in self.bot.quote(self.orders,self.market,self.pf).values()))
        self.pf['positions']={'P031':4.}
        self.assertEqual(self.bot.hedge(self.market,self.pf),[('P031','SELL',4.)])

    def test_nontradable_and_no_io(self):
        self.market['products']['P031']['tradable_against_exchange']=False
        self.pf['positions']={'P031':4.}
        with patch.object(builtins,'open',side_effect=AssertionError('runtime file I/O')):
            self.assertIsNone(self.bot.quote(self.orders,self.market,self.pf)['30'])
            self.assertNotIn('P031',[v[0] for v in self.bot.hedge(self.market,self.pf)])
        tree=ast.parse(PATH.read_text())
        imports=[]
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):imports.extend(n.name for n in node.names)
            if isinstance(node,ast.ImportFrom):imports.append(node.module)
        self.assertEqual(set(imports),{'math','numpy','rfq.sdk'})

    def test_fresh_session_and_zero_profit_budget(self):
        other=M.Dealer()
        self.bot.wins['us']=99;self.bot.spent=123.
        self.assertEqual(other.wins,{})
        self.assertEqual(other.spent,0.)
        # A rule-consistent synthetic snapshot removes the basis opportunity.
        roots=np.array([self.prices[k] for k in S.PIDS[:30]])
        p=S.W@roots+S.CVEC
        self.market['prices']=dict(zip(S.PIDS,p.tolist()))
        self.market['price_version']=81
        guarded=M.Dealer(seed_budget=0.,basis_guard=False)
        pf=dict(pnl=-10000.,positions={})
        orders=[dict(order_id='base',product_id='P001',customer_id='CJ4N',side='BUY',quantity=2.)]
        quote=guarded.quote(orders,self.market,pf)['base']
        self.assertIsNotNone(quote)
        self.assertGreaterEqual(quote,roots[0]+.01-1e-8)

    def test_scoring_matches_attached_results(self):
        with open(ROOT/'r3/organiser_scoring_linear.csv') as f:
            import csv
            rows=list(csv.DictReader(f))
        d={r['team']:(float(r['mean_pnl']),float(r['customer_notional']),int(float(r['customer_orders']))) for r in rows}
        got=score_round(d,1000,True)
        for r in rows:
            self.assertAlmostEqual(got[r['team']]['total'],float(r['total_points']),delta=.02)
        self.assertAlmostEqual(got['3089']['total'],1497.04,delta=.02)

    def test_affine_learner_recovers_cash_and_volatility_cost(self):
        bot=M.Dealer(auction=True,local=False,subsidy_cash=0.,subsidy_volume=0.,subsidy_order=0.)
        bucket=(True,0,'BUY',2.)
        # A rival pays $16 per RFQ plus .4 volatility units per filled unit.
        for j,vol in enumerate(np.linspace(.1,5.,30)):
            oid='learn'+str(j)
            bot.info[oid]=(1,100.,bucket,1.,float(vol),0,8)
            bot.on_customer_result(dict(order_id=oid,price=100.-8.-.4*vol,
                                        quantity=2.,winner='dealer_99',traded=False))
        orders=[dict(order_id='new2',product_id='P001',quantity=2.,side='BUY',customer_id='GY8M'),
                dict(order_id='new4',product_id='P001',quantity=4.,side='BUY',customer_id='GY8M')]
        q=bot.quote(orders,self.market,dict(pnl=100000.,positions={}))
        expected=self.prices['P001']-8.-.4*bot.vol[0]-.01-.5
        self.assertAlmostEqual(q['new2'],expected,delta=.010001)
        # Size four must not borrow a per-order estimate fitted to size two.
        self.assertGreater(q['new4'],self.prices['P001'])

    def test_absent_basis_abstains_and_flattens(self):
        b=M.Dealer(basis_guard=True,auction=True,allocate=True)
        roots=np.array([self.prices[k] for k in S.PIDS[:30]])
        self.market['prices']=dict(zip(S.PIDS,(S.W@roots+S.CVEC).tolist()))
        self.assertTrue(all(v is None for v in b.quote(self.orders,self.market,self.pf).values()))
        self.assertFalse(b.opportunity)
        self.assertEqual(b.hedge(self.market,dict(positions={'P001':2.},pnl=0.)),[('P001','SELL',2.)])

    def test_scarce_budget_funds_a_complete_bid(self):
        b=M.Dealer(auction=True,allocate=True,local=False,subsidy_cash=0.,subsidy_volume=0.,
                   subsidy_order=0.,seed_budget=0.,spend_fraction=.4)
        bucket=(True,0,'BUY',2.)
        for j,vol in enumerate(np.linspace(.1,5.,30)):
            oid='price'+str(j);b.info[oid]=(1,100.,bucket,1.,float(vol),0,8)
            b.on_customer_result(dict(order_id=oid,price=87.5,quantity=2.,winner='rival',traded=False))
        orders=[dict(order_id=k,product_id=k,side='BUY',quantity=2.,customer_id='GY8M') for k in S.PIDS[:3]]
        quotes=b.quote(orders,self.market,dict(pnl=100.,positions={}))
        # A $40 budget can fully compete for one ~$26 order, rather than pay
        # shallow subsidies on three orders and lose all three auctions.
        competitive=[o for o in orders if quotes[o['order_id']]<self.prices[o['product_id']]-10.]
        self.assertEqual(len(competitive),1)

    def test_local_winner_price_is_product_side_and_size_specific(self):
        b=M.Dealer(auction=True,local=True,subsidy_cash=0.,subsidy_volume=0.,subsidy_order=0.)
        self.assertTrue(b._observe(self.market))
        b.info['observed']=(1,100.,(True,0,'BUY',2.),1.,float(b.vol[0]),0,8)
        b.on_customer_result(dict(order_id='observed',price=90.,quantity=2.,winner='rival',traded=False))
        orders=[dict(order_id='same',product_id='P001',side='BUY',quantity=2.,customer_id='GY8M'),
                dict(order_id='other',product_id='P002',side='BUY',quantity=2.,customer_id='GY8M'),
                dict(order_id='reverse',product_id='P001',side='SELL',quantity=2.,customer_id='GY8M')]
        quotes=b.quote(orders,self.market,dict(pnl=100000.,positions={}))
        self.assertAlmostEqual(quotes['same'],self.prices['P001']-10.-.5-.01,delta=.010001)
        self.assertGreater(quotes['other'],self.prices['P002'])
        self.assertLess(quotes['reverse'],self.prices['P001'])


if __name__=='__main__':unittest.main()
