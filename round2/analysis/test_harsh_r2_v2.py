"""Neutral optimizer, simultaneous-fill safety, and continuation-price invariants."""
import copy
from itertools import product
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round2.analysis import test_harsh_r2 as inherited
from round2.strategies.harsh_r2_v2 import Dealer, bounds, fair_values


def test_inherited_safety_invariants():
    original = inherited.Dealer
    inherited.Dealer = Dealer
    try:
        for name, fn in sorted(vars(inherited).items()):
            if name.startswith('test_'):
                if name == 'test_optimizer_matches_exhaustive_search':
                    # The capacity-aware objective is checked separately below.
                    continue
                fn()
    finally:
        inherited.Dealer = original


def test_capacity_optimizer_exhaustive():
    rng = random.Random(95101)
    for _ in range(65):
        m = inherited.market(dict(A=100., B=50., C=200+rng.uniform(-.4,.4),
                                  D=100+rng.uniform(-.4,.4), E=300+rng.uniform(-.5,.5)))
        for spec in m['products'].values():
            hi, lo = rng.randrange(2,5), rng.randrange(2,5)
            spec.update(max_long=hi, max_short=lo, interval_max_long=hi, interval_max_short=lo)
        pos = {k: rng.randrange(-4,5) for k in 'ABCDE'}
        bot = Dealer(hysteresis=rng.uniform(1,4), reserve_units=rng.randrange(1,3),
                     capacity_value=rng.uniform(.01,.15))
        def value(target):
            penalty = 0.
            for k, x in target.items():
                hi, lo = bounds(m['products'][k])
                penalty += bot.capacity_value * max(x-max(0,hi-bot.reserve_units),
                                                     -x-max(0,lo-bot.reserve_units), 0)
            return inherited.objective(target, pos, m, bot.hysteresis) - penalty
        brute = -float('inf')
        for c, d, e in product(range(-4,5), repeat=3):
            target = dict(A=-2*(c+e), B=-2*(d+e), C=c, D=d, E=e)
            if any(not -bounds(m['products'][k])[1] <= x <= bounds(m['products'][k])[0]
                   for k, x in target.items()):
                continue
            brute = max(brute, value(target))
        assert abs(value(bot._target(m,pos))-brute) < 1e-8


def test_economic_continuation_and_no_input_mutation():
    m = inherited.market(dict(A=100., B=50., C=200., D=100., E=300.))
    bot = Dealer(cost_weight=1., kappa_skew=0.)
    pos = dict.fromkeys('ABCDE', 0.)
    # At zero gaps the cheapest offset of a root fill costs exactly its fee.
    before = bot._continuation(m,pos)
    for k in 'AB':
        after = dict(pos)
        after[k] = -4.
        assert abs((bot._continuation(m,after)-before)/4 + .01) < 1e-9
    orders = [dict(order_id=str(i), product_id=k, quantity=4, side=side, expires_interval=1)
              for i, (k, side) in enumerate(product('ABCDE', ('BUY','SELL')))]
    snapshot = copy.deepcopy((m,pos,orders))
    quotes = bot.quote(orders,m,{'positions':pos})
    assert (m,pos,orders) == snapshot
    assert any(p is not None for p in quotes.values())
    assert bot.errors == 0


if __name__ == '__main__':
    started = time.monotonic()
    for name, fn in sorted(globals().copy().items()):
        if name.startswith('test_'):
            fn()
            print('PASS', name, flush=True)
    print(f'Completed in {time.monotonic()-started:.1f}s')
