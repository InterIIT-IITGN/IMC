"""Compact reproducible paired statistics and the measured Pareto frontier."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics as st
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round2.sim.points import score_round


def report(source, output, draws=2000):
    payload = json.loads(Path(source).read_text())
    result = {'plan': payload['plan'], 'summary': payload['summary'],
              'python_version': sys.version,
              'elapsed_seconds': payload['elapsed_seconds'], 'bootstrap_draws': draws,
              'bootstrap_seed': 97001, 'paired': {}, 'source_hashes': {}}
    for bot in payload['plan']['bots']:
        data = (ROOT / bot['path']).read_bytes()
        result['source_hashes'][bot['label']] = hashlib.sha256(data).hexdigest()
    rng = np.random.default_rng(97001)
    for scenario, summaries in payload['summary'].items():
        rows = [r for r in payload['sessions'] if r['scenario'] == scenario]
        bylabel = {label: {r['seed']: r for r in rows if label in r['labels']} for label in summaries}
        labels = list(summaries)
        cand = 'harsh_v2'
        if cand not in labels:
            continue
        result['paired'][scenario] = {}
        for base in ('harsh_v1', 'hem_v1'):
            if base not in bylabel:
                continue
            seeds = sorted(set(bylabel[cand]) & set(bylabel[base]))
            n = len(seeds)
            sample = rng.integers(n, size=(draws,n))
            row = {}
            for key in ('pnl', 'cust_trades', 'cust_notional', 'fees'):
                delta = np.array([bylabel[cand][s]['dealers'][cand][key] -
                                  bylabel[base][s]['dealers'][base][key] for s in seeds])
                boot = delta[sample].mean(axis=1)
                row[key] = {'difference': float(delta.mean()),
                            'ci95': list(np.quantile(boot, [.025,.975]))}
            # Resample complete shared sessions so the opponent ranks and the
            # eligibility cliff are preserved. This is conditional on the model.
            scores, eligible = {}, {}
            for label in (cand,base):
                batch = [bylabel[label][s]['dealers'] for s in seeds]
                names = list(batch[0])
                values = np.array([[[d[k]['pnl'],d[k]['cust_notional'],d[k]['cust_trades']]
                                    for k in names] for d in batch])
                means = values[sample].mean(axis=1)
                scores[label] = np.array([score_round({k: (v[0],v[1]*n,v[2]*n)
                                                       for k,v in zip(names,b)})[label]['total']
                                           for b in means])
                idx = names.index(label)
                eligible[label] = float(np.mean(np.round(means[:,idx,0],2) > 0))
            row['points'] = {'difference': summaries[cand]['total']-summaries[base]['total'],
                             'ci95': list(np.quantile(scores[cand]-scores[base],[.025,.975]))}
            row['eligibility_probability'] = eligible
            result['paired'][scenario][base] = row
    labels = list(next(iter(payload['summary'].values())))
    aggregate = {label: {key: st.mean(sc[label][key] for sc in payload['summary'].values())
                         for key in ('pnl','cust_trades','cust_notional','total')}
                 for label in labels}
    metrics = ('pnl','cust_trades','cust_notional')
    frontier = [label for label in labels if not any(
        all(aggregate[other][k] >= aggregate[label][k] for k in metrics) and
        any(aggregate[other][k] > aggregate[label][k] for k in metrics)
        for other in labels if other != label)]
    result['equal_scenario_aggregate'] = aggregate
    result['empirical_pareto_frontier'] = frontier
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_text(json.dumps(result, indent=2))
    print(json.dumps({'aggregate':aggregate,'frontier':frontier},indent=2))
    for sc, bases in result['paired'].items():
        print(sc, {base:{key:r[key] for key in ('pnl','cust_trades','cust_notional','points')}
                   for base,r in bases.items()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('output')
    parser.add_argument('--draws',type=int,default=2000)
    args = parser.parse_args()
    report(args.source,args.output,args.draws)
