"""Compact validation evidence, paired uncertainty, and 100-session bootstrap.

Usage: python round2/analysis/harsh_r2_report.py
Requires the detailed final research output under out/harsh_r2/.
"""
import hashlib
import json
from pathlib import Path
import statistics as st
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from round2.sim.points import score_round


def bootstrap(world, draws):
    ds=[s['dealers'] for s in world]
    labs=list(ds[0])
    n=len(ds)
    a=np.array([[[d[lab]['pnl'],d[lab]['cust_notional'],d[lab]['cust_trades']]
                 for lab in labs] for d in ds],dtype=float)
    agg=(draws@a.reshape(n,-1)).reshape(len(draws),len(labs),3)
    pts,elig=[],[]
    for row in agg:
        table={str(i):(float(v[0])/n,float(v[1]),int(round(v[2]))) for i,v in enumerate(row)}
        score=score_round(table)['0']
        pts.append(score['total'])
        elig.append(score['eligible'])
    return np.array(pts),np.array(elig,dtype=bool)


def main():
    detailed=json.loads((ROOT/'out/harsh_r2/final.json').read_text())
    source=ROOT/'round2/strategies/harsh_r2_v1.py'
    # Portable across Git checkouts which change LF to CRLF on Windows.
    sha=hashlib.sha256(source.read_text(encoding='utf-8').encode('utf-8')).hexdigest()
    assert sha==detailed['plan']['strategy_sha256'],'strategy changed during validation'
    out={'strategy_sha256':sha,'plan':detailed['plan'],'summary':detailed['summary'],
         'uncertainty':{},'bootstrap_note':'Paired resampling of sessions within each field; '
         'estimates sampling uncertainty conditional on this simulator, not uncertainty about live rivals.'}
    ablation=json.loads((ROOT/'out/harsh_r2/ablation.json').read_text())
    out['ablation']={'plan':ablation['plan'],'summary':ablation['summary']}
    legacy=json.loads((ROOT/'out/harsh_r2/legacy.json').read_text())
    out['legacy_v6']={'plan':legacy['plan'],'summary':legacy['summary']}
    live=json.loads((ROOT/'out/harsh_r2/live/results.json').read_text())
    out['live_runner_check']={'status':live['status'],'candidate':live['results']['dealer_1'],
                             'seed':99123,'intervals':20,'rfqs_per_interval':50,'start_row':800}
    rng=np.random.default_rng(716234)
    for sc,summary in detailed['summary'].items():
        h=[s for s in detailed['sessions'] if s['index'][:2]==[sc,'harsh_r2_v1']]
        b=[s for s in detailed['sessions'] if s['index'][:2]==[sc,'kalp_r2_v7']]
        assert len(h)==len(b)==100
        assert [s['seed'] for s in h]==[s['seed'] for s in b]
        delta=[x['dealers']['harsh_r2_v1']['pnl']-y['dealers']['kalp_r2_v7']['pnl'] for x,y in zip(h,b)]
        se=st.stdev(delta)/len(delta)**.5
        draws=rng.multinomial(100,np.full(100,.01),size=600)
        hp,he=bootstrap(h,draws)
        bp,be=bootstrap(b,draws)
        row={'paired_pnl_gain':st.mean(delta),'paired_pnl_gain_se':se,
             'paired_pnl_gain_ci95':[st.mean(delta)-1.96*se,st.mean(delta)+1.96*se],
             'bootstrap_mean_points_harsh':float(hp.mean()),
             'bootstrap_mean_points_v7':float(bp.mean()),
             'bootstrap_points_gain_ci95':[float(x) for x in np.quantile(hp-bp,[.025,.975])],
             'bootstrap_p_positive_round_harsh':float(np.mean(he)),
             'bootstrap_p_positive_round_v7':float(np.mean(be))}
        out['uncertainty'][sc]=row
        print(sc, 'points', round(summary['harsh_r2_v1'][0]['total'],1),
              'vs',round(summary['kalp_r2_v7'][0]['total'],1),'paired PnL gain',round(st.mean(delta),1),
              '+/-',round(1.96*se,1),'bootstrap gain CI',row['bootstrap_points_gain_ci95'],flush=True)
    target=ROOT/'round2/reports/harsh_r2_v1_results.json'
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(out,indent=2)+'\n')
    tuning={}
    for name in ('screen1','screen2','hard_screen'):
        data=json.loads((ROOT/f'out/harsh_r2/{name}.json').read_text())
        tuning[name]={'plan':data['plan'],'summary':data['summary']}
    tuning['note']='Exploratory screens used successive prototypes before the final quote/rebalance safety fix. '
    tuning['note']+='Only the final plan and frozen source hash define the reproducible final validation.'
    for name in ('arb_calibration','data_diagnostics'):
        tuning[name]=json.loads((ROOT/f'out/harsh_r2/{name}.json').read_text())
    # Raw arb rows are small but unnecessary in the compact report.
    tuning['arb_calibration'].pop('rows',None)
    (ROOT/'round2/reports/harsh_r2_v1_tuning.json').write_text(json.dumps(tuning,indent=2)+'\n')
    lines=['# Frozen strategy: 100-session validation','',
           'Each row is one 100-session round. All fields have 24 teams except the explicitly labeled 23-team check.',
           'Market seeds are 65001-65100, with opponent population seeds recorded in the JSON plan.',
           'The additional 24th team is the unchanged incumbent v7. Each candidate plays the same exogenous paths and RFQs.',
           '', '| Field | Harsh points | v7 points | Harsh PnL/session | v7 PnL/session | Harsh RFQs/session | v7 RFQs/session |',
           '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    stops=rejects=penalties=0
    eligible=wins=0
    for sc,d in detailed['summary'].items():
        h,b=d['harsh_r2_v1'][0],d['kalp_r2_v7'][0]
        lines.append(f'| {sc} | {h["total"]:.1f} | {b["total"]:.1f} | '
                     f'{h["mean_pnl"]:.1f} +/- {h["se_pnl"]:.1f} | '
                     f'{b["mean_pnl"]:.1f} +/- {b["se_pnl"]:.1f} | '
                     f'{h["orders_per_session"]:.1f} | {b["orders_per_session"]:.1f} |')
        eligible+=h['eligible']
        wins+=h['total']>b['total']
        stops+=h['stops']; rejects+=h['rejects']; penalties+=h['penalties']
    lines+=['', 'PnL uncertainty is one standard error across 100 sessions. Replay windows overlap in prices.',
            f'The candidate outscored v7 in {wins}/{len(detailed["summary"])} fields and remained eligible in '
            f'{eligible}/{len(detailed["summary"])}. Candidate stops: {stops}; rejections: {rejects}; penalties: {penalties:.2f}.',
            '', 'The JSON includes paired PnL confidence intervals and a 600-resample, paired bootstrap of '
            'the 100-session points score. This measures sampling uncertainty within the local simulator; '
            'it does not measure uncertainty about the actual competitors or live customer model.',
            '', '## Component ablations (same competitive field and 100 seeds)', '',
            '| Variant | Points | PnL/session | RFQs/session |', '| --- | ---: | ---: | ---: |']
    h=detailed['summary']['competitive']['harsh_r2_v1'][0]
    lines.append(f'| Full strategy | {h["total"]:.1f} | {h["mean_pnl"]:.1f} | {h["orders_per_session"]:.1f} |')
    for lab,rs in ablation['summary']['competitive'].items():
        r=rs[0]
        lines.append(f'| {lab} | {r["total"]:.1f} | {r["mean_pnl"]:.1f} | {r["orders_per_session"]:.1f} |')
    lines+=['','## v6 cross-check (same fields and seeds)','',
            '| Field | Harsh points | v6 points | Harsh PnL/session | v6 PnL/session |',
            '| --- | ---: | ---: | ---: | ---: |']
    for sc,d in legacy['summary'].items():
        h=detailed['summary'][sc]['harsh_r2_v1'][0]
        v=d['kalp_r2_v6'][0]
        lines.append(f'| {sc} | {h["total"]:.1f} | {v["total"]:.1f} | {h["mean_pnl"]:.1f} | {v["mean_pnl"]:.1f} |')
    lines+=['','Strategy SHA256 (LF-normalized source): `'+sha+'`.','']
    (ROOT/'round2/reports/harsh_r2_v1_benchmark.md').write_text('\n'.join(lines))
    print('Saved',target,flush=True)


if __name__=='__main__':
    main()
