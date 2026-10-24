"""Meaningful invariants for the Round 2 strategy; no external test dependency."""
import copy
from dataclasses import asdict
from itertools import product
import math
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round2.strategies.harsh_r2_v1 import Dealer, fair_values, bounds, tick_price
from round2.sim.r2sim import r2_products, run_session


def market(prices=None):
    px = prices or {'A':100., 'B':50., 'C':200.12, 'D':99.91, 'E':300.11}
    return {'prices':px, 'products':{p.product_id:asdict(p) for p in r2_products(px)},
            'interval_id':1, 'price_version':1, 'closing':False}


def objective(target, current, m, h):
    fair = fair_values(m['prices'])
    return sum((fair[k]-m['prices'][k])*target[k] - h*m['products'][k]['fee_per_unit']*
               abs(target[k]-current[k]) for k in target)


def test_optimizer_matches_exhaustive_search():
    rng = random.Random(93245)
    for i in range(80):
        px = {'A':100., 'B':50.}
        px.update(C=200+rng.uniform(-.3,.3), D=100+rng.uniform(-.3,.3), E=300+rng.uniform(-.5,.5))
        m = market(px)
        for k, spec in m['products'].items():
            hi,lo=rng.randrange(1,5),rng.randrange(1,5)
            spec.update(max_long=hi, max_short=lo, interval_max_long=hi, interval_max_short=lo)
        pos = {k:rng.randrange(-4,5) for k in px}
        bot = Dealer(arb_fraction=1., hysteresis=rng.uniform(1,4))
        got = bot._target(m, pos)
        target_value = objective(got, pos, m, bot.hysteresis)
        brute = -float('inf')
        for c, d, e in product(range(-4,5), repeat=3):
            a, b = -2*(c+e), -2*(d+e)
            candidate=dict(A=a,B=b,C=c,D=d,E=e)
            if any(not -bounds(m['products'][k])[1]<=v<=bounds(m['products'][k])[0]
                   for k,v in candidate.items()):
                continue
            brute = max(brute, objective(candidate, pos, m, bot.hysteresis))
        assert abs(target_value-brute)<1e-7, (i, got, target_value, brute)


def test_tick_rounding_and_bounded_history():
    from rfq.sdk import round_quote
    rng=random.Random(99)
    for tick in (.01,.05,.1,.25):
        for i in range(1000):
            px=rng.uniform(20,500)
            for side in ('BUY','SELL'):
                assert abs(tick_price(px,tick,side)-round_quote(px,tick,side))<1e-9
    bot=Dealer()
    m=market()
    for iv in range(1,300):
        m['interval_id']=iv
        o=dict(order_id=str(iv),quantity=2,product_id='A',side='BUY',expires_interval=iv)
        bot.quote([o],m,{'positions':{}})
    assert len(bot.orders)<=3 and len(bot.references)<=3


def test_worst_case_simultaneous_fills_and_ticks():
    rng = random.Random(617)
    m = market()
    for mode in ('knapsack','greedy'):
        bot = Dealer(allocation=mode, min_edge=-.01)
        for iv in range(1,60):
            m['interval_id'] = iv
            pos = {k:rng.randrange(-int(bounds(s)[1]), int(bounds(s)[0])+1)
                   for k,s in m['products'].items()}
            orders = [dict(order_id=f'{iv}-{i}',customer_id=str(i),
                           product_id=rng.choice('ABCDE'),side=rng.choice(['BUY','SELL']),
                           quantity=rng.choice([2,4,10]), expires_interval=iv) for i in range(50)]
            q = bot.quote(orders,m,{'positions':pos})
            for k,spec in m['products'].items():
                hi,lo = bounds(spec)
                buys = sum(o['quantity'] for o in orders if o['product_id']==k and
                           o['side']=='SELL' and q[o['order_id']] is not None)
                sells = sum(o['quantity'] for o in orders if o['product_id']==k and
                            o['side']=='BUY' and q[o['order_id']] is not None)
                assert pos[k]+buys<=hi+1e-9
                assert pos[k]-sells>=-lo-1e-9
            for p in q.values():
                if p is not None:
                    assert type(p) is float and math.isfinite(p) and p>0
                    assert abs(p/.01-round(p/.01))<1e-7
            assert bot.errors == 0


def test_quote_then_exchange_rebalance_is_safe():
    bot=Dealer(arb_fraction=1.,hysteresis=2.5)
    m=market({'A':100.,'B':50.,'C':200.4,'D':100.0,'E':300.4})
    pos={'A':-100.,'B':0.,'C':50.,'D':0.,'E':0.}
    orders=[dict(order_id=str(i),customer_id=str(i),product_id='C',side='BUY',
                 quantity=2,expires_interval=1) for i in range(50)]
    quotes=bot.quote(orders,m,{'positions':pos})
    after=pos.copy()
    for k,side,qty in bot.hedge(m,{'positions':pos}):
        after[k]+=qty if side=='BUY' else -qty
    sold=sum(o['quantity'] for o in orders if quotes[o['order_id']] is not None)
    assert after['C']-sold>=-bounds(m['products']['C'])[1], (after,sold)


def test_neutrality_limits_and_rejected_batch_recovery():
    bot = Dealer()
    rng = random.Random(87655)
    for closing in (False,True):
        m=market()
        m['closing']=closing
        for i in range(80):
            pos={k:rng.randrange(-100,101) for k in 'ABCDE'}
            before=copy.deepcopy(pos)
            trades=bot.hedge(m,{'positions':pos})
            assert pos==before
            new=pos.copy()
            for k,side,qty in trades:
                new[k]+=qty if side=='BUY' else -qty
            for k in 'ABCDE':
                hi,lo=bounds(m['products'][k],closing)
                assert -lo<=new[k]<=hi
            assert new['A']+2*new['C']+2*new['E']==0
            assert new['B']+2*new['D']+2*new['E']==0
            # A rejected batch means positions remain unchanged. The retry must
            # depend on the real portfolio and request the same repair.
            assert bot.hedge(m,{'positions':pos})==trades
            assert bot.hedge(m,{'positions':new})==[]
            assert bot.errors==0


def test_replay_health_and_factor_exposure():
    for seed in (111,222):
        r=run_session([('harsh',Dealer,{})],seed=seed,source='replay',start_row=800,
                      field='mixed',record=True)
        d=r['dealers']['harsh']
        assert not d['stopped'] and not d['rejects'] and d['penalties']==0
        for p in r['trace']['pos']['harsh']:
            assert p['A']+2*p['C']+2*p['E']==0
            assert p['B']+2*p['D']+2*p['E']==0


if __name__=='__main__':
    started=time.monotonic()
    for name,fn in sorted(globals().copy().items()):
        if name.startswith('test_'):
            fn()
            print('PASS',name,flush=True)
    print(f'Completed in {time.monotonic()-started:.1f}s')
