"""Reproducible price diagnostics and paired 24-team strategy research.

Run with Python 3.11 from the repository root. A JSON plan contains
`bots`, `scenarios`, `seed0`, `sessions`, `rounds`, and optionally `jobs`.
Unlike points.py, use 23 opponents by adding a strong existing v7 bot.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
import math
from pathlib import Path
import statistics as st
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round2.sim.r2sim import run_session, load_dealer_class
from round2.sim.points import population, score_round
from round2.sim.run import TOXIC


_BOUNDARY_CLASSES={}


def boundary_quotes(src):
    """Exact research acceleration for the explicitly audited local bots.

    RFQs match only at tick 10. Intermediate private quote replacements have
    no effect on prices, rivals, results, or either bot's hedge logic. Preserve
    first/last quote calls and v7's price observations. The random-edge rivals
    draw once per RFQ, in that first call. Never apply this to arbitrary bots
    (per-call randomness or toxicity estimators can have other path state).
    Disable with fast_quotes=false to run the unmodified callback schedule.
    """
    audited=('kalp_r2_v7.py','harsh_r2_v1.py','harsh_r2_adversary.py',
             'op_formula_tight.py','op_gap_arb.py','op_learner.py','op_mid_fixed.py',
             'op_r1_lossleader.py','op_random_edge.py','op_skew_mm.py','op_wide_passive.py')
    if Path(src).name not in audited:
        return src
    key=str(src)
    if key not in _BOUNDARY_CLASSES:
        original=load_dealer_class(src)
        class BoundaryDealer(original):
            def quote(self,orders,market,portfolio):
                if market['price_version']%10 in (0,1):
                    return super().quote(orders,market,portfolio)
                observe=getattr(self,'_observe_prices',None)
                if observe:
                    observe(market)
                return {}
        _BOUNDARY_CLASSES[key]=BoundaryDealer
    return _BOUNDARY_CLASSES[key]


def diagnostics():
    with (ROOT/'round2/data/r2_data.csv').open() as f:
        rows = list(csv.DictReader(f))
    p = {k: [float(r[k]) for r in rows] for k in 'ABCDE'}
    def stats(x):
        return {'mean': st.mean(x), 'sd': st.pstdev(x), 'min': min(x), 'max': max(x)}
    out = {'rows': len(rows), 'factors': {}, 'gaps': {}}
    for k in 'AB':
        ret = [math.log(b/a) for a, b in zip(p[k], p[k][1:])]
        out['factors'][k] = {'log_returns': stats(ret),
                             'absolute_changes': stats([b-a for a, b in zip(p[k], p[k][1:])])}
    gaps = {'C': [c-2*a for a, c in zip(p['A'], p['C'])],
            'D': [d-2*b for b, d in zip(p['B'], p['D'])],
            'E': [e-c-d for c, d, e in zip(p['C'], p['D'], p['E'])]}
    for k, g in gaps.items():
        # Fit only the first 800 rows; reserve the tail for replay confirmation.
        x, y = g[:799], g[1:800]
        xm, ym = st.mean(x), st.mean(y)
        phi = sum((a-xm)*(b-ym) for a, b in zip(x, y))/sum((a-xm)**2 for a in x)
        intercept = ym-phi*xm
        noise = [b-intercept-phi*a for a, b in zip(x, y)]
        out['gaps'][k] = {**stats(g[:800]), 'phi': phi,
                          'half_life_seconds': .5*math.log(.5)/math.log(phi),
                          'innovation_sd': st.pstdev(noise), 'holdout': stats(g[800:])}
    return out


def worker(task):
    label, path, params, scenario, seed, index = task
    pop = population(scenario.get('population', 'competitive'), scenario.get('population_seed', 0))
    if scenario.get('teams', 24) == 24:
        pop += [('incumbent_v7', str(ROOT/'round2/strategies/kalp_r2_v7.py'), {})]
    if scenario.get('extra_rivals'):
        pop = [(f'extra_{i}', str(ROOT/b['path']), b.get('params', {}))
               for i, b in enumerate(scenario['extra_rivals'])]
    kw = dict(seed=seed, field='none', intervals=20, rfqs=50,
              source=scenario.get('source', 'synth'),
              vol_mult=scenario.get('vol_mult', 1.0), gap_mult=scenario.get('gap_mult', 1.0),
              limit_offset=tuple(scenario.get('limit_offset', [.03, .30])),
              toxic=TOXIC.get(scenario.get('toxic', 'clean')))
    if kw['source'] == 'replay':
        # Disjoint price holdout: never wraps back into the first 800 fit rows.
        kw['start_row'] = 800 + (seed*37) % 197
    bots=[(label,str(ROOT/path),params)]+pop
    if scenario.get('fast_quotes',False):
        bots=[(lab,boundary_quotes(src),pa) for lab,src,pa in bots]
    r = run_session(bots, **kw)
    return index, seed, r['dealers']


def run(plan, output):
    tasks = []
    sessions, rounds = plan.get('sessions', 100), plan.get('rounds', 1)
    for sc in plan['scenarios']:
        for b in plan['bots']:
            for i in range(sessions*rounds):
                tasks.append((b['label'], b['path'], b.get('params', {}), sc,
                              plan.get('seed0', 10001)+i, (sc['name'], b['label'], i//sessions)))
    started = time.monotonic()
    results = []
    with ProcessPoolExecutor(max_workers=plan.get('jobs', 6)) as pool:
        for i, r in enumerate(pool.map(worker, tasks, chunksize=2), 1):
            results.append(r)
            if i % 20 == 0 or i == len(tasks):
                print(f'{i}/{len(tasks)} sessions, {time.monotonic()-started:.1f}s', flush=True)
    groups = {}
    for index, seed, d in results:
        groups.setdefault(index, []).append((seed, d))
    summary = {}
    for (sc, label, rd), batch in sorted(groups.items()):
        table = {lab: (st.mean(d[lab]['pnl'] for _, d in batch),
                       sum(d[lab]['cust_notional'] for _, d in batch),
                       sum(d[lab]['cust_trades'] for _, d in batch)) for lab in batch[0][1]}
        score = score_round(table)[label]
        ds = [d[label] for _, d in batch]
        pnl = [d['pnl'] for d in ds]
        row = {**score, 'round': rd, 'mean_pnl': st.mean(pnl), 'sd_pnl': st.pstdev(pnl),
               'se_pnl': st.stdev(pnl)/len(pnl)**.5 if len(pnl)>1 else 0,
               'min_pnl': min(pnl), 'negative_sessions': sum(x<=0 for x in pnl),
               'orders_per_session': st.mean(d['cust_trades'] for d in ds),
               'notional_per_session': st.mean(d['cust_notional'] for d in ds),
               'edge_per_session': st.mean(d['edge_fair'] for d in ds),
               'penalties': sum(d['penalties'] for d in ds),
               'stops': sum(bool(d['stopped']) for d in ds),
               'rejects': sum(sum(d['rejects'].values()) for d in ds),
               'max_call_ms': max(d['max_call_ms'] for d in ds)}
        summary.setdefault(sc, {}).setdefault(label, []).append(row)
    payload = {'plan': plan, 'summary': summary,
               'sessions': [{'index': list(index), 'seed': seed, 'dealers': d} for index, seed, d in results],
               'elapsed_seconds': time.monotonic()-started}
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2))
    print_summary(summary)


def print_summary(summary):
    for sc, bots in summary.items():
        print('\n'+sc)
        for label, rs in sorted(bots.items(), key=lambda x: -st.mean(r['total'] for r in x[1])):
            avg = lambda k: st.mean(r[k] for r in rs)
            print(f'{label:24} points={avg("total"):6.1f} pnl={avg("mean_pnl"):7.1f} '
                  f'sd={avg("sd_pnl"):6.1f} orders={avg("orders_per_session"):6.1f} '
                  f'ranks={avg("rk_pnl") if all(r["rk_pnl"] for r in rs) else "-"}/'
                  f'{avg("rk_vol") if all(r["rk_vol"] for r in rs) else "-"}/'
                  f'{avg("rk_ord") if all(r["rk_ord"] for r in rs) else "-"} '
                  f'eligible={sum(r["eligible"] for r in rs)}/{len(rs)} '
                  f'stops={sum(r["stops"] for r in rs)} penalties={sum(r["penalties"] for r in rs):.1f}', flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--plan')
    ap.add_argument('--output', default='out/harsh_r2/research.json')
    ap.add_argument('--diagnostics', action='store_true')
    a = ap.parse_args()
    if a.diagnostics:
        d = diagnostics()
        print(json.dumps(d, indent=2))
        Path(a.output).parent.mkdir(parents=True, exist_ok=True)
        Path(a.output).write_text(json.dumps(d, indent=2))
    elif a.plan:
        run(json.loads(Path(a.plan).read_text()), a.output)
