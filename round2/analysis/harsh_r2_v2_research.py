"""Paired R2 research: fixed opponents, shared pits, ablations, and Pareto metrics.

Use --plan FILE --output FILE. All sessions use 20 intervals and 50 RFQs.
The optional quote shortcut is checked against full schedules with --audit.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import statistics as st
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round2.analysis.harsh_r2_research import boundary_quotes
from round2.sim.r2sim import load_dealer_class, run_session
from round2.sim.points import population, score_round
from round2.sim.run import TOXIC

HARSH = 'round2/strategies/harsh_r2_v1.py'
HEM = 'round2/opponents/hem_r2_v1.py'
V2 = 'round2/strategies/harsh_r2_v2.py'


def accelerated(path):
    if path in (HEM, V2):
        base = load_dealer_class(str(ROOT / path))
        class Boundary(base):
            def quote(self, orders, market, portfolio):
                if market['price_version'] % 10 in (0, 1):
                    return super().quote(orders, market, portfolio)
                return {}
        return Boundary
    return boundary_quotes(str(ROOT / path))


def worker(task):
    scenario, candidates, seed, fast = task
    rivals = population(scenario.get('population', 'competitive'), scenario.get('population_seed', 0))
    rivals = rivals[:scenario.get('population_count', len(rivals))]
    if scenario.get('rivals') is not None:
        rivals = [(b['label'], b['path'], b.get('params', {})) for b in scenario['rivals']]
    if scenario.get('strong_rivals', False):
        rivals += [('hem_incumbent', HEM, {}), ('harsh_incumbent', HARSH, {})]
    bots = [(b['label'], b['path'], b.get('params', {})) for b in candidates] + rivals
    bots = [(label, accelerated(path) if fast else str(ROOT / path), params)
            for label, path, params in bots]
    source = scenario.get('source', 'synth')
    result = run_session(bots, seed=seed, source=source, field='none', intervals=20, rfqs=50,
                         start_row=800 + (seed * 37) % 197 if source == 'replay' else 0,
                         vol_mult=scenario.get('vol_mult', 1.), gap_mult=scenario.get('gap_mult', 1.),
                         limit_offset=tuple(scenario.get('limit_offset', [.03, .30])),
                         toxic=TOXIC.get(scenario.get('toxic', 'clean')))
    return {'scenario': scenario['name'], 'labels': [b['label'] for b in candidates],
            'seed': seed, 'dealers': result['dealers']}


def summarize(plan, rows):
    groups = {}
    for row in rows:
        for label in row['labels']:
            groups.setdefault((row['scenario'], label), []).append(row)
    out = {}
    for (scenario, label), batch in sorted(groups.items()):
        ds = [row['dealers'][label] for row in batch]
        table = {k: (st.mean(r['dealers'][k]['pnl'] for r in batch),
                     sum(r['dealers'][k]['cust_notional'] for r in batch),
                     sum(r['dealers'][k]['cust_trades'] for r in batch)) for k in batch[0]['dealers']}
        score = score_round(table)[label]
        n = len(ds)
        summary = {**score, 'sessions': n}
        for key in ('pnl', 'cust_trades', 'cust_notional', 'fees', 'edge_fair', 'exch_units', 'inventory'):
            values = [d[key] for d in ds]
            summary[key] = st.mean(values)
            summary[key + '_se'] = st.stdev(values) / n**.5 if n > 1 else 0.
        summary.update(sd=st.pstdev(d['pnl'] for d in ds),
                       p05=sorted(d['pnl'] for d in ds)[int(.05*(n-1))],
                       penalties=sum(d['penalties'] for d in ds),
                       rejects=sum(sum(d['rejects'].values()) for d in ds),
                       stops=sum(bool(d['stopped']) for d in ds),
                       max_call_ms=max(d['max_call_ms'] for d in ds))
        out.setdefault(scenario, {})[label] = summary
    return out


def run(plan, output):
    tasks = []
    for sc in plan['scenarios']:
        batches = [plan['bots']] if sc.get('mode') == 'pit' else [[b] for b in plan['bots']]
        for batch in batches:
            for i in range(plan['sessions']):
                tasks.append((sc, batch, plan['seed0'] + i, plan.get('fast', True)))
    started, rows = time.monotonic(), []
    with ProcessPoolExecutor(max_workers=plan.get('jobs', 8)) as pool:
        for i, row in enumerate(pool.map(worker, tasks, chunksize=1), 1):
            rows.append(row)
            if i % 40 == 0 or i == len(tasks):
                print(f'{i}/{len(tasks)} sessions, {time.monotonic()-started:.1f}s', flush=True)
    summary = summarize(plan, rows)
    payload = {'plan': plan, 'summary': summary, 'sessions': rows,
               'elapsed_seconds': time.monotonic()-started}
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_text(json.dumps(payload, indent=2))
    for sc, bots in summary.items():
        print('\n' + sc)
        for label, s in sorted(bots.items(), key=lambda x: -x[1]['total']):
            print(f'{label:24} pts={s["total"]:6.1f} pnl={s["pnl"]:7.2f} +/-{s["pnl_se"]:5.2f} '
                  f'orders={s["cust_trades"]:6.1f} notional={s["cust_notional"]:9.0f} '
                  f'fees={s["fees"]:5.1f} penalties={s["penalties"]:.1f} '
                  f'rejects={s["rejects"]} stops={s["stops"]}', flush=True)


def audit():
    scenarios = [dict(name='competitive', population='competitive', strong_rivals=True),
                 dict(name='replay', population='tightmm', source='replay', strong_rivals=True)]
    for path in (HEM, V2):
        for sc in scenarios:
            for seed in (84001, 84002):
                candidate = [{'label': 'candidate', 'path': path}]
                full = worker((sc, candidate, seed, False))
                fast = worker((sc, candidate, seed, True))
                for row in (full, fast):
                    for d in row['dealers'].values():
                        d.pop('max_call_ms', None)
                        d.pop('slow', None)
                assert full == fast, (path, sc, seed)
                print('PASS full/fast equality', path, sc['name'], seed, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan')
    parser.add_argument('--output')
    parser.add_argument('--audit', action='store_true')
    args = parser.parse_args()
    if args.audit:
        audit()
    else:
        run(json.loads(Path(args.plan).read_text()), args.output)
