"""Compact actual frozen outcomes without refitting or selecting new parameters."""
import hashlib
import json
from pathlib import Path

import numpy as np

from round4.analysis.data import ROOT
from round4.sim.arena import scores


def main():
    frozen=json.loads((ROOT/'round4/reports/freeze.json').read_text())
    candidate=ROOT/frozen['candidate']
    if hashlib.sha256(candidate.read_bytes()).hexdigest()!=frozen['sha256']:
        raise ValueError('Frozen bot changed; old results cannot validate it')
    cells={}
    for scenario in ('fit','no_signal','volatile','basis_walk'):
        path=ROOT/f'out/round4_research/frozen_{scenario}.json'
        if not path.exists():raise FileNotFoundError(f'Evaluation incomplete: {path}')
        r=json.loads(path.read_text())
        if r['provenance'][0]['sha256']!=frozen['sha256']:raise ValueError('Mismatched evaluated source')
        s=r['summary'];names=list(s['stats']);rows=r['sessions']
        arrays={k:np.array([[x['dealers'][k][m] for m in ['pnl','customer_notional','customer_trades']] for x in rows]) for k in names}
        rng=np.random.default_rng(210719)
        rank_samples={mode:{k:[] for k in names} for mode in ['pdf_squared','linear_eligible']}
        differences={k:[] for k in names if k!='raj_frozen'}
        for _ in range(1000):
            take=rng.integers(0,len(rows),len(rows))
            metrics={k:{'mean_pnl':float(a[take,0].mean()),'customer_notional':float(a[take,1].sum()),
                        'customer_trades':float(a[take,2].sum())} for k,a in arrays.items()}
            for mode in rank_samples:
                points=scores(metrics,mode)
                for k in names:
                    rank_samples[mode][k].append(
                        1+sum(v['total_points']>points[k]['total_points']+1e-9 for v in points.values())
                        if metrics[k]['mean_pnl']>0 else len(names)+1)
            for k in differences:differences[k].append(metrics['raj_frozen']['mean_pnl']-metrics[k]['mean_pnl'])
        uncertainty={'interpretation':'Conditional on this fitted generator and declared field; not real competition win probabilities.',
                     'paired_pnl_difference_95pct':{k:np.quantile(v,[.025,.975]).tolist() for k,v in differences.items()},
                     'bootstrap_first_or_tied_fraction':{mode:{k:float(np.mean(np.array(v)==1)) for k,v in by.items()} for mode,by in rank_samples.items()}}
        for k in names:
            a=np.sort(arrays[k][:,0]);s['stats'][k]['worst_decile_mean']=float(a[:max(1,int(np.ceil(len(a)*.1)))].mean())
        compact={'provenance':r['provenance'],'spec':r['spec'],'summary':s,'uncertainty':uncertainty,'sessions':rows}
        (ROOT/f'round4/reports/frozen_{scenario}.json').write_text(json.dumps(compact,indent=2)+'\n')
        cells[scenario]=compact
    lines=['# Frozen Round 4 evaluation','',f"Candidate SHA256: `{frozen['sha256']}`.",'',
           'All sessions have 100 intervals and 50 RFQs per interval. The fit cell has 100 sessions; each stress cell has 10.',
           'These are training-fitted synthetic models and four declared research variants, not the actual 22 rival bots.',
           'No holdout price/RFQ values, statistics or performance results were used. The whole-file failed-preflight access is documented in DATA_POLICY.md.','',
           '| Scenario | Candidate mean PnL | SD | Losing sessions | Filled RFQs | PDF points | Linear points | Place PDF / linear |',
           '| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |']
    for scenario,r in cells.items():
        s=r['summary'];v=s['stats']['raj_frozen'];p=s['pdf_squared'];l=s['linear_eligible']
        rank=lambda d:1+sum(x['total_points']>d['raj_frozen']['total_points']+1e-9 for x in d.values())
        place=f'{rank(p)} / {rank(l)} of 4' if v['mean_pnl']>0 else 'Ineligible (negative mean PnL)'
        lines.append(f"| {scenario} | {v['mean_pnl']:.2f} | {v['pnl_sd']:.2f} | {v['loss_fraction']:.0%} | {v['customer_trades']} | {p['raj_frozen']['total_points']:.2f} | {l['raj_frozen']['total_points']:.2f} | {place} |")
    lines+=['','## Fitted-model round: all candidates','',
            '| Candidate | Mean PnL | RFQs filled | Customer notional | PDF points | Linear points |',
            '| --- | ---: | ---: | ---: | ---: | ---: |']
    s=cells['fit']['summary']
    for k,v in s['stats'].items():
        lines.append(f"| {k} | {v['mean_pnl']:.2f} | {v['customer_trades']} | {v['customer_notional']:.2f} | {s['pdf_squared'][k]['total_points']:.2f} | {s['linear_eligible'][k]['total_points']:.2f} |")
    allstats=[r['summary']['stats']['raj_frozen'] for r in cells.values()]
    lines+=['','## Health and uncertainty','',
            f"Across {sum(r['summary']['sessions'] for r in cells.values())} frozen candidate sessions: "
            f"{sum(v['stops'] for v in allstats)} stops, {sum(v['rejects'] for v in allstats)} rejected items, "
            f"{sum(v['penalties_paid'] for v in allstats):.2f} penalties. Maximum measured callback "
            f"{max(v['max_call_ms'] for v in allstats):.2f} ms, against the 1000 ms limit.",'',
            'The JSON reports retain every session, source hashes, settings and paired bootstrap intervals. '
            'Bootstrap rankings are conditional on these models and opponents. Ten-session stress estimates are noisy. '
            'The basis-walk stress intentionally removes the local reversion used by the strategy. '
            'None of these results establishes rank against the real 23-team field.','',
            'The candidate was frozen before these evaluations and was not retuned afterward. '
            'The balanced profile remains a separately declared challenger; consult its results instead of assuming the default is best in every scenario.','']
    integration=json.loads((ROOT/'round4/reports/integration.json').read_text())
    v=integration['result']
    lines+=['## Actual organiser-runner integration','',
            f"One full {integration['intervals']}-interval session on a fitted synthetic path (seed {integration['seed']}) "
            f"completed through the actual WebSocket runner and local rand-compatible adapter. "
            f"PnL {v['pnl']:.2f}, {v['customer_trades']} customer fills, fees {v['fees_paid']:.2f}, "
            f"penalties {v['penalties_paid']:.2f}, {integration['rejected_items']} rejected items and "
            f"{integration['late_messages']} late messages. Preflight passed; "
            f"{integration['slow_warnings']} slow-call warnings. "
            'The two bundled opponents are basic demo dealers; this is a contract/integration check, not evidence against 22 strong rivals.','']
    (ROOT/'round4/reports/RESULTS.md').write_text('\n'.join(lines))
    print('\n'.join(lines))


if __name__=='__main__':main()
